"""Boot isolated hosted touch/TV images and run the precompiled fixture assertions."""
from pathlib import Path
import os
import re,json
import subprocess
import sys
import time

if os.environ.get('GITHUB_ACTIONS') != 'true':
    raise SystemExit('This helper runs only on disposable hosted runners.')
target = os.environ['DEVICE_TARGET']
if target not in ('tv', 'mobile', 'tablet', 'legacy'):
    raise SystemExit('Unsupported device target')
root = Path(__file__).resolve().parents[1] / '.qa-native/runtime'
os.chdir(root)
sdk = Path(os.environ['ANDROID_HOME'])
os.environ['PATH'] = ':'.join(str(sdk / name) for name in (
    'platform-tools', 'emulator', 'cmdline-tools/latest/bin')) + ':' + os.environ['PATH']
mode = 'tv' if target == 'tv' else 'mobile'
out = root / '.tools/ci-results' / mode
out.mkdir(parents=True, exist_ok=True)
avd_home = root / '.tools/ci-avd'
avd_home.mkdir(parents=True, exist_ok=True)
os.environ['ANDROID_AVD_HOME'] = str(avd_home)
image = 'system-images;android-36;android-tv;x86_64' if mode == 'tv' else 'system-images;android-35;default;x86_64'
if target == 'legacy':
    image = 'system-images;android-23;default;x86_64'
elif target == 'tablet' and os.environ.get('NATIVE_SUITE') == 'performance':
    image = 'system-images;android-29;default;x86_64'
profile = 'tv_1080p' if mode == 'tv' else 'pixel_2'
for attempt in range(3):
    result = subprocess.run(['sdkmanager', 'emulator', 'platform-tools', image])
    if result.returncode == 0:
        break
    if attempt == 2:
        result.check_returncode()
    time.sleep(5)
subprocess.run(['avdmanager', 'create', 'avd', '--force', '-n', 'movies47-' + target,
                '-k', image, '--device', profile], input='no\n', text=True, check=True)
subprocess.run(['adb', 'start-server'], check=True)
def adb(*parts):
    return subprocess.run(['adb', '-s', 'emulator-5554', *parts], capture_output=True, text=True, timeout=30)
with (out / 'emulator.log').open('w') as log:
    emulator = subprocess.Popen(['emulator', '-avd', 'movies47-' + target,
                                 '-port', '5554', '-no-window', '-gpu', 'software', '-no-snapshot',
                                 '-noaudio', '-no-boot-anim', '-no-metrics', '-skip-adb-auth',
                                 *(['-dns-server','192.0.2.1'] if os.environ.get('NATIVE_SUITE')!='public-iptv' else []),
                                 '-memory', '1024' if target=='legacy' and os.environ.get('NATIVE_SUITE')=='performance' else '2048', '-cores', '2'], stdout=log, stderr=subprocess.STDOUT)
    try:
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            if emulator.poll() is not None:
                raise RuntimeError('Emulator exited during boot; inspect emulator.log')
            try:
                if (adb('shell', 'getprop', 'sys.boot_completed').stdout.strip() == '1'
                        and adb('shell', 'input', 'keyevent', '82').returncode == 0):
                    break
            except subprocess.TimeoutExpired:
                pass
            time.sleep(2)
        else:
            raise RuntimeError('Emulator input service was not ready within five minutes')
        if target=='legacy' and os.environ.get('NATIVE_SUITE')=='performance':
            # This API23 image's stock Clock can SIGSEGV during boot, before
            # the target APK is installed, leaving a system crash dialog over
            # all test windows. Isolate only that unrelated emulator package.
            adb('shell','pm','disable-user','--user','0','com.android.deskclock').check_returncode()
            adb('shell','am','force-stop','com.android.deskclock').check_returncode()
            for _ in range(6):
                windows=adb('shell','dumpsys','window','windows').stdout
                if not re.search(r'mCurrentFocus=.*Application Error',windows):break
                time.sleep(.5)
            else:raise RuntimeError('Unrelated system crash dialog still blocks the clean emulator')
            (out/'legacy-environment.json').write_text(json.dumps({'stockClockIsolatedBeforeTargetInstall':True,'reason':'Known API23 emulator boot SIGSEGV; original failed captures retained','targetAppOrSecurityServicesDisabled':False,'heapOrRamIncreased':False},indent=2)+'\n')
        if os.environ.get('NATIVE_SUITE')!='public-iptv':
            adb('shell','settings','put','global','private_dns_mode','off').check_returncode()
            probe=adb('shell','ping','-c','1','-W','1','movies47-panel-movies47.vercel.app')
            if re.search(r'\([0-9a-f:.]+\)',probe.stdout,re.I):raise RuntimeError('Production DNS unexpectedly resolved in synthetic-only run')
            (out/'isolation.json').write_text(json.dumps({'productionDnsBlackholed':True,'providerTraffic':'loopback synthetic fixtures only','noRealActivationOrPlaylistAccount':True},indent=2)+'\n')
        for key in ('window_animation_scale', 'transition_animation_scale', 'animator_duration_scale'):
            result = adb('shell', 'settings', 'put', 'global', key, '0')
            result.check_returncode()
        suite = 'profiles-tv' if target == 'tv' else 'profiles-tablet' if target == 'tablet' else 'profiles'
        requested = os.environ.get('NATIVE_SUITE', 'profiles')
        if requested not in ('profiles', 'public-iptv', 'security', 'performance'):
            raise ValueError('Unsupported native coverage')
        if requested == 'public-iptv':
            subprocess.run([sys.executable, str(Path(__file__).resolve().with_name('public_playlist_probe.py')), str(out / 'public-source-probes.json')], check=True, timeout=180)
            suite = 'public-iptv-tablet' if target == 'tablet' else 'public-iptv'
        if requested == 'security':
            suite = 'security-tablet' if target == 'tablet' else 'security'
        if target == 'legacy':
            suite = 'security-legacy'
        if requested == 'performance':
            suite = 'performance-tablet' if target == 'tablet' else 'performance-legacy' if target == 'legacy' else 'performance'
        subprocess.run([sys.executable, 'scripts/ci_android_tests.py', mode, suite], check=True)
    finally:
        try:
            adb('emu', 'kill')
        finally:
            try:
                emulator.wait(timeout=30)
            except subprocess.TimeoutExpired:
                emulator.kill()

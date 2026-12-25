"""Boot isolated hosted touch/TV images and run the precompiled fixture assertions."""
from pathlib import Path
import os
import isolated_emulator
import re,json,threading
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
elif target == 'tablet' and os.environ.get('NATIVE_SUITE') in ('performance','live-soak','customer','customer-tour'):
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
legacy_performance = target == 'legacy' and os.environ.get('NATIVE_SUITE') in ('performance','live-soak','customer','customer-tour')
if legacy_performance:
    # The Pixel 2 profile otherwise supplies a 512 MB VM heap even though this
    # deliberately weak image has only 1 GB of RAM. Exercise a *smaller* heap,
    # retaining the RAM, native framebuffer, suite and all assertions.
    config_path = avd_home / ('movies47-' + target + '.avd') / 'config.ini'
    config = re.sub(r'^(vm\.heapSize|disk\.dataPartition\.size)=.*\n?', '', config_path.read_text(), flags=re.M)
    config_path.write_text(config.rstrip() + '\nvm.heapSize=128\ndisk.dataPartition.size=4096M\n')
subprocess.run(['adb', 'start-server'], check=True)
def adb(*parts):
    return subprocess.run(['adb', '-s', 'emulator-5554', *parts], capture_output=True, text=True, timeout=30)
launch=isolated_emulator.prefix(avd_home,sdk,os.environ.get('NATIVE_SUITE')!='public-iptv',out/'host-isolation.json')
with (out / 'emulator.log').open('w') as log:
    emulator = subprocess.Popen([*launch,str(sdk/'emulator/emulator'), '-avd', 'movies47-' + target,
                                 '-port', '5554', '-no-window', '-gpu', 'swiftshader', '-no-snapshot',
                                 '-noaudio', '-no-boot-anim', '-no-metrics', '-skip-adb-auth',
                                 *(['-dns-server','192.0.2.1'] if os.environ.get('NATIVE_SUITE')!='public-iptv' else []),
                                 # The emulator clamps vm.heapSize to RAM/4;
                                 # explicit guest boot properties retain the
                                 # stricter diagnostic heap on legacy images.
                                 *(['-prop','dalvik.vm.heapsize=128m','-prop','dalvik.vm.heapgrowthlimit=128m'] if legacy_performance else []),
                                 '-memory', '1024' if target=='legacy' and os.environ.get('NATIVE_SUITE') in ('performance','live-soak','customer','customer-tour') else '2048', '-cores', '2'], stdout=log, stderr=subprocess.STDOUT,env=isolated_emulator.process_environment())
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
        if legacy_performance:
            # This API23 image's stock Clock can SIGSEGV during boot, before
            # the target APK is installed, leaving a system crash dialog over
            # all test windows. Isolate only that unrelated emulator package.
            for package in ('com.android.deskclock','com.android.launcher3'):
                adb('shell','pm','disable-user','--user','0',package).check_returncode()
                adb('shell','am','force-stop',package).check_returncode()
            for _ in range(6):
                windows=adb('shell','dumpsys','window','windows').stdout
                if not re.search(r'mCurrentFocus=.*Application Error',windows):break
                time.sleep(.5)
            else:raise RuntimeError('Unrelated system crash dialog still blocks the clean emulator')
            # With the broken stock launcher isolated, API23 can leave a final
            # target activity FINISHING forever: there is no other visible task
            # to resume. Keep the stock Settings screen behind the target, rather
            # than weakening target lifecycle assertions or enlarging deadlines.
            backdrop = adb('shell','am','start','-W','-a','android.settings.SETTINGS','-f','0x10000000')
            backdrop.check_returncode()
            if 'Error:' in backdrop.stdout:
                raise RuntimeError('Could not establish the legacy lifecycle backdrop')
            (out/'legacy-lifecycle-backdrop.txt').write_text(backdrop.stdout+'\n'+adb('shell','dumpsys','activity','activities').stdout)
            heap_size = adb('shell','getprop','dalvik.vm.heapsize').stdout.strip()
            growth_limit = adb('shell','getprop','dalvik.vm.heapgrowthlimit').stdout.strip()
            limits = [int(m[1]) for value in (heap_size,growth_limit) if (m:=re.fullmatch(r'(\d+)[mM]',value)) and int(m[1])>0]
            assert limits and min(limits) == 128, 'Strict non-largeHeap VM limit was not applied: ' + repr((heap_size,growth_limit))
            (out/'legacy-environment.json').write_text(json.dumps({'stockClockIsolatedBeforeTargetInstall':True,'stockLauncherIsolatedBeforeTargetInstall':True,'reason':'Unrelated stock Clock/Launcher crash dialogs; original failed captures retained','targetAppOrSecurityServicesDisabled':False,'heapOrRamIncreased':False,'vmHeapReducedFromProfileMb':512,'vmHeapMb':min(limits),'reportedHeapSize':heap_size,'reportedHeapGrowthLimit':growth_limit,'guestMemory':adb('shell','cat','/proc/meminfo').stdout.splitlines()[0],'framebuffer':adb('shell','wm','size').stdout.strip(),'density':adb('shell','wm','density').stdout.strip(),'collectionForcedByHarness':False,'memorySampling':'passive /proc PID/status only; no dumpsys meminfo or class counting','dataPartitionMiB':4096,'dataPartitionReason':'The previous default partition filled during repeated 300000-row fixtures; RAM and heap limits remain unchanged','diskBeforeTargetInstall':adb('shell','df','/data').stdout},indent=2)+'\n')
        elif adb('shell','pm','path','com.android.launcher3').stdout.strip():
            # The compiled driver also isolates Quickstep on resized modern
            # AOSP touch images. Give those lifecycle tests a real return task,
            # avoiding FallbackHome's endless no-launcher polling behind them.
            backdrop=adb('shell','am','start','-W','-a','android.settings.SETTINGS','-f','0x10000000')
            backdrop.check_returncode()
            if 'Error:' in backdrop.stdout:raise RuntimeError('Could not establish the lifecycle backdrop')
            (out/'lifecycle-backdrop.txt').write_text(backdrop.stdout+'\n'+adb('shell','dumpsys','activity','activities').stdout)
        if os.environ.get('NATIVE_SUITE')!='public-iptv':
            adb('shell','settings','put','global','private_dns_mode','off').check_returncode()
            (out/'isolation.json').write_text(json.dumps({'externalNetworkBlockedByHostUid':True,'guestRootRequired':False,'ipv4AndIpv6':True,'providerTraffic':'loopback synthetic fixtures only','noRealActivationOrPlaylistAccount':True},indent=2)+'\n')
        # boot_completed precedes the initial guest network connection on API29.
        # Activation deliberately respects Android's offline state; start its
        # unchanged assertions only after the fixture's connected-link
        # precondition holds. Internet validation stays blocked by host isolation.
        network_started=time.monotonic();network_samples=[];connected_samples=0
        while time.monotonic()-network_started<60:
            state=adb('shell','dumpsys','connectivity')
            state.check_returncode()
            connected=bool(re.search(r'state:\s*CONNECTED/CONNECTED',state.stdout))
            network_samples.append({'elapsedSeconds':round(time.monotonic()-network_started,2),'connectedLink':connected})
            connected_samples=connected_samples+1 if connected else 0
            if connected_samples>=2:break
            time.sleep(1)
        network_ready=connected_samples>=2
        (out/'network-readiness.json').write_text(json.dumps({'result':'pass' if network_ready else 'fail','precondition':'Two connected-link observations before starting the target tests; no Internet-validation requirement','samples':network_samples,'targetAssertionsOrDeadlinesChanged':False},indent=2)+'\n')
        if not network_ready:raise RuntimeError('Guest connected-link precondition did not settle before target tests')
        for key in ('window_animation_scale', 'transition_animation_scale', 'animator_duration_scale'):
            result = adb('shell', 'settings', 'put', 'global', key, '1' if os.environ.get('NATIVE_SUITE') in ('customer','customer-tour') else '0')
            result.check_returncode()
        suite = 'profiles-tv' if target == 'tv' else 'profiles-tablet' if target == 'tablet' else 'profiles'
        requested = os.environ.get('NATIVE_SUITE', 'profiles')
        if requested not in ('profiles', 'public-iptv', 'security', 'performance','live-soak','customer','customer-tour'):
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
        if requested == 'customer':
            suite = 'customer-tablet' if target == 'tablet' else 'customer-legacy' if target == 'legacy' else 'customer'
        if requested == 'customer-tour':
            suite = 'customer-tour-tablet' if target == 'tablet' else 'customer-tour-legacy' if target == 'legacy' else 'customer-tour'
        if requested == 'live-soak':
            suite = 'live-soak-tablet' if target == 'tablet' else 'live-soak-legacy' if target == 'legacy' else 'live-soak'
        stop_sampling = threading.Event()
        def sample_memory():
            # API23 dumpsys meminfo calls class counting with forceGc=true.
            # Read procfs only, so observation cannot collect the app's heap.
            # No process restarts or changed test code. Not a timing benchmark.
            with (out / 'legacy-memory-samples.log').open('w') as samples:
                while not stop_sampling.is_set():
                    samples.write('elapsed=' + str(round(time.monotonic(), 2)) + '\n')
                    processes = adb('shell','ps').stdout.splitlines()
                    pid = next((line.split()[1] for line in processes if line.split() and line.split()[-1]=='com.movies47.app'),None)
                    if pid and pid.isdigit():
                        samples.write(adb('shell','cat','/proc/'+pid+'/status').stdout)
                    else: samples.write('Target process not running\n')
                    samples.flush()
                    stop_sampling.wait(15)
        sampler = threading.Thread(target=sample_memory, daemon=True) if legacy_performance else None
        if sampler: sampler.start()
        try:
            subprocess.run([sys.executable, 'scripts/ci_android_tests.py', mode, suite], check=True)
        finally:
            stop_sampling.set()
            if sampler: sampler.join(timeout=35)
    finally:
        try:
            adb('emu', 'kill')
        finally:
            try:
                emulator.wait(timeout=30)
            except subprocess.TimeoutExpired:
                emulator.kill()

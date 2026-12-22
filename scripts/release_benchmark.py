"""Same-release cold-start, PSS, storage and fixed-scroll evidence on disposable emulators."""
from pathlib import Path
import csv, hashlib, json, os, re, statistics, subprocess, sys, time, urllib.request

assert os.environ.get('GITHUB_ACTIONS') == 'true', 'Hosted disposable runners only'
target = os.environ['DEVICE_TARGET']; assert target in ('tablet', 'tv', 'legacy')
root = Path.cwd(); work = root / '.release-benchmark'; work.mkdir(exist_ok=True)
results = work / target; results.mkdir(exist_ok=True)
sdk = Path(os.environ['ANDROID_HOME']); os.environ['PATH'] = ':'.join(str(sdk / n) for n in ('platform-tools','emulator','cmdline-tools/latest/bin')) + ':' + os.environ['PATH']
repo = os.environ['GITHUB_REPOSITORY']; assert repo == 'Rida-appace/movies47-emulator-tests'
tag = os.environ['PROBE_TAG']; assert re.fullmatch(r'qa-benchmark-[0-9TZ-]+', tag)

def run(parts, **kw): return subprocess.run([str(x) for x in parts], check=True, **kw)
def api(path): return json.loads(subprocess.check_output(['gh','api','repos/'+repo+path], text=True))
release = json.loads(subprocess.check_output(['gh','release','view',tag,'--repo',repo,'--json','isDraft,assets'],text=True)); assert release['isDraft']
for name in ('release-probe.apk','benchmark-input.json'):
    asset = next(a for a in release['assets'] if a['name'] == name)
    path = work / name
    run(['gh','release','download',tag,'--pattern',name,'--dir',work,'--repo',repo])
    assert asset['digest'] == 'sha256:'+hashlib.sha256(path.read_bytes()).hexdigest()
inputs = json.loads((work/'benchmark-input.json').read_text()); assert inputs['probeSha256'] == hashlib.sha256((work/'release-probe.apk').read_bytes()).hexdigest()
assert len(inputs['versions']) <= 5
def version_key(version):
    variant=version.get('variant','');assert variant in ('','cpu','universal')
    return version['version']+('-'+variant if variant else '')
if inputs.get('bundle'):
    import tarfile,shutil
    packed=inputs['bundle'];assert re.fullmatch(r'candidate-[a-f0-9]{7}\.tar\.xz',packed['name'])
    asset=next(a for a in release['assets'] if a['name']==packed['name'])
    run(['gh','release','download',tag,'--pattern',packed['name'],'--dir',work,'--repo',repo])
    bundle=work/packed['name'];assert asset['digest']=='sha256:'+hashlib.sha256(bundle.read_bytes()).hexdigest()=='sha256:'+packed['sha256']
    with tarfile.open(bundle) as archive:
        assert set(archive.getnames())==set(packed['members']) and len(archive.getmembers())==4
        for member in archive:
            assert member.isfile() and member.size<=100*1024*1024 and re.fullmatch(r'candidate-(mobile|tv)-(cpu|universal)\.apk',member.name)
            path=work/member.name
            with archive.extractfile(member) as source,path.open('wb') as out:shutil.copyfileobj(source,out,262144)
            assert hashlib.sha256(path.read_bytes()).hexdigest()==packed['members'][member.name]
for version in inputs['versions']:
    assert re.fullmatch(r'1\.\d+\.\d+', version['version'])
    for edition in ('mobile','tv'):
        item = version[edition]; path = work/(version_key(version)+'-'+edition+'.apk')
        if item.get('bundleMember'):
            import shutil;shutil.copyfile(work/item['bundleMember'],path)
        elif item.get('asset'):
            asset = next(a for a in release['assets'] if a['name'] == item['asset'])
            run(['gh','release','download',tag,'--pattern',item['asset'],'--dir',work,'--repo',repo]); (work/item['asset']).rename(path)
        else:
            url = 'https://github.com/radkeangel010-prog/movies47-downloads/releases/download/v'+version['version']+'/movies47-'+edition+'.apk'
            with urllib.request.urlopen(url, timeout=90) as src, path.open('wb') as dest:
                import shutil; shutil.copyfileobj(src,dest,262144)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item['sha256']

# Verify the actual generated files are routable before booting Android. A
# missing fixture is a harness failure, never a player-format failure.
fixture_root=root/'.release-benchmark/media'
for name in json.loads((fixture_root/'manifest.json').read_text()):
    assert Path(name).name==name and name.endswith('.mp4')
    expected=(fixture_root/name).read_bytes()[:128]
    request=urllib.request.Request('http://127.0.0.1:8787/media/'+name,headers={'Range':'bytes=0-127'})
    with urllib.request.urlopen(request,timeout=10) as response:
        assert response.status==206 and response.read()==expected, 'Generated fixture is not served: '+name
print('Generated media routes and byte ranges verified before emulator boot.',flush=True)

image = 'system-images;android-36;android-tv;x86_64' if target == 'tv' else 'system-images;android-23;default;x86_64' if target == 'legacy' else 'system-images;android-29;default;x86_64'
run(['sdkmanager','emulator','platform-tools',image]); avd = work/'avd'; avd.mkdir(exist_ok=True); os.environ['ANDROID_AVD_HOME'] = str(avd)
run(['avdmanager','create','avd','--force','-n','benchmark','-k',image,'--device','tv_1080p' if target=='tv' else 'pixel_2'], input='no\n', text=True)
# Initialize the host key before the emulator reads it. Otherwise a new TV
# runner can boot but remain unauthorized for the entire measurement window.
run(['adb','start-server'])
def adb(*args, check=True, timeout=60):
    p = subprocess.run(['adb','-s','emulator-5554',*map(str,args)],capture_output=True,timeout=timeout)
    if check: p.check_returncode()
    return p.stdout.decode(errors='replace')

def size_file(name):
    return adb('shell','du','-sk',name,check=False).strip()
def artifact_json():
    raw = adb('shell','cat','/sdcard/Android/data/com.movies47.app/files/release-benchmark.json')
    data=json.loads(raw); assert data['synthetic']; return data

def instrument(operation,fixture=None,rows=270000):
    raw=adb('shell','am','instrument','-w','-e','synthetic','true','-e','operation',operation,'-e','rows',str(rows),*(['-e','fixture',fixture] if fixture else []),'com.movies47.benchmark/com.movies47.benchmark.ReleaseProbe',timeout=240)
    assert 'INSTRUMENTATION_CODE: -1' in raw and 'INSTRUMENTATION_RESULT: error=' not in raw, raw
    data=artifact_json()
    if target=='legacy':
        package=adb('shell','pm','path','com.movies47.app').strip().split('package:')[-1]
        def allocated(path):
            raw=adb('shell','du','-sk',path,check=False)
            match=re.search(r'^\s*(\d+)',raw)
            return int(match.group(1))*1024 if match else 0
        total=allocated('/data/data/com.movies47.app');cache=allocated('/data/data/com.movies47.app/cache')+allocated('/data/data/com.movies47.app/code_cache')
        assert total>0,'Android 6 directory measurements unavailable'
        data['storage']={'method':'Disposable emulator shell du allocated directory bytes; not Android StorageStats','app':allocated(str(Path(package).parent)),'dataIncludingCache':total,'cache':cache,'dataExcludingCache':max(0,total-cache)}
    return data

def frame_stats(raw):
    frames=[]
    for block in raw.split('---PROFILEDATA---')[1::2]:
        lines=[l.strip() for l in block.splitlines() if l.strip()]
        if not lines:continue
        try:
            for row in csv.DictReader(lines):
                if row.get('Flags')!='0':continue
                start=int(row.get('IntendedVsync','0')); end=int(row.get('FrameCompleted','0'))
                if 0<start<end and end<9223372036854775807:frames.append((end-start)/1e6)
        except (ValueError,TypeError):pass
    ordered=sorted(frames)
    def percentile(p):return ordered[min(len(ordered)-1,int((len(ordered)-1)*p))] if ordered else None
    return {'frameCount':len(frames),'medianMs':statistics.median(frames) if frames else None,'p95Ms':percentile(.95),'p99Ms':percentile(.99),'over16_67Ms':sum(v>16.667 for v in frames),'note':'Emulator frame-completion duration, fixed60Hz budget; raw platform data retained.'}

emu_log=(results/'emulator.log').open('wb'); emulator=subprocess.Popen(['emulator','-avd','benchmark','-port','5554','-no-window','-gpu','software','-no-snapshot','-noaudio','-no-boot-anim','-no-metrics','-skip-adb-auth','-dns-server','192.0.2.1','-memory','1024' if target=='legacy' else '2048','-cores','2'],stdout=emu_log,stderr=subprocess.STDOUT)
records=[]
try:
    deadline=time.monotonic()+360
    while time.monotonic()<deadline:
        if emulator.poll() is not None:raise RuntimeError('Emulator exited')
        try:
            if adb('shell','getprop','sys.boot_completed',timeout=10).strip()=='1':break
        except subprocess.SubprocessError:pass
        time.sleep(2)
    else:raise RuntimeError('Emulator boot timed out')
    adb('shell','input','keyevent','82'); adb('shell','settings','put','global','private_dns_mode','off')
    # Refuse to benchmark if the app could reach its production panel by DNS.
    probe=adb('shell','ping','-c','1','-W','1','movies47-panel-movies47.vercel.app',check=False,timeout=30)
    assert not re.search(r'\(\d+\.\d+\.\d+\.\d+\)',probe), 'Production DNS unexpectedly resolved'
    for key in ('window_animation_scale','transition_animation_scale','animator_duration_scale'):adb('shell','settings','put','global',key,'1')
    if target=='tablet':adb('shell','wm','size','1280x800');adb('shell','wm','density','160')
    if target=='tv':adb('shell','wm','size','1920x1080');adb('shell','wm','density','160')
    # The actual native API23 framebuffer is preserved; no malformed resize override.
    if target=='legacy':
        adb('root',check=False);adb('wait-for-device');assert adb('shell','id','-u').strip()=='0'
    adb('shell','settings','put','secure','immersive_mode_confirmations','confirmed')
    adb('reverse','tcp:8787','tcp:8787')
    env={'target':target,'image':image,'memoryMb':1024 if target=='legacy' else 2048,'cores':2,'gpu':'software','wmSize':adb('shell','wm','size').strip(),'wmDensity':adb('shell','wm','density').strip(),'externalDnsBlackholed':True,'method':'Exact signed release, synthetic data seeded by same-certificate testOnly instrumentation. Startup/RAM/scroll run after force-stop without instrumentation. No real credentials or production panel records.'}
    (results/'environment.json').write_text(json.dumps(env,indent=2)+'\n')
    for version in inputs['versions']:
        edition='tv' if target=='tv' else 'mobile'; apk=work/(version_key(version)+'-'+edition+'.apk'); folder=results/version_key(version);folder.mkdir(exist_ok=True)
        adb('uninstall','com.movies47.benchmark',check=False);adb('uninstall','com.movies47.app',check=False)
        adb('install',str(apk),timeout=120);adb('shell','am','start','-W','-n','com.movies47.app/.MainActivity');time.sleep(3)
        adb('shell','am','force-stop','com.movies47.app');adb('install','-t',str(work/'release-probe.apk'),timeout=60)
        fresh=instrument('storage'); seeded=instrument('seed');adb('shell','am','force-stop','com.movies47.app')
        trials=[]
        for n in range(5):
            adb('shell','am','force-stop','com.movies47.app');time.sleep(.5);started=time.monotonic();raw=adb('shell','am','start','-W','-n','com.movies47.app/.MainActivity',timeout=90)
            (folder/('cold-'+str(n)+'.txt')).write_text(raw); match=re.search(r'TotalTime:\s*(\d+)',raw)
            ready=False
            for attempt in range(20):
                adb('shell','uiautomator','dump','/sdcard/benchmark-ui.xml',check=False,timeout=30);xml=adb('shell','cat','/sdcard/benchmark-ui.xml',check=False)
                if 'Benchmark live 000000' in xml:ready=True;break
                time.sleep(.25)
            (folder/('cold-'+str(n)+'.xml')).write_text(xml)
            assert ready,'Synthetic catalogue did not become visible: '+version['version']
            trials.append({'platformTotalTimeMs':int(match.group(1)) if match else None,'libraryObservedReadyMs':round((time.monotonic()-started)*1000),'observer':'uiautomator dump polling adds overhead; same observer before/after'})
        time.sleep(2);pss=adb('shell','dumpsys','meminfo','com.movies47.app');(folder/'meminfo.txt').write_text(pss)
        pss_match=re.search(r'TOTAL PSS:\s*(\d+)',pss) or re.search(r'^\s*TOTAL\s+(\d+)',pss,re.M)
        adb('shell','dumpsys','gfxinfo','com.movies47.app','reset');height=800 if target=='tablet' else 1080 if target=='tv' else 1920;width=1280 if target=='tablet' else 1920 if target=='tv' else 1080
        for n in range(12):
            if target=='tv':adb('shell','input','keyevent','KEYCODE_DPAD_DOWN');time.sleep(.25)
            else:adb('shell','input','swipe',width//2,int(height*.82),width//2,int(height*.30),'600');time.sleep(.15)
        gfx=adb('shell','dumpsys','gfxinfo','com.movies47.app','framestats');(folder/'gfxinfo.txt').write_text(gfx)
        shot=subprocess.check_output(['adb','-s','emulator-5554','exec-out','screencap','-p']);(folder/'library.png').write_bytes(shot)
        used=instrument('storage');log=adb('logcat','-d','-t','1000',check=False);(folder/'logcat.txt').write_text(log)
        record={'version':version['version'],'variant':version.get('variant','baseline'),'label':version_key(version),'edition':edition,'apkSha256':hashlib.sha256(apk.read_bytes()).hexdigest(),'apkBytes':apk.stat().st_size,'fresh':fresh,'seeded':seeded,'afterScroll':used,'coldStarts':trials,'coldTotalTimeMedianMs':statistics.median(t['platformTotalTimeMs'] for t in trials if t['platformTotalTimeMs'] is not None),'libraryObservedReadyMedianMs':statistics.median(t['libraryObservedReadyMs'] for t in trials),'steadyPssKiB':int(pss_match.group(1)) if pss_match else None,'scroll':frame_stats(gfx),'securityOrFeatureCuts':False}
        records.append(record);(folder/'measurements.json').write_text(json.dumps(record,indent=2)+'\n');(results/'summary.json').write_text(json.dumps({'environment':env,'measurements':records},indent=2)+'\n');print(json.dumps({'target':target,'version':version['version'],'coldMedianMs':record['coldTotalTimeMedianMs'],'pssKiB':record['steadyPssKiB'],'scroll':record['scroll']}),flush=True)
        if version.get('smoke'):
            record['optimizedReleaseSmoke']={}
            for fixture in ('aac','eac3','eightk')+(('hevc4k',) if target=='legacy' else ()):
                adb('shell','am','force-stop','com.movies47.app');adb('logcat','-c')
                try:record['optimizedReleaseSmoke'][fixture]=instrument('smoke',fixture)
                finally:
                    (folder/('smoke-'+fixture+'-logcat.txt')).write_text(adb('logcat','-d',check=False))
                    adb('pull','/sdcard/Android/data/com.movies47.app/files/release-smoke-'+fixture+'.png',str(folder/('smoke-'+fixture+'.png')),check=False)
                    (folder/'measurements.json').write_text(json.dumps(record,indent=2)+'\n');(results/'summary.json').write_text(json.dumps({'environment':env,'measurements':records},indent=2)+'\n')
    # Separate from timed runs: prove real signed APK replacement retains data.
    # Every value belongs to this disposable fixture; no live panel is contacted.
    edition='tv' if target=='tv' else 'mobile'
    adb('uninstall','com.movies47.benchmark',check=False);adb('uninstall','com.movies47.app',check=False)
    adb('install',str(work/('1.17.0-'+edition+'.apk')),timeout=120)
    adb('shell','am','start','-W','-n','com.movies47.app/.MainActivity');time.sleep(3)
    adb('shell','am','force-stop','com.movies47.app');adb('install','-t',str(work/'release-probe.apk'))
    before=instrument('upgradeSeed',rows=1000)['preservedState']
    upgrades=[]
    for variant in ('cpu','universal'):
        apk=work/('1.18.0-'+variant+'-'+edition+'.apk')
        adb('shell','am','force-stop','com.movies47.app');adb('install','-r',str(apk),timeout=120)
        adb('shell','am','start','-W','-n','com.movies47.app/.MainActivity');time.sleep(3)
        adb('shell','am','force-stop','com.movies47.app')
        after=instrument('upgradeSnapshot')['preservedState']
        assert after==before,'Signed upgrade changed saved fixture state: '+variant
        upgrades.append({'to':'1.18.0-'+variant,'sha256':hashlib.sha256(apk.read_bytes()).hexdigest(),'packageReplacementSucceeded':True,'activationAndIdentityPreserved':True,'playlistAndCredentialsPreserved':True,'profilesPasswordsPreferencesPreserved':True,'favoritesResumeHistoryVisibilityPreserved':True})
    (results/'signed-upgrade.json').write_text(json.dumps({'synthetic':True,'from':'1.17.0-universal','edition':edition,'transitions':upgrades},indent=2)+'\n')
finally:
    adb('emu','kill',check=False)
    try:emulator.wait(timeout=30)
    except subprocess.TimeoutExpired:emulator.kill()

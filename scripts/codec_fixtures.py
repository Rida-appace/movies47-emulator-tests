"""Generate and probe the synthetic files required by native codec assertions."""
from pathlib import Path
import hashlib, json, os, subprocess, sys

if os.environ.get('GITHUB_ACTIONS') != 'true':
    raise SystemExit('Media encoding runs only on disposable hosted runners.')
folder = Path(sys.argv[1]).resolve()
if folder.parts[-3:] != ('.qa-native', 'runtime', '.tools'):
    raise SystemExit('Unexpected synthetic media directory')

def encode(args, name):
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *args, str(folder / name)], check=True, timeout=120)

# These low-complexity pictures check format handling, not physical 4K throughput.
encode(['-f','lavfi','-i','color=c=teal:size=3840x2160:rate=24','-f','lavfi','-i','sine=frequency=550:duration=12','-t','12','-c:v','libx265','-preset','ultrafast','-threads','2','-x265-params','pools=1:frame-threads=1:log-level=error','-pix_fmt','yuv420p10le','-tag:v','hvc1','-c:a','aac','-ac','2','-movflags','+faststart'], 'hevc-main10-4k.mp4')
encode(['-f','lavfi','-i','color=c=navy:size=3840x2160:rate=24','-f','lavfi','-i','sine=frequency=440:duration=8','-t','8','-c:v','libx264','-preset','ultrafast','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-ac','2','-movflags','+faststart'], 'four-k.mp4')
encode(['-i',str(folder/'sample.mp4'),'-f','lavfi','-i','sine=frequency=440:duration=12','-f','lavfi','-i','sine=frequency=880:duration=12','-t','12','-map','0:v:0','-map','1:a','-map','2:a','-c:v','copy','-c:a:0','ac3','-ac:a:0','6','-c:a:1','aac','-ac:a:1','2','-metadata:s:a:0','language=eng','-metadata:s:a:1','language=eng','-disposition:a:0','default','-disposition:a:1','0','-movflags','+faststart'], 'multi-audio.mp4')
for codec in ('ac3','eac3','dca','truehd'):
    encode(['-f','lavfi','-i','sine=frequency=440:duration=6','-c:a',codec,'-strict','-2','-ac','6','-ar','48000'], 'audio-'+codec+'.mka')

records={}
for name in ('sample.mp4','hevc-main10-4k.mp4','four-k.mp4','multi-audio.mp4','audio-ac3.mka','audio-eac3.mka','audio-dca.mka','audio-truehd.mka'):
    path=folder/name
    if not path.is_file() or not path.stat().st_size:
        raise ValueError('Missing codec fixture: '+name)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)],text=True))['streams']
    if name=='sample.mp4':
        assert any(s.get('codec_type')=='video' and s.get('height')==360 for s in probe)
    if name=='hevc-main10-4k.mp4':
        assert any(s.get('codec_name')=='hevc' and s.get('width')==3840 and s.get('height')==2160 and '10' in s.get('pix_fmt','') for s in probe)
    if name.startswith('audio-'):
        codec=name[6:-4];expected='dts' if codec=='dca' else codec
        assert any(s.get('codec_name')==expected and s.get('channels')==6 for s in probe)
    records[name]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size,'streams':[{k:s[k] for k in ('codec_name','codec_type','width','height','pix_fmt','channels') if k in s} for s in probe]}
(folder/'codec-fixtures.json').write_text(json.dumps(records,indent=2)+'\n')
print('Probed all required UHD, 360p and surround-audio fixtures before starting the app tests.',flush=True)

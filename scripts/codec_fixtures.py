"""Probe prebuilt local files required by native codec assertions; no generation."""
from pathlib import Path
import hashlib, json, os, subprocess, sys

if os.environ.get('GITHUB_ACTIONS') != 'true':
    raise SystemExit('Media verification runs only on disposable hosted runners.')
folder = Path(sys.argv[1]).resolve()
if folder.parts[-3:] != ('.qa-native', 'runtime', '.tools'):
    raise SystemExit('Unexpected synthetic media directory')

records={}
for name in ('sample.mp4','hevc-main10-4k.mp4','four-k.mp4','multi-audio.mp4','audio-ac3.mka','audio-eac3.mka','audio-dca.mka','audio-truehd.mka','network.mp4'):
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
    if name=='network.mp4':
        # The outage test stops delivery after 350 KB for seven seconds. A
        # low-bitrate clip can buffer through that fault and never exercise
        # recovery. Verify its required media rate before starting Android.
        assert any(s.get('codec_type')=='video' and int(s.get('bit_rate',0))>=1100000 and float(s.get('duration',0))>=31 for s in probe), 'Network fixture must be 32-second constant-rate video; retain its existing audio'
    records[name]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size,'streams':[{k:s[k] for k in ('codec_name','codec_type','width','height','pix_fmt','channels','bit_rate','duration') if k in s} for s in probe]}
(folder/'codec-fixtures.json').write_text(json.dumps(records,indent=2)+'\n')
print('Probed all required UHD, 360p and surround-audio fixtures before starting the app tests.',flush=True)

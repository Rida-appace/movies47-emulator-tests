"""Small synthetic media for optimized APK functional checks, not UHD throughput claims."""
from pathlib import Path
import hashlib,json,os,subprocess
assert os.environ.get('GITHUB_ACTIONS')=='true','Disposable hosted encoding only'
root=Path('.release-benchmark/media');root.mkdir(parents=True,exist_ok=True)
def encode(name,args):subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y',*args,str(root/(name+'.mp4'))],check=True,timeout=180)
base=['-f','lavfi','-i','testsrc2=size=320x180:rate=25','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','30','-c:v','libx264','-preset','ultrafast','-threads','2','-crf','32','-pix_fmt','yuv420p','-ac','2']
encode('aac',base+['-c:a','aac','-b:a','128k','-movflags','+faststart'])
encode('eac3',['-i',str(root/'aac.mp4'),'-c:v','copy','-c:a','eac3','-b:a','192k','-ac','2','-movflags','+faststart'])
encode('eightk',['-f','lavfi','-i','color=c=navy:size=7680x4320:rate=1','-t','2','-c:v','libx265','-preset','ultrafast','-threads','2','-x265-params','pools=1:frame-threads=1:log-level=error','-pix_fmt','yuv420p','-tag:v','hvc1','-movflags','+faststart'])
encode('hevc4k',['-f','lavfi','-i','color=c=teal:size=3840x2160:rate=24','-f','lavfi','-i','sine=frequency=550:duration=12','-t','12','-c:v','libx265','-preset','ultrafast','-threads','2','-x265-params','pools=1:frame-threads=1:log-level=error','-pix_fmt','yuv420p10le','-tag:v','hvc1','-c:a','aac','-ac','2','-movflags','+faststart'])
records={}
for p in root.glob('*.mp4'):
 streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(p)],text=True))['streams']
 if p.stem=='eightk':assert any(s.get('width')==7680 and s.get('height')==4320 for s in streams)
 if p.stem=='hevc4k':assert any(s.get('width')==3840 and s.get('height')==2160 and s.get('pix_fmt')=='yuv420p10le' for s in streams)
 if p.stem=='eac3':assert any(s.get('codec_name')=='eac3' for s in streams)
 records[p.name]={'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'streams':[{k:s[k] for k in ('codec_name','codec_type','width','height','channels','r_frame_rate') if k in s} for s in streams],'notARealDevicePerformanceBenchmark':True}
(root/'manifest.json').write_text(json.dumps(records,indent=2)+'\n')

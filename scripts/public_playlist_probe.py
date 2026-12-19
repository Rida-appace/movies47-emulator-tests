"""Observe only the explicitly requested public playlist and three public news sources."""
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit
import json,hashlib,subprocess,sys,datetime
url='https://iptv-org.github.io/iptv/index.m3u'
with urlopen(url,timeout=30) as response:raw=response.read(8*1024*1024)
assert raw.startswith(b'#EXTM3U') and len(raw)<8*1024*1024
lines=raw.decode('utf-8-sig').splitlines();samples=[]
for prefix in ('Al Jazeera English','DW English','Bloomberg TV Europe'):
 for i,line in enumerate(lines):
  if line.startswith('#EXTINF:') and (','+prefix) in line:
   address=next(x for x in lines[i+1:] if x and not x.startswith('#'));item={'name':prefix,'host':urlsplit(address).hostname};samples.append(item)
   if urlsplit(address).scheme not in ('http','https'):
    item['networkError']='UnsupportedScheme';break
   try:
    with urlopen(address,timeout=15) as response:item['http']=response.status;item['hlsHeader']=response.read(65536).startswith(b'#EXTM3U')
   except HTTPError as e:item['http']=e.code
   except Exception as e:item['networkError']=type(e).__name__
   try:
    probe=subprocess.run(['ffprobe','-v','error','-rw_timeout','7000000','-analyzeduration','3000000','-probesize','1000000','-show_entries','stream=codec_type,codec_name,width,height,r_frame_rate','-of','json',address],capture_output=True,text=True,timeout=25)
    item['probeExit']=probe.returncode
    if probe.returncode==0:item['streams']=json.loads(probe.stdout).get('streams',[])
   except Exception as e:item['probeError']=type(e).__name__
   break
report={'playlist':url,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'entries':sum(x.startswith('#EXTINF:') for x in lines),'samples':samples,'observationalNotAnAppVerdict':True};Path(sys.argv[1]).write_text(json.dumps(report,indent=2)+'\n');print('Recorded public playlist/source availability; no credentials or restrictions bypassed.',flush=True)

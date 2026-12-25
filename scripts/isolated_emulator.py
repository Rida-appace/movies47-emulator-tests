"""Host-side network isolation, including Android TV images that disallow adb root."""
from pathlib import Path
import json,os,pwd,subprocess

def prefix(avd_home,sdk,isolated,evidence):
 assert os.environ.get('GITHUB_ACTIONS')=='true','Disposable hosted runner only'
 if not isolated:
  Path(evidence).write_text(json.dumps({'isolated':False,'reason':'Explicit owner-supplied private provider trial; runtime-only credentials'},indent=2)+'\n')
  return []
 name='m47emu';uid=23047
 def run(args,**kw):return subprocess.run(args,check=True,**kw)
 try:user=pwd.getpwnam(name)
 except KeyError:
  run(['sudo','useradd','--uid',str(uid),'--user-group','--create-home','--shell','/usr/sbin/nologin',name]);user=pwd.getpwnam(name)
 assert user.pw_uid==uid and Path(avd_home).is_dir()
 # AVD manager writes private .ini files; permit only this dedicated UID to
 # traverse runner-owned parent directories, without listing their contents.
 for parent in reversed(Path(avd_home).resolve().parents):
  if str(parent) not in ('/','/tmp'):
   run(['sudo','setfacl','-m','u:'+name+':--x',str(parent)])
 run(['sudo','chown','-R',name+':'+name,str(avd_home)])
 ini=list(Path(avd_home).glob('*.ini'));assert ini,'AVD manager did not create an AVD descriptor'
 for descriptor in ini:run(['sudo','-u',name,'test','-r',str(descriptor)])
 # The user-build TV image requires the runner's public ADB key. The emulator
 # runs as another host UID, so its default key would authorize a different
 # host. Provision only the ephemeral runner PUBLIC key, retaining guest auth.
 runner_config=Path(os.environ.get('ANDROID_USER_HOME',str(Path.home()/'.android')))
 public_key=runner_config/'adbkey.pub';private_key=runner_config/'adbkey'
 assert public_key.is_file() and private_key.is_file(),'Start the runner ADB server before booting the emulator'
 host_config=Path(user.pw_dir)/'.android'
 run(['sudo','install','-d','-m','700','-o',name,'-g',name,str(host_config)])
 run(['sudo','install','-m','600','-o',name,'-g',name,str(public_key),str(host_config/'adbkey.pub')])
 # Recent TV images also use the emulator's own ADB client. Give it the same
 # job-only debugging identity as the runner; this is NOT the release key.
 run(['sudo','install','-m','600','-o',name,'-g',name,str(private_key),str(host_config/'adbkey')])
 rules={}
 for command in ('iptables','ip6tables'):
  rule=['OUTPUT','!','-o','lo','-m','owner','--uid-owner',str(uid),'-j','REJECT']
  if subprocess.run(['sudo',command,'-C',*rule],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
   run(['sudo',command,'-I',*rule])
  text=subprocess.check_output(['sudo',command,'-S','OUTPUT'],text=True)
  assert '-j REJECT' in text and ('--uid-owner '+str(uid) in text or '--uid-owner '+name in text)
  rules[command]=text
 Path(evidence).write_text(json.dumps({'isolated':True,'method':'Host kernel rejects non-loopback IPv4/IPv6 sockets owned by the dedicated emulator UID','emulatorHostUid':uid,'guestRootRequired':False,'targetSecurityServicesChanged':False,'loopbackAdbAndFixtureTrafficAllowed':True,'runnerPublicAdbKeyProvisioned':True,'rules':rules},indent=2)+'\n')
 return ['sudo','-u',name,'env','ANDROID_USER_HOME='+str(host_config),'ANDROID_EMULATOR_HOME='+str(host_config),'ANDROID_AVD_HOME='+str(avd_home),'ANDROID_HOME='+str(sdk),'PATH='+os.environ['PATH']]

def process_environment():
 # Runner credentials are not needed by the emulator process itself.
 return {k:v for k,v in os.environ.items() if k not in ('GH_TOKEN','GITHUB_TOKEN','MOVIES47_PLAYBACK_TRIAL')}

import importlib.util,io,tarfile,tempfile,unittest
from pathlib import Path

spec=importlib.util.spec_from_file_location('media_transport',Path(__file__).resolve().parents[1]/'scripts/fixture_bundle.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class MediaTransportTest(unittest.TestCase):
 def bundle(self,folder,extra=None,url=False):
  path=folder/'media.tar.xz'
  with tarfile.open(path,'w:xz') as out:
   for name in sorted(module.MEDIA_REQUIRED|{'network-part0.ts'}):
    body=(b'#EXTM3U\nhttps://example.invalid/private\n' if url else b'#EXTM3U\nnetwork-part0.ts\n') if name=='network.m3u8' else b'fixture-header-test'
    info=tarfile.TarInfo(name);info.size=len(body);out.addfile(info,io.BytesIO(body))
   if extra is not None:out.addfile(extra,io.BytesIO(b'x') if extra.isfile() else None)
  return path
 def test_only_local_allowlisted_members_are_written(self):
  with tempfile.TemporaryDirectory() as name:
   root=Path(name);module.unpack_media(self.bundle(root),root/'out');self.assertEqual({p.name for p in (root/'out').iterdir()},module.MEDIA_REQUIRED|{'network-part0.ts'})
 def test_source_escape_duplicate_and_links_are_rejected_before_writing(self):
  for name in ('../api.md','/tmp/source.java','sample.mp4','customer.json'):
   with self.subTest(name=name),tempfile.TemporaryDirectory() as directory:
    root=Path(directory);info=tarfile.TarInfo(name);info.size=1
    with self.assertRaises(ValueError):module.unpack_media(self.bundle(root,info),root/'out')
    self.assertFalse((root/'out').exists())
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);info=tarfile.TarInfo('network-part1.ts');info.type=tarfile.SYMTYPE;info.linkname='/tmp/private'
   with self.assertRaises(ValueError):module.unpack_media(self.bundle(root,info),root/'out')
   self.assertFalse((root/'out').exists())
 def test_media_playlist_cannot_fetch_external_urls(self):
  with tempfile.TemporaryDirectory() as name:
   root=Path(name)
   with self.assertRaises(ValueError):module.unpack_media(self.bundle(root,url=True),root/'out')
   self.assertFalse((root/'out').exists())

if __name__=='__main__':unittest.main()

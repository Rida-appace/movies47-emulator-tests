from pathlib import Path
import importlib.util
import io
import tarfile
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('fixture_bundle', Path(__file__).resolve().parents[1] / 'scripts/fixture_bundle.py')
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)

class FixtureTransportTest(unittest.TestCase):
    def archive(self, path, extra=None, omit=None):
        with tarfile.open(path, 'w') as archive:
            for name in sorted(bundle.ALLOWED - ({omit} if omit else set())):
                entry = tarfile.TarInfo(name)
                entry.size = 1
                archive.addfile(entry, io.BytesIO(b'x'))
            if extra:
                archive.addfile(extra, io.BytesIO(b'x') if extra.isfile() else None)

    def test_complete_allowlisted_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.archive(root / 'input.tar')
            bundle.unpack(root / 'input.tar', root / 'runtime')
            self.assertEqual({p.relative_to(root / 'runtime').as_posix() for p in (root / 'runtime').rglob('*') if p.is_file()}, bundle.ALLOWED)

    def test_rejects_escape_source_duplicate_and_link_before_writing(self):
        for name, link in [('../api.md', False), ('android/app/src/main/Private.java', False),
                           (sorted(bundle.ALLOWED)[0], False), (sorted(bundle.ALLOWED)[0], True)]:
            with self.subTest(name=name, link=link), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                entry = tarfile.TarInfo(name)
                entry.size = 1
                if link:
                    entry.type = tarfile.SYMTYPE
                    entry.linkname = '/tmp/private'
                    entry.size = 0
                self.archive(root / 'input.tar', entry)
                with self.assertRaises(ValueError):
                    bundle.unpack(root / 'input.tar', root / 'runtime')
                self.assertFalse((root / 'runtime').exists())

    def test_rejects_incomplete_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.archive(root / 'input.tar', omit=sorted(bundle.ALLOWED)[0])
            with self.assertRaises(ValueError):
                bundle.unpack(root / 'input.tar', root / 'runtime')

    def test_rejects_customer_release_and_shell_names(self):
        valid = ['owner/tests', 'qa-emulator-20261217-check', 'qa-native-1.13.0-6ea9463.tar.xz', 'a' * 64]
        bundle.validate_metadata(*valid)
        for index, invalid in [(0, 'owner/tests;echo'), (1, 'v1.13.0'), (2, '../input.tar.xz'), (3, 'abcd')]:
            values = valid.copy()
            values[index] = invalid
            with self.assertRaises(ValueError):
                bundle.validate_metadata(*values)

if __name__ == '__main__':
    unittest.main()

"""Validate and transport temporary compiled fixtures through an unpublished QA draft."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile

ALLOWED = {
    'android/app/build/outputs/apk/mobile/debug/app-mobile-debug.apk',
    'android/app/build/outputs/apk/tv/debug/app-tv-debug.apk',
    'android/app/build/outputs/apk/androidTest/mobile/debug/app-mobile-debug-androidTest.apk',
    'android/app/build/outputs/apk/androidTest/tv/debug/app-tv-debug-androidTest.apk',
    'scripts/ci_android_tests.py',
    'scripts/fixture_server.py',
}
MEDIA_ENTRY = '.tools/prebuilt-fixtures.tar.xz'
MEDIA_REQUIRED = {'sample.mp4','four-k.mp4','hevc-main10-4k.mp4','multi-audio.mp4','audio-ac3.mka','audio-eac3.mka','audio-dca.mka','audio-truehd.mka','network.ts','network.mp4','network.m3u8'}
def unpack_media(bundle, destination):
    with tarfile.open(bundle) as archive:
        members=archive.getmembers(); found=set(); total=0
        for member in members:
            if (not member.isfile() or member.name in found or member.size>100*1024*1024
                or member.name not in MEDIA_REQUIRED and not re.fullmatch(r'network-part(?:[0-9]|[12][0-9]|3[01])\.ts',member.name)):
                raise ValueError('Unexpected media archive member')
            found.add(member.name);total+=member.size
        if not MEDIA_REQUIRED<=found or 'network-part0.ts' not in found or total>400*1024*1024:
            raise ValueError('Incomplete or oversized prebuilt media')
        manifest=archive.extractfile('network.m3u8').read().decode('utf-8')
        for line in manifest.splitlines():
            if line and not line.startswith('#') and not re.fullmatch(r'network-part\d{1,2}\.ts',line):
                raise ValueError('Only local HLS media references are accepted')
        for member in members:
            path=destination/member.name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(archive.extractfile(member).read())


def validate_metadata(repo, tag, name, digest):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('Invalid repository')
    if not re.fullmatch(r'qa-emulator-[A-Za-z0-9][A-Za-z0-9.-]{1,70}', tag):
        raise ValueError('Only dedicated QA tags are accepted')
    if not re.fullmatch(r'qa-native-\d+\.\d+\.\d+-[a-f0-9]{7,40}\.tar\.xz', name):
        raise ValueError('Invalid QA bundle name')
    if not re.fullmatch(r'[a-f0-9]{64}', digest):
        raise ValueError('Invalid SHA-256')

def unpack(bundle, destination):
    # Validate every header before writing anything. Links and duplicate members
    # are rejected, as are unexpected application/source/credential paths.
    with tarfile.open(bundle) as archive:
        members = archive.getmembers()
        found = set()
        for member in members:
            if (not member.isfile() or member.name not in ALLOWED | {MEDIA_ENTRY} or member.name in found
                    or member.size > 100 * 1024 * 1024):
                raise ValueError('Unexpected archive member')
            found.add(member.name)
        if found not in (ALLOWED, ALLOWED | {MEDIA_ENTRY}):
            raise ValueError('Incomplete compiled fixture bundle')
        for member in members:
            output = destination / member.name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(archive.extractfile(member).read())

def main():
    repo = os.environ['GITHUB_REPOSITORY']
    tag = os.environ['RELEASE_TAG']
    name = os.environ['BUNDLE_NAME']
    digest = os.environ['BUNDLE_SHA']
    validate_metadata(repo, tag, name, digest)
    folder = Path('.qa-native')
    runtime = folder / 'runtime'
    def gh(*parts):
        return subprocess.check_output(['gh', *parts], text=True)
    def release():
        data = json.loads(gh('release', 'view', tag, '--repo', repo, '--json', 'isDraft,assets'))
        if not data['isDraft']:
            raise ValueError('QA transport must remain an unpublished draft')
        return data
    action = sys.argv[1]
    if action == 'prepare':
        data = release()
        asset = next(item for item in data['assets'] if item['name'] == name)
        if asset['digest'] != 'sha256:' + digest:
            raise ValueError('Release asset digest does not match the frozen input')
        folder.mkdir(exist_ok=True)
        gh('release', 'download', tag, '--repo', repo, '--pattern', name, '--dir', str(folder))
        bundle = folder / name
        if hashlib.sha256(bundle.read_bytes()).hexdigest() != digest:
            raise ValueError('Downloaded fixture digest mismatch')
        unpack(bundle, runtime)
        media = runtime / '.tools/sample.mp4'
        media.parent.mkdir(parents=True, exist_ok=True)
        archive=runtime/MEDIA_ENTRY
        if not archive.is_file():
            raise ValueError('Prebuilt local media archive required; this runner does not generate audio')
        unpack_media(archive,media.parent)
        subprocess.run([sys.executable, str(Path(__file__).resolve().with_name('codec_fixtures.py')), str(media.parent)], check=True, timeout=120)
        for required in ('network.ts', 'network.mp4', 'network.m3u8', 'network-part0.ts'):
            if not (media.parent / required).is_file() or (media.parent / required).stat().st_size == 0:
                raise ValueError('Required synthetic streaming media missing: ' + required)
        with (media.parent / 'fixture.log').open('wb') as output:
            subprocess.Popen([sys.executable, str(runtime / 'scripts/fixture_server.py')],
                             stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                             start_new_session=True)
        print('Verified compiled fixtures and prebuilt local media; no audio generated.', flush=True)
    elif action == 'collect':
        release()
        target = os.environ['DEVICE_TARGET']
        if target not in ('tv', 'mobile', 'tablet', 'legacy'):
            raise ValueError('Invalid device target')
        source = runtime / '.tools/ci-results' / ('tv' if target == 'tv' else 'mobile')
        if source.exists():
            fixture_log = runtime / '.tools/fixture.log'
            if fixture_log.is_file():
                shutil.copy2(fixture_log, source / 'fixture.log')
            codec_record=runtime/'.tools/codec-fixtures.json'
            if codec_record.is_file():
                shutil.copy2(codec_record,source/'codec-fixtures.json')
            output = folder / ('qa-results-' + target + '-' + os.environ['GITHUB_RUN_ID'] + '.tar.gz')
            with tarfile.open(output, 'w:gz') as archive:
                archive.add(source, arcname=target)
            gh('release', 'upload', tag, str(output), '--repo', repo, '--clobber')
            print('Retained synthetic evidence in the unpublished QA draft.', flush=True)
    elif action == 'cleanup':
        asset = next((item for item in release()['assets'] if item['name'] == name), None)
        if asset:
            url = asset['apiUrl']
            if not url.startswith('https://api.github.com/repos/' + repo + '/releases/assets/'):
                raise ValueError('Unexpected release asset URL')
            gh('api', '--method', 'DELETE', url)
        print('Removed temporary input. No release was published.', flush=True)
    else:
        raise SystemExit('Expected prepare, collect or cleanup')

if __name__ == '__main__':
    main()

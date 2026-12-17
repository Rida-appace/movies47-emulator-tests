"""Validate and transport temporary compiled fixtures through an unpublished QA draft."""
from pathlib import Path
import hashlib
import json
import os
import re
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
            if (not member.isfile() or member.name not in ALLOWED or member.name in found
                    or member.size > 100 * 1024 * 1024):
                raise ValueError('Unexpected archive member')
            found.add(member.name)
        if found != ALLOWED:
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
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
                        '-f', 'lavfi', '-i', 'color=c=navy:size=320x180:rate=24',
                        '-f', 'lavfi', '-i', 'sine=frequency=440:duration=30', '-t', '30',
                        '-c:v', 'libx264', '-threads', '2', '-preset', 'ultrafast',
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ac', '2',
                        '-movflags', '+faststart', str(media)], check=True, timeout=120)
        with (media.parent / 'fixture.log').open('wb') as output:
            subprocess.Popen([sys.executable, str(runtime / 'scripts/fixture_server.py')],
                             stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                             start_new_session=True)
        print('Verified compiled fixture pair and generated synthetic media.', flush=True)
    elif action == 'collect':
        release()
        target = os.environ['DEVICE_TARGET']
        if target not in ('tv', 'mobile', 'tablet'):
            raise ValueError('Invalid device target')
        source = runtime / '.tools/ci-results' / ('tv' if target == 'tv' else 'mobile')
        if source.exists():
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

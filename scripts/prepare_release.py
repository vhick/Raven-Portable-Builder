"""Select only the verified packages. Never publish the shared builder work tree."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from download_official import stable_version
from verify_package import verify

ROOT = Path(__file__).resolve().parents[1]
ENGINES = {
    'official': ('official',),
    'custom-nsis': ('custom-nsis',),
    'both': ('official', 'custom-nsis'),
    'zip-only': (),
}


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_payload(stage, extracted, engine):
    # The independent NSIS installer uses a temporary subdirectory inside the archive.
    roots = [p.parents[2] for p in extracted.rglob('appinfo.ini')
             if p.parent.name.lower() == 'appinfo' and p.parent.parent.name.lower() == 'app'
             and (p.parents[2] / 'RavenPortable.exe').is_file()]
    if len(roots) != 1:
        raise ValueError(f'{engine}: cannot identify a unique RavenPortable payload')
    payload = roots[0]
    for data in {payload / 'Data', extracted / 'Data'}:
        if data.exists() and (not data.is_dir() or any(data.iterdir())):
            raise ValueError(f'{engine}: unexpected user Data in installer')
    # Custom NSIS installs only the launcher, App and Other. The official engine also
    # installs the root HTML file. Both must contain the complete self-contained app.
    for source in stage.rglob('*'):
        if not source.is_file():
            continue
        relative = source.relative_to(stage)
        if engine == 'custom-nsis' and relative.as_posix() == 'help.html':
            continue
        dest = payload / relative
        if not dest.is_file() or sha256(dest) != sha256(source):
            raise ValueError(f'{engine}: missing or changed installer content: {relative}')


def inspect_installer(stage, path, engine):
    seven = shutil.which('7z') or shutil.which('7za')
    if not seven:
        for key in ('ProgramFiles', 'ProgramFiles(x86)'):
            if key in os.environ:
                candidate = Path(os.environ[key]) / '7-Zip' / '7z.exe'
                if candidate.is_file():
                    seven = str(candidate)
                    break
    if not seven:
        raise RuntimeError('7-Zip is required for installer inspection')
    with tempfile.TemporaryDirectory(prefix='raven-check-') as temp:
        subprocess.run([seven, 'x', '-bd', '-y', '-o' + temp, str(path)], check=True, timeout=180)
        check_payload(stage, Path(temp), engine)


def prepare(root, env):
    engine = env['ENGINE']
    if engine not in ENGINES:
        raise ValueError('Unknown Raven packaging engine')
    selected = ENGINES[engine]
    stage = root / 'work' / 'stage' / 'RavenPortable'
    if not stage.is_dir() or (stage / 'Data').exists():
        raise ValueError('Expected a clean installer source without Data')
    tag = json.loads((root / 'work/download/source.json').read_text(encoding='utf-8'))['tag']
    version = stable_version(tag)
    revision = env['BUILDER_REVISION']
    run, attempt = env['GITHUB_RUN_ID'], env['GITHUB_RUN_ATTEMPT']
    if not re.fullmatch(r'v[0-9]+(?:\.[0-9]+)+', revision) or not re.fullmatch(r'[0-9]+-[0-9]+', f'{run}-{attempt}'):
        raise ValueError('Invalid builder revision or workflow run identifiers')
    release_tag = f'portable-raven-{tag}-builder-{revision}-{run}-{attempt}'
    if selected and (env['APP_ID'] != 'RavenPortable' or env['APP_VERSION'] != version):
        raise ValueError('Package Builder returned an unexpected Raven identity or version')

    dist = root / 'dist'
    archive = dist / f'RavenPortable-{tag}-Windows-x64.zip'
    if set(dist.iterdir()) != {archive} or verify(archive) != tag:
        raise ValueError('Expected only the current Raven ZIP before collecting installers')
    packages = [archive]
    for kind in selected:
        key = 'OFFICIAL' if kind == 'official' else 'CUSTOM'
        output = Path(env[f'{key}_FILE'])
        expected_hash = env[f'{key}_SHA'].lower()
        name = f'RavenPortable_{version}_{kind}-{revision}.paf.exe'
        expected_path = Path(env['RUNNER_TEMP']) / 'raven-upb' / name
        if (output.is_symlink() or not output.is_file()
                or output.resolve() != expected_path.resolve() or output.name != name):
            raise ValueError(f'{kind}: unexpected installer output path')
        if sha256(output) != expected_hash:
            raise ValueError(f'{kind}: installer checksum mismatch')
        inspect_installer(stage, output, kind)
        final = dist / name
        shutil.copyfile(output, final)
        if sha256(final) != expected_hash:
            raise ValueError(f'{kind}: final installer checksum mismatch')
        packages.append(final)

    # The publisher creates its own consolidated checksum file on release runs.
    # This local one is for the build artifact. Only exact package names go to the action.
    packages.sort(key=lambda p: p.name)
    sums = ''.join(f'{sha256(p)}  {p.name}\n' for p in packages)
    (dist / 'SHA256SUMS.txt').write_bytes(sums.encode('utf-8'))
    output = {'version': tag, 'tag': release_tag,
              'files': ';'.join(p.relative_to(root).as_posix() for p in packages)}
    print(sums)
    return output, sums


if __name__ == '__main__':
    result, sums = prepare(ROOT, os.environ)
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as stream:
        for key, value in result.items():
            print(f'{key}={value}', file=stream)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as stream:
        print(f"## Raven Portable {result['version']} for Windows x64\n", file=stream)
        print('Verified packages and SHA-256 checksums\n\n```text\n' + sums + '```', file=stream)

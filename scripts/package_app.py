"""Stage a clean installer source and a standalone ZIP from the same Raven build."""
import json
from pathlib import Path
import shutil
import zipfile

from download_official import stable_version

ROOT = Path(__file__).resolve().parents[1]
DATA_DIRS = ('Data/LocalAppData/Raven', 'Data/Temp', 'Data/TraceGuard')


def build(root=ROOT):
    root = Path(root)
    work = root / 'work'
    stage = work / 'stage' / 'RavenPortable'
    source = Path((work / 'source_path.txt').read_text(encoding='utf-8').strip())
    release = work / 'download' / 'source.json'
    tag = json.loads(release.read_text(encoding='utf-8'))['tag']
    version = stable_version(tag)
    binaries = [p for p in source.iterdir() if p.is_file() and p.name.lower() == 'raven.exe']
    if len(binaries) != 1:
        raise ValueError('Expected one official Raven.exe in the source folder')
    if stage.exists():
        raise FileExistsError('Use a clean work directory to avoid mixing app versions')
    stage.mkdir(parents=True)
    app = stage / 'App' / 'Raven'
    shutil.copytree(source, app)
    if binaries[0].name != 'Raven.exe':
        (app / binaries[0].name).rename(app / 'Raven.exe')
    shutil.copy2(work / 'RavenPortable.exe', stage)
    # The official 3.9.26 installer requires an HTML page beside the launcher.
    shutil.copy2(root / 'help.html', stage)
    info = stage / 'App' / 'AppInfo'
    info.mkdir()
    for name in ('appicon.ico', 'appicon_1.ico', 'appicon_2.ico'):
        shutil.copy2(work / 'appicon.ico', info / name)
    for size in (16, 32, 128):
        shutil.copy2(work / 'icons' / f'appicon_{size}.png', info)
    (info / 'appinfo.ini').write_text(f'''[Format]
Type=PortableApps.comFormat
Version=3.8

[Details]
Name=Raven Portable
AppID=RavenPortable
Publisher=mjishnu & Portable Builder
Homepage=https://github.com/mjishnu/Raven
Category=Utilities
Description=Portable Raven Microsoft Store alternative client
Language=Multilingual

[License]
Shareable=true
OpenSource=true
Freeware=true
CommercialUse=true

[Version]
PackageVersion={version}
DisplayVersion={version}

[Control]
Icons=1
Start=RavenPortable.exe
''', encoding='utf-8')

    other = stage / 'Other'
    (other / 'Source').mkdir(parents=True)
    shutil.copy2(root / 'Other' / 'Manage-RavenJunction.ps1', other)
    shutil.copy2(root / 'Other' / 'Source' / 'installer.ini', other / 'Source')
    shutil.copy2(root / 'README.md', other / 'BUILDER-README.txt')
    shutil.copy2(root / 'LICENSE-BUILDER.txt', other)
    shutil.copy2(work / 'download' / 'UPSTREAM-LICENSE.txt', other / 'RAVEN-APACHE-2-LICENSE.txt')
    shutil.copy2(release, other / 'upstream-source.json')

    dist = root / 'dist'
    dist.mkdir(exist_ok=True)
    output = dist / f'RavenPortable-{tag}-Windows-x64.zip'
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for item in sorted(stage.rglob('*')):
            if item.is_file():
                archive.write(item, item.relative_to(stage.parent).as_posix())
        # Preserve the v1.1 ZIP layout without ever staging a user profile for NSIS.
        for directory in DATA_DIRS:
            archive.writestr(f'RavenPortable/{directory}/.keep', b'')
    print('Created', output, 'bytes', output.stat().st_size)
    return output


if __name__ == '__main__':
    build()

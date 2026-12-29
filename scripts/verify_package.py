"""Verify the portable ZIP before handing its stage to the installer builder."""
import configparser
import json
from pathlib import Path
import zipfile

from download_official import stable_version
from package_app import DATA_DIRS


def verify(zip_path):
    prefix = 'RavenPortable/'
    placeholders = {prefix + folder + '/.keep' for folder in DATA_DIRS}
    expected = placeholders | {prefix + name for name in (
        'RavenPortable.exe', 'help.html', 'App/Raven/Raven.exe',
        'App/AppInfo/appinfo.ini', 'App/AppInfo/appicon.ico',
        'App/AppInfo/appicon_16.png', 'App/AppInfo/appicon_32.png',
        'App/AppInfo/appicon_128.png', 'Other/Manage-RavenJunction.ps1',
        'Other/Source/installer.ini', 'Other/RAVEN-APACHE-2-LICENSE.txt',
        'Other/LICENSE-BUILDER.txt', 'Other/upstream-source.json',
    )}
    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())
        if len({n.casefold() for n in names}) != len(z.infolist()):
            raise ValueError('Duplicate paths in Raven ZIP')
        if missing := expected - names:
            raise ValueError(f'Missing package entries: {sorted(missing)}')
        for name in names:
            if not name.startswith(prefix) or '..' in name.split('/') or '\\' in name or ':' in name:
                raise ValueError(f'Unexpected ZIP path: {name}')
            if name.lower().endswith(('.paf.exe', '.msix', '.msi')):
                raise ValueError('Unexpected installer in portable ZIP')
            if name.lower().startswith('ravenportable/data/'):
                if name not in placeholders or z.getinfo(name).file_size:
                    raise ValueError('Refusing to package user data')
        if bad := z.testzip():
            raise ValueError(f'ZIP CRC error: {bad}')
        html = z.read(prefix + 'help.html').decode('utf-8').lower()
        if '<html' not in html or '<body' not in html or 'ravenportable.exe' not in html:
            raise ValueError('Invalid Raven help.html')
        info = configparser.ConfigParser(interpolation=None)
        info.read_string(z.read(prefix + 'App/AppInfo/appinfo.ini').decode('utf-8'))
        tag = json.loads(z.read(prefix + 'Other/upstream-source.json'))['tag']
        version = stable_version(tag)
        if (info['Details']['AppID'] != 'RavenPortable'
                or info['Control']['Start'] != 'RavenPortable.exe'
                or info['Version']['PackageVersion'] != version
                or info['Version']['DisplayVersion'] != version):
            raise ValueError('Raven identity, version or launcher mismatch')
    print('PASS: Raven portable ZIP, version, help, icon, launcher and empty Data placeholders.')
    return tag


if __name__ == '__main__':
    found = list(Path('dist').glob('*.zip'))
    if len(found) != 1:
        raise ValueError('Expected exactly one final ZIP')
    verify(found[0])

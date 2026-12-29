import sys
from unittest import mock
import json
import pathlib
import shutil
import stat
import tempfile
import unittest
import zipfile

ROOT=pathlib.Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / 'scripts'))
import download_official as download
import unpack_official as unpack
import package_app as package
import verify_package as verify
import prepare_release as release


def fixture(r):
    app=r/'work'/'source'/'somefolder'; app.mkdir(parents=True)
    (app/'raven.exe').write_bytes(b'MZ--sample')
    (app/'file1.dat').write_bytes(b'data')
    (app/'file2.dat').write_bytes(b'data2')
    (app/'file3.dat').write_bytes(b'data3')
    (r/'work'/'source_path.txt').write_text(str(app),encoding='utf-8')
    (r/'work'/'RavenPortable.exe').write_bytes(b'MZ--launcher')
    (r/'work'/'appicon.ico').write_bytes(b'\x00\x00\x01\x00')
    (r/'work'/'icons').mkdir()
    for size in (16,32,128): (r/'work'/'icons'/f'appicon_{size}.png').write_bytes(b'\x89PNG')
    shutil.copytree(ROOT/'Other',r/'Other')
    for name in ('LICENSE-BUILDER.txt', 'help.html'):
        shutil.copy2(ROOT / name, r / name)
    (r/'README.md').write_text('test')
    (r/'work'/'download').mkdir()
    (r/'work'/'download'/'source.json').write_text(json.dumps({'tag':'v1.1.1.0'}))
    (r/'work'/'download'/'UPSTREAM-LICENSE.txt').write_text('Apache License Version 2.0')


class BuilderTests(unittest.TestCase):
    def test_01_latest_tag_endpoint(self):
        self.assertEqual(download.version_endpoint('latest'),download.API+'latest')
    def test_02_official_tag_endpoint(self):
        self.assertEqual(download.version_endpoint('v1.1.1.0'),download.API+'tags/v1.1.1.0')
    def test_03_tag_injection_rejected(self):
        for bad in ('v1.1.1.0/../../evil','v1.1.1-beta','main','v1.1.1.0;whoami'):
            with self.subTest(tag=bad), self.assertRaises(ValueError): download.version_endpoint(bad)
    def test_04_select_only_x64_self_contained(self):
        release={'assets':[{'name':'raven_cert.zip'},{'name':'Raven-v1.1.1.0-win-x86-self-contained.zip'},
                           {'name':'Raven-v1.1.1.0-win-x64.zip'},{'name':'Raven-v1.1.1.0-win-x64-self-contained.zip'}]}
        self.assertEqual(download.select_asset(release)['name'],'Raven-v1.1.1.0-win-x64-self-contained.zip')
    def test_05_reject_ambiguous_assets(self):
        with self.assertRaises(ValueError): download.select_asset({'assets':[{'name':'x-win-x64-self-contained.zip'}]})
    def test_06_reject_zip_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            f=pathlib.Path(temp)/'bad.zip'
            with zipfile.ZipFile(f,'w') as z: z.writestr('../escape.exe','evil')
            with self.assertRaises(ValueError): unpack.unpack(f,pathlib.Path(temp)/'out')
    def test_07_reject_zip_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            f=pathlib.Path(temp)/'bad.zip'
            info=zipfile.ZipInfo('link')
            info.create_system=3; info.external_attr=(stat.S_IFLNK | 0o777) <<16
            with zipfile.ZipFile(f,'w') as z: z.writestr(info,'target')
            with self.assertRaises(ValueError): unpack.unpack(f,pathlib.Path(temp)/'out')
    def test_08_nested_zip_discovery(self):
        with tempfile.TemporaryDirectory() as temp:
            path=pathlib.Path(temp); f=path/'in.zip'
            with zipfile.ZipFile(f,'w') as z:
                z.writestr('v1/x64/raven.exe','mock exe')
                z.writestr('v1/x64/raven.dll','mock dll')
                z.writestr('v1/x64/raven.deps.json','{}')
                z.writestr('v1/x64/test.dat','data')
            source=unpack.unpack(f,path/'work'/'extracted')
            self.assertEqual(source.name,'x64')
            self.assertEqual((path/'work'/'source_path.txt').read_text().strip(),str(source.resolve()))
    def test_09_reject_two_raven_exes(self):
        with tempfile.TemporaryDirectory() as temp:
            path=pathlib.Path(temp); f=path/'in.zip'
            with zipfile.ZipFile(f,'w') as z:
                for folder in ('x','y'):
                    z.writestr(folder+'/raven.exe','mock')
                    z.writestr(folder+'/test.dat','data')
            with self.assertRaises(ValueError): unpack.unpack(f,path/'work'/'extracted')
    def test_10_full_simulated_package(self):
        with tempfile.TemporaryDirectory() as temp:
            r=pathlib.Path(temp)
            fixture(r)
            output=package.build(r)
            verify.verify(output)
            with zipfile.ZipFile(output) as z:
                self.assertIn('RavenPortable/App/Raven/Raven.exe',z.namelist())
                self.assertNotIn('RavenPortable/App/Raven/raven.exe',z.namelist())
    def test_11_junction_exact_host_path_scoping(self):
        source=(ROOT/'Other'/'Manage-RavenJunction.ps1').read_text()
        for signal in ('ItemType Junction','HasValidOwner','Directory]::Delete','HostPath','TargetPath','MarkerPath'):
            self.assertIn(signal,source)
        self.assertNotIn('Delete($targetPath2)',source)
    def test_12_launcher_guardrails(self):
        source=(ROOT/'launcher'/'RavenPortable.cs').read_text()
        for signal in ('--portable-self-test','--traceguard-self-test','--registrytrace-self-test','--junction-self-test',
                       'Another Raven process','AnyRaven()','LocalApplicationData','RunJunction("unmount"'):
            self.assertIn(signal,source)
        self.assertLess(source.index('--portable-self-test'),source.index('File.Exists(binary)'))
    def test_13_registry_never_edits_hklm(self):
        source=(ROOT/'launcher'/'RegistryTraceGuard.cs').read_text()
        self.assertIn('@"Software\\Raven"',source)
        self.assertNotIn('Registry.LocalMachine.Delete',source)
        self.assertIn('PRESERVE pre-existing',source)
    def test_14_file_cleanup_requires_empty_directories(self):
        source=(ROOT/'launcher'/'TraceGuard.cs').read_text()
        self.assertIn('Directory.GetFileSystemEntries(dir).Length != 0',source)
        self.assertIn('Reparse(dir)',source)
        self.assertIn('before.Contains(path)',source)
    def test_15_workflow_manual_only(self):
        s=(ROOT/'.github'/'workflows'/'build-portable.yml').read_text()
        self.assertIn('workflow_dispatch:',s)
        self.assertNotIn('schedule:',s)
        self.assertIn('retention-days: 1',s)
        build, publish = s.split('\n  release:\n')
        self.assertIn('actions/upload-artifact@',build)
        self.assertIn('if: inputs.publish == false',build)
        self.assertIn('if: inputs.publish == true',publish)
        self.assertNotIn('contents: write',build)
        self.assertIn('contents: write',publish)
        self.assertNotIn('upload-artifact',publish)
        self.assertNotIn('download-artifact',s)
        self.assertIn("dry-run: 'true'",build)
        self.assertIn("dry-run: 'false'",publish)
        self.assertEqual(s.count("prune: 'false'"),2)
        self.assertLess(publish.index('*preview'), publish.index("dry-run: 'false'"))
        self.assertIn('registrytrace-self-test',s)
        self.assertIn('junction-self-test',s)
    def test_16_junction_fixture_is_staged_before_test(self):
        s=(ROOT/'.github'/'workflows'/'build-portable.yml').read_text()
        self.assertIn("'work').Path 'Other'",s)
        self.assertIn("Copy-Item -LiteralPath 'Other/Manage-RavenJunction.ps1'",s)
        self.assertIn("Test-Path -LiteralPath (Join-Path $testOther 'Manage-RavenJunction.ps1')",s)
        self.assertLess(s.index("Copy-Item -LiteralPath 'Other/Manage-RavenJunction.ps1'"), s.index('foreach ($test in @('))
        src=(ROOT/'launcher'/'RavenPortable.cs').read_text()
        self.assertIn('File.Exists(Script)',src)
        self.assertIn('junction-self-test.log',src)
        self.assertIn('Failed phase:',src)
    def test_17_upstream_icon_strict(self):
        s=(ROOT/'scripts'/'extract_icon.py').read_text()
        self.assertIn('RT_GROUP_ICON',s)
        self.assertIn('RT_ICON',s)
        self.assertIn('No extractable original icon group',s)

    def test_18_tag_commits_and_action_inputs(self):
        workflow = (ROOT / '.github/workflows/build-portable.yml').read_text()
        self.assertEqual(workflow.count('ref: refs/tags/v1.1.1'), 2)
        for repo, path, sha in (
            ('Portable-Package-Builder', 'packager', '8bb85bdd4c9f6a75920d626b99a67d77539b509a'),
            ('portable-release-publisher', 'publisher', 'cb64f86ac2d8c67506db5832de07f9ff58cbeaeb'),
        ):
            self.assertIn('repository: vhick/' + repo, workflow)
            self.assertLess(workflow.index(sha), workflow.index('uses: ./.shared/' + path))
        self.assertIn('source-dir: work/stage/RavenPortable', workflow)
        self.assertEqual(workflow.count('files: ${{ steps.verified.outputs.files }}'), 2)

    def test_19_download_response_must_be_stable_and_match_request(self):
        import io
        for tag, options in [('v1.2.0.0', {'draft': True}), ('v1.2.0.0', {'prerelease': True}),
                             ('v1.2.0.0\nfiles=x', {}), ('v1.1.1.0', {}), ('latest', {})]:
            response = io.BytesIO(json.dumps(dict(tag_name=tag, **options)).encode())
            with self.subTest(tag=tag, options=options), mock.patch.object(
                    download.urllib.request, 'urlopen', return_value=response) as api:
                with self.assertRaisesRegex(ValueError, 'stable|different release'):
                    download.download_asset('v1.2.0.0', 'unused.zip')
                api.assert_called_once()

    def test_20_live_asset_naming(self):
        other = ['raven_cert.zip', 'Raven-v1.2.0.0-win-arm64-self-contained.zip',
                 'Raven-v1.2.0.0-win-x86-self-contained.zip', 'Raven-v1.2.0.0-win-x64.zip']
        correct = 'Raven-v1.2.0.0-win-x64-self-contained.zip'
        assets = [{'name': n} for n in other + [correct]]
        self.assertEqual(download.select_asset({'assets': assets})['name'], correct)
        with self.assertRaises(ValueError):
            download.select_asset({'assets': assets + [assets[-1]]})


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        fixture(self.root)
        self.output = package.build(self.root)
        self.stage = self.root / 'work/stage/RavenPortable'
        self.env = dict(ENGINE='zip-only', BUILDER_REVISION='v1.2', GITHUB_RUN_ID='313',
                        GITHUB_RUN_ATTEMPT='2', APP_ID='RavenPortable', APP_VERSION='1.1.1.0',
                        RUNNER_TEMP=str(self.root / 'temp'))

    def test_clean_stage_and_correct_version(self):
        self.assertFalse((self.stage / 'Data').exists())
        self.assertIn('RavenPortable.exe', (self.stage / 'help.html').read_text(encoding='utf-8'))
        ini = (self.stage / 'App/AppInfo/appinfo.ini').read_text()
        self.assertIn('PackageVersion=1.1.1.0', ini)
        self.assertIn('DisplayVersion=1.1.1.0', ini)
        self.assertIn('AppID=RavenPortable\n', ini)
        self.assertIn('CloseEXE=Raven.exe', (self.stage / 'Other/Source/installer.ini').read_text())
        with self.assertRaises(FileExistsError):
            package.build(self.root)

    def test_new_profile_file_is_rejected(self):
        with zipfile.ZipFile(self.output, 'a') as z:
            z.writestr('RavenPortable/Data/LocalAppData/Raven/settings.json', '{}')
        with self.assertRaisesRegex(ValueError, 'user data'):
            verify.verify(self.output)

    def test_zip_only_manifest(self):
        result, sums = release.prepare(self.root, self.env)
        self.assertEqual(result['files'], 'dist/' + self.output.name)
        self.assertEqual(result['tag'], 'portable-raven-v1.1.1.0-builder-v1.2-313-2')
        self.assertEqual(sums, f'{release.sha256(self.output)}  {self.output.name}\n')
        self.assertEqual((self.root / 'dist/SHA256SUMS.txt').read_bytes(), sums.encode())

    def add_installer(self, engine):
        prefix = 'OFFICIAL' if engine == 'official' else 'CUSTOM'
        path = self.root / 'temp/raven-upb' / f'RavenPortable_1.1.1.0_{engine}-v1.2.paf.exe'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'MZ-test-' + engine.encode())
        self.env[prefix + '_FILE'] = str(path)
        self.env[prefix + '_SHA'] = release.sha256(path)
        return path

    def test_both_engines_and_exact_manifest(self):
        self.env['ENGINE'] = 'both'
        files = [self.add_installer(k) for k in ('custom-nsis', 'official')]
        (files[0].parent / 'unexpected.zip').write_bytes(b'unrelated')
        with mock.patch.object(release, 'inspect_installer') as check:
            result, sums = release.prepare(self.root, self.env)
            self.assertEqual(check.call_count, 2)
        names = {p.name for p in files + [self.output]}
        self.assertEqual(set(result['files'].split(';')), {'dist/' + name for name in names})
        self.assertEqual({p.name for p in (self.root/'dist').iterdir()}, names | {'SHA256SUMS.txt'})
        self.assertEqual(len(sums.splitlines()), 3)

    def test_reject_corrupt_installer(self):
        self.env['ENGINE'] = 'official'
        self.add_installer('official').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            release.prepare(self.root, self.env)

    def test_reject_wrong_version_or_stale_file(self):
        self.env.update(ENGINE='custom-nsis', APP_VERSION='1.0.0.0')
        with self.assertRaisesRegex(ValueError, 'identity or version'):
            release.prepare(self.root, self.env)
        self.env['ENGINE'] = 'zip-only'
        (self.root/'dist/stale.paf.exe').write_bytes(b'old')
        with self.assertRaisesRegex(ValueError, 'only the current'):
            release.prepare(self.root, self.env)

    def test_extract_layouts_and_helper_integrity(self):
        for engine in ('official', 'custom-nsis'):
            testdir = self.root / engine
            payload = testdir if engine == 'official' else testdir / '.__UPB_Stage'
            shutil.copytree(self.stage, payload)
            if engine == 'custom-nsis':
                (payload / 'help.html').unlink()
            release.check_payload(self.stage, testdir, engine)
            data = payload / 'Data'
            data.mkdir()
            (data / 'profile.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'unexpected user Data'):
                release.check_payload(self.stage, testdir, engine)
            (data / 'profile.json').unlink()
            (payload / 'Other/Manage-RavenJunction.ps1').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'changed installer content'):
                release.check_payload(self.stage, testdir, engine)


if __name__ == '__main__':
    unittest.main()

# Raven Portable Builder v1.2

Build a Windows x64 portable copy of [Raven by mjishnu](https://github.com/mjishnu/Raven) from a published, stable, self-contained release. The workflow keeps the Raven v1.1 builder's C# launcher, original icon, junction helper, TraceGuard checks and `RavenPortable` AppID. It also produces offline installers through the shared package builder. This is an independent project.

## Update an existing repository

1. In GitHub Desktop, select **Raven-Portable-Builder**. Fetch and pull the current branch. Save any local edits first.
2. Extract the builder ZIP into the repository root and merge the folders. Replace matching files. Keep the existing `.git` directory.
3. Make sure `.github/workflows/build-portable.yml`, `help.html`, `Other/Source/installer.ini` and `scripts/prepare_release.py` appear in the working tree. Copying the workflow alone will fail.
4. Review the changes, commit and push to the default branch. Start a **new** run from **Actions → Build Raven Portable (Manual) → Run workflow**. Rerunning an old job uses its old commit.

## Choose the output

For the first run, leave **upstream_tag** at `latest`, **engine** at `official`, and **publish** unchecked. To reproduce a specific stable version, enter a full tag such as `v1.2.0.0`. Every choice includes a standalone ZIP and `SHA256SUMS.txt`.

| Engine | Additional output |
| --- | --- |
| `official` (default) | One offline .paf.exe compiled from the PortableApps.com Installer 3.9.26 source template |
| `custom-nsis` | One independent NSIS .paf.exe with its own upgrade and rollback logic |
| `both` | Two separate .paf.exe files for comparison |
| `zip-only` | No installer. Uses the original standalone ZIP layout |

The engine names describe the installer technology. Raven Portable remains an unofficial package. Use **one** package per installation. Both installers contain the same Raven program, launcher and profile helper. The custom NSIS engine installs only the launcher, App and Other. The official engine and ZIP include a root help page.

| Publish | Delivery |
| --- | --- |
| Unchecked (default) | Read-only job. Download **Raven-Portable-Windows-x64** under the run's **Artifacts** within one day. Extract this outer archive to reach the packages. |
| Checked | One job builds, verifies, previews and publishes directly to [GitHub Releases](https://github.com/vhick/Raven-Portable-Builder/releases). There is no intermediate Actions artifact. Only this job requests `contents: write`. |

Publishing requires a repository that allows the workflow token to write releases and create tags. No personal token is configured. Every release tag includes the upstream version, builder revision, workflow run ID and attempt. A fresh run creates a separate release even for the same Raven version. Automatic deletion of older releases is disabled.

Use the run summary for hashes. From PowerShell in the download directory, run `Get-FileHash -Algorithm SHA256 -Path *.zip,*.paf.exe` and compare the downloaded package with its line in `SHA256SUMS.txt`.

## Install or upgrade

- For a new copy, extract the whole application ZIP to a writable drive or run one .paf.exe installer. Open **RavenPortable.exe** in the resulting folder. Starting `App\Raven\Raven.exe` directly skips the portable launcher.
- For an existing v1.1 profile, close Raven, its updater and the portable launcher, then **back up Data**. Choose the existing `RavenPortable` directory in the installer. For a manual ZIP upgrade, unpack separately, replace `App`, `Other`, `RavenPortable.exe` and `help.html`, and leave your existing `Data` directory in place.
- The standalone ZIP contains only empty placeholders under Data. The installer source excludes Data entirely. The launcher creates any missing profile directories on first use. Avoid Raven's client self-update. Build a new portable package instead.
- Let downloads and installations finish before unplugging or moving the drive. If Raven remembers an old absolute download location, select the new location after moving.

## How profile protection works

The launcher temporarily links `%LOCALAPPDATA%\Raven` to `Data\LocalAppData\Raven` using a Windows directory junction. Windows PowerShell and a writable local profile are required. It refuses to replace an existing local Raven directory or an unrecognised link. If it stops, leave that folder intact, close all copies of Raven and review the logs under `Data\TraceGuard`.

After Raven exits, the launcher checks for other Raven processes and verifies ownership before removing its temporary link. An interrupted session may leave a junction. The next launch can recover it when ownership is established. The launcher also keeps temporary files under `Data\Temp` and checks Raven-specific files and registry entries for changes.

**Apps installed or updated through Raven change Windows.** Removing the portable client leaves those apps, dependencies and Windows records in place.

## Shared components and checks

| Component | Tag | Expected commit |
| --- | --- | --- |
| [Portable Package Builder](https://github.com/vhick/Portable-Package-Builder/tree/v1.1.1) | v1.1.1 | `8bb85bdd4c9f6a75920d626b99a67d77539b509a` |
| [Portable Release Publisher](https://github.com/vhick/portable-release-publisher/tree/v1.1.1) | v1.1.1 | `cb64f86ac2d8c67506db5832de07f9ff58cbeaeb` |

The workflow checks out the exact tags and verifies their commits before running shared code. The ZIP-only path skips the packager. A mismatched tag stops the build. Review the tag history before changing any pin.

The builder checks the release URL, size and GitHub SHA-256 digest when available, then extracts the Raven icon. Both PortableApps version fields come from the resolved Raven tag. Four Windows launcher self-tests cover paths, filesystem cleanup, registry handling and temporary junction ownership. The real helper is copied beside the test launcher before the junction test.

The installer output directory is separate from `dist`. The workflow checks installer hashes, extracts packages with 7-Zip without launching them, and compares the Raven files with the staged originals. The publisher receives exact package paths. The shared publisher creates its own consolidated checksum file for releases. Logs, intermediate files and sidecar JSON stay out of releases.

Run the local tests from the repository root with `python -m unittest discover -s tests -v` using Python 3.12. A Windows run is needed for the launcher self-tests. See [VALIDATION.md](VALIDATION.md) for the scope of local testing and a quick upgrade check.

## Credits

Raven and its icon belong to the upstream project. The workflow includes the upstream Apache 2.0 licence and the [MIT builder licence](LICENSE-BUILDER.txt) in each package. Use Raven only for software you are entitled to install.

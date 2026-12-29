# Raven Portable Builder v1.2 verification

## Baseline

The starting files matched the 15 files in the attached v1.1 source ZIP. The live repository at `c995fb4c6081e9419993b91d09d362032249e591` also contained `.gitattributes`, which is preserved here. The package builder and publisher commit IDs in the workflow were checked against both GitHub v1.1.1 tag archives.

## Local checks

- The manual workflow passed actionlint 1.7.12. The expanded YAML for the two jobs uses identical preparation, build and preview steps. Only the publish job requests write access. It contains no Actions artifact step.
- All 27 Raven Python tests and all 30 tagged publisher tests passed. The tagged package builder's configuration, static checks and integrity check of 847 bundled files passed.
- The official [Raven v1.2.0.0](https://github.com/mjishnu/Raven/releases/tag/v1.2.0.0) Windows x64 self-contained ZIP matched the release digest `64eb233fd48b4f2be69e46539c5a83c4ed43f9deaff22cd2ceb48ebf28782abc`. Download validation used the actual archive with simulated HTTP responses. All 239 upstream files matched the staged program byte for byte.
- Mono 6.12 compiled the x64 launcher from this source. Its embedded icon matched Raven's extracted icon. The portable path, filesystem and registry self-tests passed under Mono. The registry test originally used a fixed Windows path that Mono interpreted as relative. Only that test fixture now uses an absolute temporary path on the host. Runtime registry handling is unchanged.
- Linux NSIS 3.11 cross-compiled both tagged installer templates with the compiled launcher and Raven payload. The independent NSIS template reported an unused FileHandle variable. The compiled installer passed archive checks.
- 7-Zip extracted both installers. Checks compared packaged files with their staged sources. The ZIP and each installer selection passed the tagged publisher's dry run. Mocked release calls checked the exact package list and a single SHA256SUMS.txt. No GitHub release was created.

## Windows acceptance check

The Linux tests cannot validate Windows junctions, the native registry, the hosted Windows toolchain or an interactive upgrade. The workflow runs all four launcher self-tests on Windows and stops on failure. For an end-to-end check before publishing, use a disposable Windows profile without an existing local Raven profile.

1. Run a fresh manual build with **engine** set to **both** and **publish** off. Confirm both installer checksums and the ZIP checksum match the run summary.
2. Use a separate empty folder for each format. Start RavenPortable.exe, change a preference, close Raven, and confirm the preference survives a restart. Confirm the temporary link is gone after the client and updater exit.
3. Close Raven. Create a small marker file inside each test copy's Data directory. Install the same installer again over its own test folder. For the ZIP, replace only the managed files described in the README. Verify the marker and preference remain.
4. When ready for a public release, start a new run with the desired engine and **publish** on. Check the release link in the run summary. This rebuilds the selected version. Use the exact tested upstream tag if you want to avoid a change in latest.

# Build every installer with GitHub Actions

The **Release installers** workflow (`.github/workflows/release.yml`) builds all ten installers of a release on GitHub's own machines and puts them in a **draft** release. Nobody sees a draft until you publish it, so you can check everything first.

| Platform | Full application | Lite |
|---|---|---|
| Windows x64 | `e-CALLISTO_FITS_Analyzer_v<version>_Setup.exe` | `e-CALLISTO_FITS_Analyzer_v<version>_Setup_lite.exe` |
| Windows ARM64 | `e-CALLISTO_FITS_Analyzer_v<version>_Setup_arm64.exe` | `e-CALLISTO_FITS_Analyzer_v<version>_Setup_lite_arm64.exe` |
| macOS (Apple silicon, macOS 13+) | `e-callisto-fits-analyzer_<version>_macOS_arm64.dmg` | `e-callisto-fits-analyzer_<version>_macOS_lite_arm64.dmg` |
| Linux x64 | `e-callisto-fits-analyzer_<version>_amd64.deb` | `e-callisto-fits-analyzer_<version>_lite_amd64.deb` |
| Linux arm64 | `e-callisto-fits-analyzer_<version>_arm64.deb` | `e-callisto-fits-analyzer_<version>_lite_arm64.deb` |

The repository is public, so GitHub's runners, including the ARM64 ones, cost nothing. No secrets or settings are needed: the workflow uses the token GitHub gives every run.

## 1. Get the release ready

The workflow refuses to start building unless all of these hold:

- `APP_VERSION` in `src/version.py` is the new version, for example `3.3.1`.
- `version` in `lite/Cargo.toml` is the same with `-lite`, for example `3.3.1-lite` (and `lite/Cargo.lock` matches, which `cargo build` does for you).
- The release notes are in `docs/release_notes/RELEASE_NOTES_v3.3.1.md`. They become the release's description.
- No release called `v3.3.1` has been **published** yet. An earlier draft is fine: its installers are replaced.
- If a tag `v3.3.1` already exists, it is on the commit you build.

Commit all of it and push it to GitHub:

```bash
git push origin master
```

## 2. Start the build

On GitHub: **Actions** → **Release installers** (left-hand list) → **Run workflow**. Leave the branch on `master`, keep **Upload the installers to a draft GitHub release** ticked, and press the green **Run workflow** button.

Or, from a terminal with the GitHub CLI:

```bash
gh workflow run release.yml --ref master
```

To build the installers without touching any release (to test a change, say), untick the box, or run:

```bash
gh workflow run release.yml --ref master -f draft_release=false
```

## 3. Wait

Follow it on the Actions page, or in a terminal:

```bash
gh run watch
```

The jobs run side by side. Expect:

- **Versions and names**: a minute. It stops everything early if a version or name is wrong.
- **Lite** (five jobs): 10 to 20 minutes each.
- **Full app, Windows x64** and **Linux x64**: 15 to 30 minutes.
- **Full app, Windows ARM64**: about 20 minutes. The first run compiles several Python packages that have no ARM64 builds on PyPI; later runs reuse them from the cache.
- **Full app, Linux arm64**: 20 to 40 minutes, ending with a check that the packaged app starts.
- **Full app, macOS**: 40 to 60 minutes the first time, because it builds OpenSSL, liblzma, SQLite, HDF5 and netCDF-C for macOS 13 (see [the macOS release build](macos.md)). Those are cached, so later runs take about 30 minutes.

The last job, **Check names and upload to a draft release**, runs only when all ten have built. It checks that there are exactly the ten planned installers, and that every update check, in old and new copies of both apps, would download the right one. Then it uploads them and prints the draft's address in the run summary.

## 4. Check and publish

Open **Releases** on GitHub. The draft **e-CALLISTO FITS Analyzer v3.3.1** is at the top, marked *Draft*.

1. Check that all ten files are there. The run also keeps a `SHA256SUMS` list of their checksums.
2. Download and try the installers you can (a Mac and a Windows PC at least).
3. Press **Edit** (the pencil), read the notes, and press **Publish release**. Publishing creates the tag `v3.3.1` on the commit that was built.

Then check the live release, which is what installed copies see:

```bash
python packaging/check_release_assets.py v3.3.1
```

## If a job fails

Open the failed job and read the last red lines. Fix the cause, push, and run the workflow again: it replaces the draft's installers. If the failure looks temporary (a download timed out, say), **Re-run failed jobs** on the run page is enough.

Known limits:

- The Windows installers are not code-signed, so SmartScreen warns on first launch. The macOS apps are signed ad hoc and not notarised, so the first launch needs right-click → **Open**. This is the same as installers built by hand.
- Linux x64 packages are built on Ubuntu 22.04, so they install on Ubuntu 22.04, Debian 12 and newer. The full app's arm64 package needs Ubuntu 24.04 or newer (PySide6's ARM64 builds need glibc 2.39).
- The macOS job installs python.org Python 3.13.17 and checks its SHA-256. To move to a newer 3.13 release, change `PYTHON_ORG_VERSION` and `PYTHON_ORG_SHA256` at the top of the job. Get the checksum by downloading the macOS installer from python.org and running `shasum -a 256` on it.
- Everything a job builds is also attached to its run for 30 days, under **Artifacts**, even when no draft release is made.

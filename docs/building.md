# Building the app

The desktop app is a PyInstaller bundle named `cv-flow`: one folder with the app, its
pages and a pinned Tectonic (`bin/`), so the first start downloads nothing.
Windows (x64) and Linux (x86_64) are built; a bundle only runs on the system it was built on.

The pages are written in TypeScript in `web/` and built into `src/cvflow/ui/static/`. The built
files are committed, so nobody needs Node to install or package cv-flow. After a change in `web/`:

```bash
cd web && npm ci && npm test && npm run build       # then commit src/cvflow/ui/static too
```

CI builds them again and fails when the committed files are out of date. To work on the pages, run
the demo app (`PYTHONPATH=src:. python -m tests.ui.demo --ready`, password `demo-password`) and
`npm run dev` next to it.

On Windows the app opens its own window with WebView2, which is part of Windows 10 and 11. On Linux
it opens an app window of Chrome, Chromium, Edge or Brave, or a tab of the default browser.

## Build locally

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install ".[app]" -r packaging/requirements-build.txt -c constraints.txt
python packaging/build.py                           # -> dist/cv-flow/
dist/cv-flow/cv-flow --smoke-test                   # prints OK
```

`--smoke-test` makes a temporary data folder, imports every module, starts the local
server, compiles a one-line document with the bundled Tectonic and checks licence signatures. On Windows the app has no console, so
pass a file: `cv-flow.exe --smoke-test result.txt`, then read it.

The build needs network for Tectonic (checked against a sha256 in `packaging/build.py`). The version comes from `pyproject.toml`.

## Installers

- Windows: install [Inno Setup 6](https://jrsoftware.org/isinfo.php), then
  `iscc /DAppVersion=<version> packaging\windows\cv-flow.iss` -> `dist\cv-flow-Setup-<version>-x64.exe`.
  It installs per user, needs no administrator rights, and asks on uninstall whether to delete
  `%LOCALAPPDATA%\cv-flow` (your data; the default is to keep it).
- Linux: `sh packaging/linux/build_appimage.sh` -> `dist/cv-flow-<version>-x86_64.AppImage`.
  It downloads `appimagetool` and the runtime, pinned and checked. Run it with
  `APPIMAGE_EXTRACT_AND_RUN=1` when FUSE is missing.

## Releasing

1. Set `version` in `pyproject.toml` and add a `## [x.y.z]` section to `CHANGELOG.md`.
2. Tag and push: `git tag vx.y.z && git push origin vx.y.z`.

The `Release` workflow checks the tag against the version and the changelog, builds both systems
(`Package` workflow, also run by hand and on pushes to `dev`), smoke-tests the bundles and the
installed Windows app, then publishes the files with `SHA256SUMS` and unversioned copies
(`cv-flow-Setup-x64.exe`, `cv-flow-x86_64.AppImage`) for stable download links.

## Bumping a pinned tool

Tectonic: change `TECTONIC_VERSION` and the checksums in `packaging/build.py`, the Linux ones in
`scripts/install.sh` and `.github/workflows/ci.yml`, and the Windows one in `ci.yml`.

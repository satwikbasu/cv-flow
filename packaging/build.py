"""Build the cv-flow desktop bundle (PyInstaller onedir) for the current system.

    python packaging/build.py                 # -> dist/cv-flow/
    python packaging/build.py --print-version

Run it in a venv that has ``pip install ".[app]" -r packaging/requirements-build.txt``.
Flet's own PyInstaller hook (flet_cli.__pyinstaller) adds the window client to the
bundle, so the first start needs no download. This script adds what Flet does not:
the icon, version info, the data files and a pinned Tectonic under ``bin/``.
"""

import argparse
import hashlib
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"

PRODUCT_NAME = "cv-flow"
EXE_NAME = "cv-flow"
COMPANY = "Satwik Basu"
COPYRIGHT = "Copyright (c) 2026 Satwik Basu. AGPL-3.0-or-later."
CONTENTS_DIR = "_internal"  # PyInstaller 6 keeps everything but the exe in here

# Pinned Tectonic (the same release scripts/install.sh uses). Bump version and
# checksums together. The Windows msvc build links only system DLLs.
TECTONIC_VERSION = "0.17.0"
TECTONIC_BASE = (
    f"https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40{TECTONIC_VERSION}"
)
TECTONIC = {
    "win32": (
        f"tectonic-{TECTONIC_VERSION}-x86_64-pc-windows-msvc.zip",
        "f61ce51f0b0ade1015b7de7ef368541c5424e9756ecbd0d7af97d6d48030845f",
        "tectonic.exe",
    ),
    "linux": (
        f"tectonic-{TECTONIC_VERSION}-x86_64-unknown-linux-musl.tar.gz",
        "8533d07f9ccbd7a65824b9e0459041bca34af1eb33daba48f59215593753a3b7",
        "tectonic",
    ),
}

EXCLUDES = [
    "pytest", "_pytest", "pytest_asyncio", "coverage", "tkinter", "matplotlib", "IPython",
    "scipy", "PIL.ImageTk", "flet_web", "setuptools", "pip", "wheel", "ruff", "mypy",
]


def read_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def os_key() -> str:
    return "win32" if sys.platform == "win32" else "linux"


def numeric_version(version: str) -> tuple[int, int, int, int]:
    nums = [int(p) for p in version.split("-")[0].split(".")[:3]]
    return (*nums, *([0] * (4 - len(nums))))  # type: ignore[return-value]


def windows_version_file(version: str, out: Path) -> Path:
    v = numeric_version(version)
    out.write_text(
        f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', {COMPANY!r}),
      StringStruct('FileDescription', {PRODUCT_NAME!r}),
      StringStruct('FileVersion', {version!r}),
      StringStruct('InternalName', {EXE_NAME!r}),
      StringStruct('LegalCopyright', {COPYRIGHT!r}),
      StringStruct('OriginalFilename', {EXE_NAME + '.exe'!r}),
      StringStruct('ProductName', {PRODUCT_NAME!r}),
      StringStruct('ProductVersion', {version!r})])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""",
        encoding="utf-8",
    )
    return out


def fetch_tectonic(work: Path) -> Path:
    """Download the pinned Tectonic, check its sha256 and return the unpacked executable."""
    name, sha, member = TECTONIC[os_key()]
    archive = work / name
    with urllib.request.urlopen(f"{TECTONIC_BASE}/{name}", timeout=120) as resp:  # noqa: S310
        archive.write_bytes(resp.read())
    got = hashlib.sha256(archive.read_bytes()).hexdigest()
    if got != sha:
        raise SystemExit(f"Tectonic checksum mismatch for {name}: {got}")
    if name.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            zf.extract(member, work)
    else:
        with tarfile.open(archive, "r:gz") as tf:
            tf.extract(member, work, filter="data")
    exe = work / member
    exe.chmod(0o755)
    return exe


def pyinstaller_args(version: str, work: Path, dist: Path) -> list[str]:
    sep = os.pathsep
    icon = ROOT / "assets" / "brand" / "cv-flow.ico"
    args = [
        str(PACKAGING / "launcher.py"),
        "--noconfirm", "--clean", "--onedir", "--windowed",
        "--contents-directory", CONTENTS_DIR,
        "--name", EXE_NAME,
        "--icon", str(icon),
        "--distpath", str(dist),
        "--workpath", str(work / "pyi-build"),
        "--specpath", str(work),
        "--paths", str(ROOT / "src"),
        # The app loads its Pro add-on from a folder, so keep whole packages.
        "--collect-submodules", "cvflow", "--collect-data", "cvflow",
        "--collect-submodules", "flet", "--collect-data", "flet",
        "--collect-all", "jobspy",
        "--collect-data", "certifi", "--collect-data", "docx",
        "--add-data", f"{icon}{sep}assets/brand",
    ]
    for mod in ("docx", "sqlite3", "csv", "statistics", "zipfile", "Crypto.Signature.eddsa"):
        args += ["--hidden-import", mod]
    for mod in EXCLUDES:
        args += ["--exclude-module", mod]
    if os_key() == "win32":
        args += ["--version-file", str(windows_version_file(version, work / "version_info.txt"))]
    return args


def size_mb(path: Path) -> float:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e6


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dist", default=str(ROOT / "dist"), help="output folder (default: dist)")
    ap.add_argument("--print-version", action="store_true", help="print the version and exit")
    opts = ap.parse_args()

    version = read_version()
    if opts.print_version:
        print(version)
        return 0
    x64 = platform.machine().lower() in ("amd64", "x86_64")
    if sys.platform not in ("win32", "linux") or not x64:
        raise SystemExit("Only Windows x64 and Linux x86_64 are built.")

    # Build the source tree, whatever else is installed; PyInstaller's collect
    # options and its helper processes find cvflow through this path.
    src = str(ROOT / "src")
    sys.path.insert(0, src)
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [src, os.environ.get("PYTHONPATH")]))

    import PyInstaller.__main__

    dist = Path(opts.dist).resolve()
    work = Path(tempfile.mkdtemp(prefix="cvflow-build-"))
    try:
        tectonic = fetch_tectonic(work)
        print(f"Building {PRODUCT_NAME} {version} for {sys.platform}")
        PyInstaller.__main__.run(pyinstaller_args(version, work, dist))
        app = dist / EXE_NAME
        (app / CONTENTS_DIR / "bin").mkdir()
        shutil.copy2(tectonic, app / CONTENTS_DIR / "bin" / tectonic.name)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    shutil.copy2(ROOT / "LICENSE", app / "LICENSE.txt")
    (app / "VERSION").write_text(version + "\n", encoding="utf-8")
    print(f"Bundle ready: {app} ({size_mb(app):.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

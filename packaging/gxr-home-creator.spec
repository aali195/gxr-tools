# PyInstaller spec for gxr-home-creator.
#   pyinstaller packaging/gxr-home-creator.spec
#
# Two one-file executables share one analysis:
#   gxr-home-creator      windowed, opens the creator UI on launch
#   gxr-home-creator-cli  console, preserves the full CLI

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821

datas = [
    (str(ROOT / "gxr_tools" / "home_creator" / "server" / "web"), "gxr_tools/home_creator/server/web"),
    (str(ROOT / "gxr_tools" / "core" / "web_common"), "gxr_tools/core/web_common"),
    (str(ROOT / "gxr_tools" / "home_creator" / "vendor" / "sign_apk" / "LICENSE"), "gxr_tools/home_creator/vendor/sign_apk"),
    (str(ROOT / "gxr_tools" / "home_creator" / "vendor" / "sign_apk" / "README.md"), "gxr_tools/home_creator/vendor/sign_apk"),
]

hiddenimports = [
    "typer",
    "rich",
    "PIL",
    "numpy",
    "soundfile",
    "_soundfile_data",
    "cryptography",
    "fastapi",
    "webview",
    "webview.platforms.winforms",
    "webview.platforms.edgechromium",
    "gxr_tools.core.paths",
    *collect_submodules("uvicorn"),
    *collect_submodules("gxr_tools.home_creator"),
]

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry_home_creator.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["pandas", "plotly", "matplotlib", "scipy", "pytest", "coverage"],
    noarchive=False,
)

pyz = PYZ(a.pure)  # noqa: F821


def make_exe(name, console):  # noqa: F821
    return EXE(  # noqa: F821
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=name,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=console,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )


exe = make_exe("gxr-home-creator", False)
cli = make_exe("gxr-home-creator-cli", True)

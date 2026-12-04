# PyInstaller build: python -m PyInstaller spacemanbot.spec --noconfirm   ->  dist\SpaceManBot\
# Never add license\ (the private signing key) here.
from importlib.metadata import distributions
from PyInstaller.utils.hooks import collect_all, copy_metadata

datas, binaries, hidden = [], [], []
for pkg in ("pymobiledevice3", "customtkinter", "pytun_pmd3", "developer_disk_image", "ipsw_parser", "pyimg4"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass
# packages read their own version at import time: ship every package's metadata
for dist in {d.metadata["Name"] for d in distributions()}:
    try:
        datas += copy_metadata(dist)
    except Exception:
        pass
excl = ["IPython", "jedi", "matplotlib", "tkinter.test", "license"]

a = Analysis(["loader.py"], pathex=["."], datas=datas, binaries=binaries,
             hiddenimports=hidden + ["app", "screen_server", "setup_pc", "version", "updater", "bot", "vision", "license_check"], excludes=excl)
h = Analysis(["helper.py"], pathex=["."], datas=[], binaries=[],
             hiddenimports=hidden + ["screen_server"], excludes=excl)
MERGE((a, "loader", "SpaceManBot"), (h, "helper", "SpaceManBotHelper"))

pa = PYZ(a.pure)
ph = PYZ(h.pure)
ea = EXE(pa, a.scripts, [], exclude_binaries=True, name="SpaceManBot", console=False,
         icon=None, upx=False)
eh = EXE(ph, h.scripts, [], exclude_binaries=True, name="SpaceManBotHelper", console=True, upx=False)
COLLECT(ea, a.binaries, a.datas, eh, h.binaries, h.datas, name="SpaceManBot", upx=False)

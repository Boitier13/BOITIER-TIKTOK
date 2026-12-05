# Build with: python -m PyInstaller --noconfirm packaging/recorder.spec
# Aucune dépendance de panneau d'invités n'est embarquée : vidéo et audio seuls.
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, copy_metadata

root = Path(SPECPATH).parent
datas = collect_data_files("customtkinter")
for line in (root / "requirements-lock.txt").read_text().splitlines():
    if line and not line.startswith("#"):
        datas += copy_metadata(line.split("==")[0])

assets = root / "assets"
if (assets / "btl-icon.png").exists():
    datas.append((str(assets / "btl-icon.png"), "assets"))

a = Analysis([str(root / "src" / "app_entry.py")], pathex=[str(root / "src")],
    binaries=[], datas=datas, hiddenimports=[], hookspath=[],
    excludes=["pytest", "pip_audit", "piplicenses", "PIL", "TikTokLive",
              "tiktoklive", "betterproto2", "telethon"],
    noarchive=False)
pyz = PYZ(a.pure)
icon_path = root / "assets" / "btl-icon.ico"
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="BOITIER TIKTOK LIVE",
    debug=False, strip=False, upx=False, console=False,
    icon=str(icon_path) if icon_path.exists() else None)
worker = EXE(pyz, a.scripts, [], exclude_binaries=True, name="recorder-worker",
    debug=False, strip=False, upx=False, console=True)
app = COLLECT(gui, worker, a.binaries, a.datas, strip=False, upx=False,
    name="BOITIER-TIKTOK-LIVE")

# Build with: python -m PyInstaller --noconfirm packaging/update_helper.spec
#
# Exécutable unique (onefile) et volontairement séparé du reste : il est copié
# dans le dossier temporaire avant d'être lancé, puisqu'il remplace le dossier
# qui contient l'application en cours d'exécution.
from pathlib import Path

root = Path(SPECPATH).parent

a = Analysis([str(root / "packaging" / "update_helper.py")],
    pathex=[], binaries=[], datas=[], hiddenimports=[], hookspath=[],
    excludes=["tkinter", "customtkinter", "PIL", "pytest", "requests",
              "curl_cffi", "certifi", "urllib3"],
    noarchive=False)
pyz = PYZ(a.pure)
icon_path = root / "assets" / "btl-icon.ico"
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
    name="update-helper",
    debug=False, strip=False, upx=False, console=False,
    icon=str(icon_path) if icon_path.exists() else None)

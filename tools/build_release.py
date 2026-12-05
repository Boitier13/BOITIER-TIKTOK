"""Package only explicit, reviewed files. Never copy developer user data."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.4.3"
SOURCE_FOLDERS = ("src", "tests", "tools", "packaging", "assets", "browser-extension", "docs", "THIRD-PARTY-LICENSES", ".github")
# Fichiers de développement : présents dans le dépôt, hors archives livrées.
SOURCE_EXCLUDED = ("apercu-interface.html",)
ROOT_FILES = ("README.md", "LICENSE", "SECURITY.md", "PRIVACY.md", "CONTRIBUTING.md", "CHANGELOG.md",
              "THIRD-PARTY-NOTICES.md", "DEPENDENCIES.json", "pyproject.toml", "requirements-lock.txt",
              "requirements-build.txt", ".gitignore", "Start.pyw", "Run from source.cmd")


def source_files():
    for name in ROOT_FILES:
        path = ROOT / name
        if path.is_file():
            yield path
    for name in SOURCE_FOLDERS:
        folder = ROOT / name
        if not folder.exists():
            continue
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.suffix in (".pyc", ".log") or path.name in SOURCE_EXCLUDED:
                continue
            yield path


def main():
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", str(ROOT / "packaging" / "recorder.spec")], cwd=ROOT, check=True)
    app = ROOT / "dist" / "BOITIER-TIKTOK-LIVE"
    for folder in ("browser-extension", "THIRD-PARTY-LICENSES"):
        shutil.copytree(ROOT / folder, app / folder, dirs_exist_ok=True)
    for name in ("README.md", "LICENSE", "PRIVACY.md", "SECURITY.md", "THIRD-PARTY-NOTICES.md", "DEPENDENCIES.json", "requirements-lock.txt"):
        shutil.copyfile(ROOT / name, app / name)
    (app / "COMMENCEZ ICI.txt").write_text(
        "BOITIER TIKTOK LIVE\n\nOuvrez « BOITIER TIKTOK LIVE.exe ». Aucune installation de Python n'est nécessaire.\n"
        "Saisissez un pseudo de créateur, puis cliquez sur Démarrer l'enregistrement.\n"
        "Au premier usage, l'application télécharge et vérifie FFmpeg (environ 110 Mo).\n"
        "Attendez la fin de la Sauvegarde avant de fermer. Les vidéos sont dans\n"
        "data/recordings, sauf si vous choisissez un autre dossier.\n\n"
        "Si TikTok demande une connexion, utilisez le bouton Connexion TikTok et\n"
        "l'exportateur Chrome fourni. Gardez les cookies exportés privés. Voir README.md.\n\n"
        "Source : https://github.com/Boitier13/BOITIER-TIKTOK\n", encoding="utf-8")
    # Include the exact human-readable application source alongside the binary.
    for path in source_files():
        target = app / "source" / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    output = ROOT / "release-artifacts"
    output.mkdir(exist_ok=True)
    filename = f"BOITIER-TIKTOK-LIVE-{VERSION}-Windows-x64"
    archive = Path(shutil.make_archive(str(output / filename), "zip", app.parent, app.name))
    source_zip = output / f"BOITIER-TIKTOK-LIVE-{VERSION}-Source.zip"
    with zipfile.ZipFile(source_zip, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in source_files():
            bundle.write(path, str(Path("BOITIER-TIKTOK-LIVE") / path.relative_to(ROOT)))
    hashes = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in (archive, source_zip)]
    (output / "SHA256SUMS.txt").write_text("\n".join(hashes) + "\n", encoding="utf-8")
    print(json.dumps({"portable_zip": str(archive), "source_zip": str(source_zip), "sha256": hashes}, indent=2))


if __name__ == "__main__":
    main()

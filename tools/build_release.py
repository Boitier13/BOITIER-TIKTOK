"""Package only explicit, reviewed files. Never copy developer user data."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from version import __version__ as VERSION  # noqa: E402 - version unique du produit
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


def release_notes():
    """Résumé court affiché par l'application quand une mise à jour est proposée."""
    path = ROOT / "docs" / f"release-{VERSION}.md"
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8")
    paragraphs = [line.strip() for line in text.splitlines()
                  if line.strip() and not line.startswith("#")]
    return " ".join(paragraphs)[:400]


def main():
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", str(ROOT / "packaging" / "recorder.spec")], cwd=ROOT, check=True)
    # Le helper de mise à jour est un exécutable unique, compilé à part : il doit
    # pouvoir tourner depuis le dossier temporaire, hors du dossier remplacé.
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", str(ROOT / "packaging" / "update_helper.spec")], cwd=ROOT, check=True)
    app = ROOT / "dist" / "BOITIER-TIKTOK-LIVE"
    helper = ROOT / "dist" / "update-helper.exe"
    if not helper.is_file():
        raise SystemExit("update-helper.exe manquant : la mise à jour automatique serait inopérante.")
    shutil.copyfile(helper, app / "update-helper.exe")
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
    # Fichier lu par l'application pour comparer les versions. Sans lui, aucune
    # release ne peut déclencher de mise à jour : il est produit ici, jamais à la main.
    manifest = {
        "version": VERSION,
        "url": ("https://github.com/Boitier13/BOITIER-TIKTOK/releases/download/"
                f"v{VERSION}/{archive.name}"),
        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "notes": release_notes(),
    }
    manifest_path = output / "latest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    if not manifest_path.is_file() or not manifest_path.stat().st_size:
        raise SystemExit("latest.json manquant : la mise à jour automatique serait inopérante.")
    print(json.dumps({"portable_zip": str(archive), "source_zip": str(source_zip),
                      "manifest": str(manifest_path), "sha256": hashes}, indent=2))


if __name__ == "__main__":
    main()

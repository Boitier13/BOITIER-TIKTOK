"""Vérifie que latest.json décrit exactement l'archive livrée.

Le fichier manifeste est ce que l'application lit pour comparer les versions :
une release qui le contient faux ouvre soit une mise à jour impossible, soit un
téléchargement d'un fichier qui n'existe pas. Contrôle exécuté en intégration
continue, avant toute publication.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from version import __version__ as VERSION  # noqa: E402


def verify(manifest_path, archive_path):
    manifest_file, archive = Path(manifest_path), Path(archive_path)
    problems = []
    if not manifest_file.is_file():
        raise SystemExit(f"{manifest_file.name} absent : aucune mise à jour ne serait proposée.")
    try:
        data = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"{manifest_file.name} illisible : {exc}")
    if not isinstance(data, dict):
        raise SystemExit(f"{manifest_file.name} doit contenir un objet JSON.")

    version = data.get("version")
    if version != VERSION:
        problems.append(f"version {version!r} différente de la version du produit {VERSION!r}")
    if VERSION not in archive.name:
        problems.append(f"le nom de l'archive {archive.name} ne contient pas la version {VERSION}")
    url = str(data.get("url", ""))
    if not url.startswith("https://github.com/"):
        problems.append("l'adresse de l'archive ne pointe pas vers GitHub")
    if not url.endswith("/" + archive.name):
        problems.append("l'adresse ne correspond pas au nom de l'archive livrée")
    expected = str(data.get("sha256", "")).lower()
    actual = hashlib.sha256(archive.read_bytes()).hexdigest()
    if expected != actual:
        problems.append(f"empreinte différente : manifeste {expected[:12]}… archive {actual[:12]}…")
    if problems:
        raise SystemExit("manifeste de mise à jour invalide :\n- " + "\n- ".join(problems))
    return data


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage : verify_manifest.py latest.json archive.zip")
    result = verify(sys.argv[1], sys.argv[2])
    print(f"latest.json valide pour la version {result['version']} ({result['sha256'][:16]}…)")

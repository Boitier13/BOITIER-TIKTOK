"""La version ne doit exister qu'à un seul endroit cohérent.

Une version qui diverge entre le produit, l'archive et le manifeste de mise à
jour produit soit une mise à jour proposée en boucle, soit aucune mise à jour.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from version import __version__


def test_pyproject_version_matches_the_product_version():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(rf'^version = "{re.escape(__version__)}"$', text, re.M)


def test_build_script_reads_the_single_source_of_truth():
    text = (ROOT / "tools" / "build_release.py").read_text(encoding="utf-8")
    assert "from version import __version__" in text
    assert not re.search(r'^VERSION = "\d', text, re.M)


def test_interface_shows_the_product_version_dynamically():
    text = (ROOT / "src" / "glass_ui.py").read_text(encoding="utf-8")
    assert "app.version_text" in text
    # Une version écrite en dur dans l'interface oublierait une livraison.
    assert not re.search(r'label\(footer, "\d+\.\d+\.\d+"', text)


def test_release_notes_exist_for_the_current_version():
    assert (ROOT / "docs" / f"release-{__version__}.md").is_file()

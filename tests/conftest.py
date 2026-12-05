import pytest

try:  # Tk n'existe pas sur toutes les plateformes d'intégration continue.
    import tkinter as tk
except Exception:  # pragma: no cover - dépend de la plateforme
    tk = None


needs_gui = pytest.mark.skipif(tk is None, reason="Tkinter indisponible sur ce système")


@pytest.fixture(scope="session")
def gui_root():
    """Un seul interpréteur Tcl partagé par les tests d'interface et de données."""
    if tk is None:
        pytest.skip("Tkinter indisponible sur ce système")
    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()

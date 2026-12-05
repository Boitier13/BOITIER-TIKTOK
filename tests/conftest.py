"""Prérequis communs aux tests.

Les tests d'interface pilotent une vraie fenêtre Tk. Il ne suffit pas que
Tkinter soit importable : un serveur graphique doit exister. Le runner Linux
d'intégration continue fournit Tkinter mais aucune session X, d'où le contrôle
de DISPLAY. Sans interface, ces tests sont ignorés au lieu d'échouer.
"""
import os
import sys

import pytest

try:
    import tkinter as tk
except Exception:  # pragma: no cover - dépend de la plateforme
    tk = None


def _graphical_session():
    if tk is None:
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


GUI_REASON = "Interface graphique indisponible (ni Windows, ni affichage X)"


@pytest.fixture(scope="session")
def gui_root():
    """Un seul interpréteur Tcl partagé par les tests d'interface et de données."""
    if not _graphical_session():
        pytest.skip(GUI_REASON)
    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()

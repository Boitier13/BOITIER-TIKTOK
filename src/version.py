"""Version unique de l'application.

Un seul endroit à modifier à chaque livraison : l'interface (pied de page), le
service de mise à jour et la fabrication des archives lisent tous cette valeur.
`tests/test_version.py` vérifie qu'elle reste identique à `pyproject.toml`.
"""

__version__ = "1.4.6"

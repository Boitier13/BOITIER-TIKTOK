# Contribuer

Utilisez Python 3.11+ dans un environnement virtuel. La release est compilée et
testée sous Windows x64 avec Python 3.13. Installez `requirements-build.txt`
pour les versions exactes des outils de build, ou le projet avec son extra `dev`.

Lancez `python -m pytest -q` avant toute soumission. FFmpeg et ffprobe doivent
être dans le PATH pour les tests vidéo. Les tests Tk nécessitent un bureau Windows
disponible. Certains tests sont volontairement ignorés quand les prérequis
manquent : lisez le résumé et ne prétendez jamais que les tests ignorés sont passés.

Lancez `python tools/build_release.py` pour l'empaquetage portable. Dans un
environnement de build isolé, `tools/lock_dependencies.py` régénère les verrous de
dépendances et `tools/third_party.py` rafraîchit les notices. Relisez chaque
changement de dépendance et lancez
`python -m pip_audit -r requirements-lock.txt --no-deps --disable-pip`.

Testez l'application empaquetée depuis un dossier fraîchement extrait, sans Python
ni FFmpeg dans le PATH. Testez `recorder-worker.exe --self-test report.json` et une
vraie requête IPC. Ne placez jamais une connexion TikTok réelle ou un
enregistrement dans un test ou dans une release.

## Règles du fork BOITIER TIKTOK LIVE

- **Vidéo et audio obligatoires** : toute évolution doit conserver les deux pistes
  et le contrôle final de présence de l'audio.
- **Aucune limite logicielle de simultanéité** : un créateur = un processus
  indépendant. Ne réintroduisez pas de file d'attente plafonnée.
- **Pas de mode automatique ni de surveillance permanente** : le statut LIVE est
  vérifié à la demande ou à l'ajout d'un créateur.
- **Pas de panneaux, commentaires ou invités** : ces fonctions ont été retirées
  volontairement. Toute proposition de les réintroduire doit être discutée d'abord.
- **Français** : tous les textes visibles par l'utilisateur sont en français,
  y compris les messages d'erreur et les dialogues.
- **Licence** : MIT et obligations tierces conservées. Ne supprimez pas le
  copyright d'origine ni les notices de `THIRD-PARTY-LICENSES`.

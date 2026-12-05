# BOITIER TIKTOK LIVE 1.4.0

## Nouveau nom

Le logiciel s'appelle désormais **BOITIER TIKTOK LIVE (BTL)**. Fichiers et dossiers :

- `BOITIER TIKTOK LIVE.exe` — l'application
- `recorder-worker.exe` — le processus d'enregistrement isolé
- `BOITIER-TIKTOK-LIVE-1.4.0-Windows-x64.zip` — l'archive portable
- `COMMENCEZ ICI.txt` — le mode d'emploi court

## Installation

1. Téléchargez `BOITIER-TIKTOK-LIVE-1.4.0-Windows-x64.zip`.
2. Extrayez le dossier complet, gardez-le intact.
3. Ouvrez `BOITIER TIKTOK LIVE.exe`. Aucune installation de Python n'est nécessaire.

Au premier enregistrement, l'application télécharge et vérifie FFmpeg (environ
110 Mo). Attendez la fin de la **Sauvegarde** avant de fermer.

## Ce qui change par rapport à 1.3.0

- Interface entièrement en français, simplifiée.
- **Qualité 480p par défaut**, 360p pour économiser, Originale si nécessaire.
  La résolution réellement obtenue est affichée dans l'historique.
- Historique enrichi (pseudo, date, durée, taille, qualité, état) avec lecture,
  ouverture du dossier et suppression.
- Contrôle automatique de la présence de l'audio.
- Aucune limite logicielle de simultanéité ; arrêt individuel des enregistrements.
- Suppression du mode automatique, de la surveillance permanente, des
  commentaires, des invités, des intervenants et des clips séparés.
- Application plus légère : plus de `TikTokLive`, `TikTokLiveProto` ni `Pillow`.

## Reprise des données précédentes

Les vidéos déjà enregistrées restent lisibles dans l'historique. Copiez votre
ancien dossier `data` dans le nouveau dossier de l'application si vous le
souhaitez. Les anciens fichiers `TK_*.mp4` restent affichés, sans métadonnées
détaillées, et peuvent être lus, ouverts ou supprimés comme les nouveaux.
L'ancienne liste de créateurs est conservée.

Ne partagez jamais le dossier `data` ni les cookies exportés.

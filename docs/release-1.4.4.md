# BOITIER TIKTOK LIVE 1.4.4

## Une vraie jauge pendant le cadrage

Jusqu'ici, la barre de sauvegarde rebondissait de gauche à droite pendant le
recadrage. C'était honnête — elle signalait un travail en cours — mais elle ne
disait pas où en était le traitement.

Désormais, la barre se remplit au rythme réel : 12 %, 35 %, 68 %… jusqu'à la
fin. Un pourcentage s'affiche à côté du message.

## Comment c'est mesuré

FFmpeg rapporte l'instant qu'il vient de traiter, image par image. L'application
le compare à la durée totale de la vidéo pour en tirer un pourcentage. Ce n'est
pas une estimation : c'est la position exacte du travail en cours.

Deux précautions ont été prises :

- la jauge **ne recule jamais**, même si deux rapports arrivent dans le désordre ;
- elle **plafonne à 99 %** tant que le fichier n'est pas réellement écrit, pour
  ne pas afficher un succès qui n'a pas encore eu lieu.

## Ce qui ne change pas

- Sans bandes noires détectées, la vidéo est toujours publiée **sans réencodage**
  et aucune jauge n'apparaît : c'est instantané.
- Un échec de recadrage conserve toujours la vidéo d'origine.
- L'audio n'est jamais réencodé.

Le seul changement est le confort : vous voyez enfin le temps restant.

## Installation

1. Fermez l'application après la fin des sauvegardes.
2. Téléchargez `BOITIER-TIKTOK-LIVE-1.4.4-Windows-x64.zip` et extrayez-le dans
   un nouveau dossier.
3. Copiez votre dossier `data` de l'ancienne version pour garder la liste des
   créateurs, les cookies et les réglages.
4. Ouvrez `BOITIER TIKTOK LIVE.exe`.

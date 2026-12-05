# Notices tierces

L'enregistreur d'origine est Copyright (c) 2023 Michele, sous licence MIT ; la
notice complète est conservée dans `LICENSE`. Ce fork (BOITIER TIKTOK LIVE) est
distribué sous la même licence MIT, avec le copyright d'origine conservé.

`DEPENDENCIES.json` liste les versions exactes des dépendances d'exécution.
Les textes de licence de ces distributions installées figurent dans
`THIRD-PARTY-LICENSES` et dans le ZIP portable. Les notices de Python et de
Tcl/Tk y sont incluses aussi. Consultez chaque notice pour ses termes ; la licence
MIT de l'application ne remplace pas celles des composants.

Depuis la version 1.4.0, les panneaux d'invités, de commentaires et de mise en
page vidéo ont été retirés. Les dépendances qui ne servaient qu'à ces fonctions
(`TikTokLive`, `TikTokLiveProto`, `Pillow` et leurs dépendances) ne sont plus
embarquées et leurs notices ont été supprimées de `THIRD-PARTY-LICENSES`.

Le lanceur Windows est compilé avec PyInstaller, sous son exception GPL autorisant
la redistribution des applications générées. La spécification de compilation
désactive UPX. Voir https://pyinstaller.org/en/stable/license.html .

Les binaires FFmpeg ne sont **pas inclus dans le téléchargement de ce projet**.
Au premier usage, l'application télécharge sa propre copie de la version épinglée
de Gyan.dev (essentials build). Cette compilation séparément téléchargée est sous
GPLv3. La licence de l'archive est conservée dans le cache du moteur. Informations
de compilation, références des sources et détails de licence :

- https://www.gyan.dev/ffmpeg/builds/
- https://ffmpeg.org/legal.html
- https://github.com/FFmpeg/FFmpeg

L'application dialogue avec FFmpeg par sous-processus. Les utilisateurs avancés
peuvent fournir leur propre moteur compatible. Aucune bibliothèque FFmpeg n'est
liée dans l'exécutable de l'application.

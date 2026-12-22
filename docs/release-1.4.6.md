# BOITIER TIKTOK LIVE 1.4.6

## Les mises à jour arrivent toutes seules

Jusqu'ici, il fallait surveiller la page des releases, télécharger une archive,
l'extraire dans un nouveau dossier et y recopier ses données. C'est terminé.

L'application vérifie désormais elle-même, douze secondes après son démarrage
puis toutes les quatre heures, si une version plus récente existe.

## Comment cela se passe

1. Une nouvelle version est détectée : son archive se télécharge **en
   arrière-plan**, pendant que vous continuez à travailler.
2. Quand elle est prête, un bouton apparaît en bas de la fenêtre :
   **« Installer la mise à jour 1.4.7 »**.
3. Vous cliquez, une confirmation vous est demandée, puis l'application se
   ferme, s'installe et redémarre sur la nouvelle version.

**Rien ne s'installe sans votre accord**, et jamais pendant un enregistrement :
si une capture est en cours, l'application vous demande de la terminer d'abord.

## Vos données ne bougent pas

Le dossier `data` — liste des créateurs, réglages, connexion TikTok — est
**déplacé intact** vers la nouvelle version. Il n'est jamais réécrit. Vos vidéos
restent dans `Vidéos\BOITIER TIKTOK LIVE`.

## Retour arrière automatique

L'ancienne version est conservée jusqu'au premier démarrage réussi de la
nouvelle. Si la nouvelle refuse de démarrer, l'application revient d'elle-même à
l'ancienne et la relance. Vous ne vous retrouvez jamais avec une installation
inutilisable.

## Sécurité

Le fichier `latest.json` publié avec chaque release indique la version,
l'adresse de l'archive et son empreinte SHA-256. L'archive est vérifiée avant
utilisation : un fichier corrompu est supprimé au lieu d'être installé. Aucun
mot de passe, aucun cookie et aucun jeton n'apparaît dans les journaux.

Les mises à jour sont désactivées lorsque l'application tourne depuis les
sources : seules les versions livrées se mettent à jour.

## Installation

Cette version s'installe comme les précédentes :

1. Fermez l'application après la fin des sauvegardes.
2. Téléchargez `BOITIER-TIKTOK-LIVE-1.4.6-Windows-x64.zip` et extrayez-le dans
   un nouveau dossier.
3. Copiez votre dossier `data` de l'ancienne version.
4. Ouvrez `BOITIER TIKTOK LIVE.exe`.

Ce sera la **dernière fois** que cette manipulation est nécessaire.

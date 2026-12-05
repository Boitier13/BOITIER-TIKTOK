# BOITIER TIKTOK LIVE 1.4.2

## Nouveauté : retirer les bandes noires

Certains LIVE sont diffusés en paysage, avec de larges bandes noires de part et
d'autre du contenu. Un nouvel interrupteur, **Retirer les bandes noires**, dans
la barre latérale, recadre la vidéo sur sa partie utile.

Il est **désactivé par défaut** : l'activer est un choix, jamais une surprise.

## Ce qui rend cette option sûre

Le recadrage n'est jamais décidé à l'aveugle. FFmpeg mesure d'abord la zone
réellement occupée, puis l'application applique trois garde-fous :

- **LIVE déjà plein écran** → aucun réencodage, la vidéo reste intacte et
  l'enregistrement est instantané.
- **Contenu minuscule** (moins de 160 pixels de côté) → rien n'est touché, pour
  ne pas produire une vignette illisible.
- **Échec du recadrage ou perte de l'audio** → la vidéo d'origine est conservée
  et l'enregistrement se termine normalement.

L'audio n'est jamais réencodé : il est recopié à l'identique.

## À savoir avant d'activer

Le recadrage impose un réencodage de la vidéo. Sur une capture de 30 minutes,
comptez plusieurs minutes de traitement supplémentaires, pendant lesquelles la
barre de sauvegarde indique la progression. C'est la raison pour laquelle
l'option est désactivée par défaut.

Si vous ne voyez pas de bandes noires dans vos enregistrements, laissez-la
désactivée : elle ne vous apporterait rien.

## Installation

1. Fermez l'application après la fin des sauvegardes.
2. Téléchargez `BOITIER-TIKTOK-LIVE-1.4.2-Windows-x64.zip` et extrayez-le dans
   un nouveau dossier.
3. Copiez votre dossier `data` de l'ancienne version pour garder la liste des
   créateurs, les cookies et les réglages.
4. Ouvrez `BOITIER TIKTOK LIVE.exe`.

L'exécutable n'est pas signé. Vérifiez l'empreinte du ZIP avec le
`SHA256SUMS.txt` joint à la release.

# Changelog

Updated automatically from published GitHub release notes, newest first.

<!-- BEGIN AUTOMATED RELEASE NOTES -->

## 1.4.6 — 2026-12-05

- **Mises à jour automatiques** : l'application compare sa version à
  `latest.json` publié avec chaque release, télécharge l'archive en
  arrière-plan et propose un bouton d'installation. Plus besoin de surveiller la
  page des releases ni de recopier ses données à la main.
- Vérification douze secondes après le démarrage, puis toutes les quatre
  heures ; chaque étape est écrite en clair dans le Journal.
- L'archive est vérifiée par empreinte SHA-256 avant utilisation ; un fichier
  corrompu est supprimé au lieu d'être installé.
- Le remplacement des fichiers est confié à un petit programme séparé
  (`update-helper.exe`) qui attend la fermeture de l'application, installe la
  nouvelle version et la relance.
- L'ancienne version est restaurée automatiquement si la nouvelle ne démarre
  pas : un signal de démarrage réussi conditionne sa suppression.
- Le dossier `data` est déplacé intact ; aucune donnée n'est lue ni réécrite.
- Jamais d'installation pendant un enregistrement, jamais sans confirmation.
- Mises à jour désactivées en version de développement.
- La version n'existe plus qu'à un seul endroit (`src/version.py`) ; un test
  vérifie sa cohérence avec `pyproject.toml`, l'interface et les notes de
  version.

## 1.4.5 — 2026-12-05

- **Connexion TikTok automatique** : l'application lit la session TikTok déjà
  ouverte dans Edge, sans extension ni fichier JSON à exporter puis importer.
  Les cookies sont déchiffrés par Windows (DPAPI et AES-GCM fournis par le
  système, aucune dépendance ajoutée) et ne sont jamais journalisés.
- Le bouton **Connexion TikTok** était placé dans la zone défilante du panneau
  de gauche, donc invisible alors que les messages d'erreur demandaient de
  l'ouvrir. Il est désormais fixé au-dessus de la case de cadrage.
- Si Edge est ouvert, il verrouille ses cookies : le message le dit clairement
  au lieu d'échouer sans explication.
- Chrome 127 et suivants protègent leurs cookies par un chiffrement que
  l'application ne peut pas lire ; le message propose Edge, et l'import manuel
  reste disponible dans les deux cas.
- Tests ajoutés : sélection des cookies TikTok, base verrouillée par le
  navigateur, profils ordonnés, refus explicite du format v20, et vérification
  réelle du déchiffrement DPAPI et AES-GCM sous Windows.

## 1.4.4 — 2026-12-05

- **Vraie jauge de progression** pendant le cadrage : la barre se remplit au
  rythme réel du traitement au lieu de rebondir de gauche à droite.
- FFmpeg est interrogé en mode `-progress` : chaque image traitée donne son
  pourcentage, plafonné à 99 % tant que le fichier n'est pas écrit.
- Durée de référence lue avec `ffmpeg` seul, sans dépendre de `ffprobe`.
- La jauge ne recule jamais : une valeur inférieure à celle affichée est
  ignorée.
- Lecture des erreurs FFmpeg dans un fil dédié : un tampon plein ne peut plus
  figer le traitement.
- Aucun changement de comportement : sans bandes noires, la vidéo est toujours
  publiée sans réencodage et la jauge n'apparaît pas.

## 1.4.3 — 2026-12-05

- **Correction** : la case « Retirer les bandes noires » était placée après la
  qualité dans la zone défilante, donc invisible tant qu'on ne faisait pas
  défiler la barre latérale. Elle est désormais juste au-dessus du bouton
  « Démarrer l'enregistrement », toujours visible.
- Trois tests d'interface ajoutés : visibilité sans défilement, valeur par
  défaut désactivée et transmission au processus d'enregistrement, mémorisation
  entre deux lancements.

## 1.4.2 — 2026-12-05

[Release notes and downloads](https://github.com/Boitier13/BOITIER-TIKTOK/releases/tag/v1.4.2)

### BOITIER TIKTOK LIVE 1.4.2

#### Nouveauté : retirer les bandes noires

Certains LIVE sont diffusés en paysage, avec de larges bandes noires de part et
d'autre du contenu. Un nouvel interrupteur, **Retirer les bandes noires**, dans
la barre latérale, recadre la vidéo sur sa partie utile.

Il est **désactivé par défaut** : l'activer est un choix, jamais une surprise.

#### Ce qui rend cette option sûre

Le recadrage n'est jamais décidé à l'aveugle. FFmpeg mesure d'abord la zone
réellement occupée, puis l'application applique trois garde-fous :

- **LIVE déjà plein écran** → aucun réencodage, la vidéo reste intacte et
  l'enregistrement est instantané.
- **Contenu minuscule** (moins de 160 pixels de côté) → rien n'est touché, pour
  ne pas produire une vignette illisible.
- **Échec du recadrage ou perte de l'audio** → la vidéo d'origine est conservée
  et l'enregistrement se termine normalement.

L'audio n'est jamais réencodé : il est recopié à l'identique.

#### À savoir avant d'activer

Le recadrage impose un réencodage de la vidéo. Sur une capture de 30 minutes,
comptez plusieurs minutes de traitement supplémentaires, pendant lesquelles la
barre de sauvegarde indique la progression. C'est la raison pour laquelle
l'option est désactivée par défaut.

Si vous ne voyez pas de bandes noires dans vos enregistrements, laissez-la
désactivée : elle ne vous apporterait rien.

#### Installation

1. Fermez l'application après la fin des sauvegardes.
2. Téléchargez `BOITIER-TIKTOK-LIVE-1.4.2-Windows-x64.zip` et extrayez-le dans
   un nouveau dossier.
3. Copiez votre dossier `data` de l'ancienne version pour garder la liste des
   créateurs, les cookies et les réglages.
4. Ouvrez `BOITIER TIKTOK LIVE.exe`.

L'exécutable n'est pas signé. Vérifiez l'empreinte du ZIP avec le
`SHA256SUMS.txt` joint à la release.

## 1.4.1 — 2026-12-05

[Release notes and downloads](https://github.com/Boitier13/BOITIER-TIKTOK/releases/tag/v1.4.1)

### BOITIER TIKTOK LIVE 1.4.1

Mise à jour de confort, sans changement de moteur : l'enregistrement fonctionne
comme en 1.4.0.

#### Clic droit, enfin

Les champs de saisie (pseudo, recherche de créateur, recherche d'enregistrement,
durée) et le journal acceptent désormais le **clic droit** : Couper, Copier,
Coller, Tout sélectionner. Il devient possible de coller un lien LIVE directement
dans le champ, comme dans n'importe quel logiciel Windows.

Sur un créateur, le clic droit ouvre un menu d'actions :

- **Arrêter l'enregistrement de @pseudo** — arrête uniquement celui-ci
- **Enregistrer maintenant**
- **Vérifier s'il est en direct**
- **Retirer de la liste**

Les entrées sont grisées selon l'état réel : impossible d'arrêter un créateur
inactif, ou d'en relancer un qui enregistre déjà.

#### Dossier des vidéos plus facile à trouver

Deux boutons dans la barre latérale, **Choisir…** et **Ouvrir**, sans passer par
les Réglages.

Le nouvel emplacement par défaut est **`Vidéos\BOITIER TIKTOK LIVE`**, visible
directement dans l'Explorateur Windows. Votre dossier actuel reste utilisé si
vous en aviez déjà choisi un ; seules les installations neuves prennent ce
nouveau chemin.

#### Installation

1. Fermez l'application **après la fin des sauvegardes en cours**.
2. Téléchargez `BOITIER-TIKTOK-LIVE-1.4.1-Windows-x64.zip` et extrayez-le dans
   un nouveau dossier.
3. Copiez votre dossier `data` de l'ancienne version pour conserver la liste des
   créateurs, les cookies et les réglages. Vos vidéos restent où elles sont.
4. Ouvrez `BOITIER TIKTOK LIVE.exe`.

Ne remplacez jamais les fichiers d'une version qui tourne : faites-le
application fermée.

#### Rappel

L'exécutable n'est pas signé. Vérifiez l'empreinte du ZIP avec le
`SHA256SUMS.txt` joint à la release.

## 1.4.0 — 2026-12-05

[Release notes and downloads](https://github.com/Boitier13/BOITIER-TIKTOK/releases/tag/v1.4.0)

### BOITIER TIKTOK LIVE 1.4.0

#### Nouveau nom

Le logiciel s'appelle désormais **BOITIER TIKTOK LIVE (BTL)**. Il n'est plus
« TikTok Live Recorder », et plus rien ne porte l'ancien nom : ni l'archive, ni
l'exécutable, ni la fenêtre, ni la documentation.

- `BOITIER TIKTOK LIVE.exe` — l'application
- `recorder-worker.exe` — le processus d'enregistrement isolé, un par créateur
- `BOITIER-TIKTOK-LIVE-1.4.0-Windows-x64.zip` — l'archive portable
- `COMMENCEZ ICI.txt` — le mode d'emploi court

#### Installation

1. Téléchargez `BOITIER-TIKTOK-LIVE-1.4.0-Windows-x64.zip`.
2. Extrayez le dossier complet et gardez-le tel quel.
3. Ouvrez `BOITIER TIKTOK LIVE.exe`. Aucune installation de Python n'est requise.

Au premier enregistrement, l'application télécharge et vérifie FFmpeg, environ
110 Mo. Attendez la fin de la **Sauvegarde** avant de fermer la fenêtre.

L'exécutable n'est pas signé et aucune certification antivirus n'est revendiquée.
Vérifiez l'empreinte du ZIP avec le `SHA256SUMS.txt` joint à la release.

#### Ce qui change

##### Interface plus simple et entièrement française

Trois onglets seulement : **Créateurs**, **Enregistrements**, **Journal**. Toute
l'interface, y compris les messages d'erreur et les dialogues, est en français.
Un thème sombre est disponible et mémorisé.

##### Qualité

- **480p par défaut**, ou **Originale** si vous préférez la qualité maximale.
- Le 360p n'est **pas** proposé : les recherches sur les paliers TikTok montrent
  qu'aucune variante 360p fiable n'est diffusée, la plus basse valant déjà 480p.
  Proposer ce réglage aurait promis une résolution que le service ne fournit pas.
- Si le 480p est indisponible pour un LIVE, l'application prend la variante
  inférieure disponible et affiche la résolution réellement obtenue.

##### Enregistrements

- **Vidéo et audio obligatoires** : la présence de la piste audio est vérifiée à
  la fin de chaque enregistrement ; un fichier sans son est signalé en erreur.
- **Aucune limite logicielle de simultanéité** : chaque créateur exécute son
  propre processus, un incident n'interrompt pas les autres captures.
- **Arrêt individuel** possible, sans toucher aux autres enregistrements.
- Enregistrement direct du flux, sans réencodage : la conversion finale ne
  recopie que l'audio et la vidéo dans un conteneur MP4.

##### Historique

Pseudo, date, durée, taille, résolution réelle et état du fichier. Vous pouvez
**lire** une vidéo, **ouvrir son dossier** ou la **supprimer** depuis l'interface.

##### Ce qui a été retiré

Le mode automatique, la surveillance LIVE permanente, les commentaires, les
invités, les intervenants, la vidéo combinée, les clips séparés par panneau et
tous les réglages associés. Le statut LIVE est désormais vérifié à la demande,
par le bouton **Vérifier si en direct**, ou à l'ajout d'un créateur : plus aucune
tâche de fond ne scrute votre liste.

La liste des créateurs est conservée, sans surveillance automatique.

##### Application plus légère

Retrait des dépendances `TikTokLive`, `TikTokLiveProto`, `Pillow` et de leurs
dépendances transitives : l'archive est plus petite et le démarrage plus rapide.
Les journaux techniques de diagnostic sont conservés dans le dossier `data`.

#### Reprise des données précédentes

Vous pouvez copier l'ancien dossier `data` dans le nouveau dossier de
l'application. Les vidéos déjà enregistrées restent visibles dans l'historique,
même si les fichiers les plus anciens n'ont pas toutes les métadonnées
détaillées ; elles restent lisibles, déplaçables et supprimables.

L'ancienne liste de créateurs est conservée.

Ne partagez jamais le dossier `data` ni les cookies exportés : ils contiennent
votre connexion TikTok en clair.

<!-- END AUTOMATED RELEASE NOTES -->

Based on upstream tiktok-live-recorder 7.7.1 by Michele0303.

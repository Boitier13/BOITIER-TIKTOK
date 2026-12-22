# BOITIER TIKTOK LIVE (BTL)

Application Windows pour **enregistrer les LIVE TikTok** : vidéo **et** audio,
plusieurs créateurs en même temps, aucune limite imposée par le logiciel.

**[Télécharger l'application Windows](https://github.com/Boitier13/BOITIER-TIKTOK/releases/latest)** ·
[Code source](https://github.com/Boitier13/BOITIER-TIKTOK) ·
[Signaler un problème](https://github.com/Boitier13/BOITIER-TIKTOK/issues)

## Télécharger, décompresser, ouvrir

**Une seule adresse :** <https://github.com/Boitier13/BOITIER-TIKTOK/releases/latest>

Elle pointe toujours vers la version la plus récente. Sur cette page, téléchargez
le fichier dont le nom se termine par **`Windows-x64.zip`** :

| Fichier | À qui il sert |
| --- | --- |
| `BOITIER-TIKTOK-LIVE-x.y.z-Windows-x64.zip` | **L'application.** C'est celui-ci qu'il faut. |
| `BOITIER-TIKTOK-LIVE-x.y.z-Source.zip` | Développeurs uniquement. |
| `SHA256SUMS.txt` | Vérification d'intégrité. Facultatif. |

Extrayez le ZIP dans un dossier neuf, puis ouvrez `BOITIER TIKTOK LIVE.exe`.


Au premier lancement, saisissez un pseudo TikTok ou un lien LIVE complet, puis
cliquez sur **Démarrer l'enregistrement**. Pour arrêter un seul créateur, faites
un clic droit sur sa ligne et choisissez **Arrêter l'enregistrement**. Attendez
toujours la fin de la **Sauvegarde** avant de fermer la fenêtre.

**Inutile d'installer Python, pip, FFmpeg ou d'avoir les droits administrateur.**
Au premier enregistrement, l'application télécharge FFmpeg 9.0.2 depuis Gyan.dev
(environ 110 Mo), vérifie son empreinte SHA-256 et l'installe dans son dossier de
données. Elle affiche la progression et réutilise ensuite ce moteur.

Prérequis : **Windows 10 ou 11, 64 bits**, une connexion Internet, de l'espace
disque libre et l'accès au LIVE du créateur. Ne lancez pas l'application depuis
l'aperçu du ZIP.

## Ce que fait l'application

- **Saisie d'un pseudo ou d'un lien LIVE TikTok**, avec validation stricte.
- **Statut LIVE clair** : *EN DIRECT*, *Hors ligne*, *Vérification…*, *Échec*.
  La vérification est **manuelle** (bouton « Vérifier si en direct ») et se fait
  aussi automatiquement à l'ajout d'un créateur. Aucune surveillance permanente.
- **Démarrage et arrêt manuels**, créateur par créateur ou pour toute une sélection.
- **Vidéo et audio toujours enregistrés ensemble** ; un contrôle final vérifie
  que la piste audio est bien présente.
- **Enregistrements simultanés sans plafond logiciel** : chaque créateur utilise
  son propre processus indépendant. Un incident sur l'un n'interrompt pas les autres.
- **Qualité au choix** : **480p par défaut** (économie de données) ou
  **Originale** (qualité maximale). Si le 480p n'est pas diffusé par TikTok,
  l'application prend automatiquement la qualité inférieure disponible et
  affiche la résolution réellement obtenue.
- **Historique complet** : pseudo, date, durée, taille, qualité (résolution) et
  état du fichier. Vous pouvez **lire**, **ouvrir le dossier** ou **supprimer**
  un enregistrement.
- **Dossier de destination** libre, avec contrôle de l'espace disque.
- **Fiabilité** : sauvegarde progressive, dossier de récupération en cas
  d'incident, exports atomiques et arrêt propre.
- **Connexion TikTok automatique** : l'application lit la session déjà ouverte
  dans Edge, sans extension ni fichier à manipuler.
- **Interface entièrement en français**, thème clair ou sombre.

## Où sont enregistrées les vidéos

Par défaut : **`Vidéos\BOITIER TIKTOK LIVE`** dans votre dossier personnel,
accessible depuis l'Explorateur Windows. Le bouton **Choisir…** de la barre
latérale permet de viser un autre dossier (un disque externe, par exemple),
et **Ouvrir** affiche l'emplacement courant.

Les champs de saisie acceptent le clic droit (Couper, Copier, Coller, Tout
sélectionner), ainsi que le journal pour copier un message d'erreur.

## Qualité et données

| Réglage | Usage | Remarque |
| --- | --- | --- |
| **480p** (défaut) | Recommandé : bon compromis | Réduit fortement les données et l'espace disque |
| **Originale** | Qualité maximale | Réseau et disque plus sollicités |

TikTok ne propose pas de palier 360p fiable : selon les LIVE, la variante la plus
basse vaut déjà 480p. Proposer « 360p » aurait donc promis une résolution que
TikTok ne sert pas ; l'option a été retirée. Choisissez **480p** pour limiter les
données ou **Originale** si votre connexion et votre disque le permettent.

### Retirer les bandes noires

Certains LIVE diffusent en paysage avec de larges bandes noires sur les côtés.
L'interrupteur **Retirer les bandes noires** recadre alors la vidéo sur son
contenu utile, après l'enregistrement.

Le recadrage est décidé après mesure par FFmpeg, jamais à l'aveugle :

- si le LIVE remplit déjà l'image, **aucun réencodage** n'a lieu ;
- si le contenu détecté est minuscule, la vidéo est laissée telle quelle ;
- si le recadrage échoue ou perd l'audio, **la vidéo d'origine est conservée**.

Il est désactivé par défaut. Le fichier recadré est réencodé, ce qui prend du
temps sur une longue capture : le laisser désactivé si vous ne constatez pas de
bandes noires.

Pendant ce traitement, la barre de sauvegarde se remplit au rythme réel de
l'avancement et indique un pourcentage. Elle ne rebondit plus de gauche à
droite : vous savez où en est le travail.

L'application **télécharge directement** la variante choisie : aucun réencodage
n'est effectué, la conversion finale ne fait que copier l'audio et la vidéo dans
un conteneur MP4. Cela limite la charge processeur, l'usage réseau et l'espace disque.

## Simultanéité

Lancez autant d'enregistrements que nécessaire : **le logiciel n'impose aucun
plafond**. Ce sont votre connexion Internet, votre disque et votre processeur
qui fixent la limite pratique. Chaque enregistrement est isolé dans son propre
processus et peut être arrêté indépendamment des autres.

## Si TikTok demande une connexion

Certains LIVE ou certaines régions exigent une session TikTok. L'application
reprend celle de votre navigateur : **aucune extension, aucun fichier à
manipuler**.

1. Connectez-vous à TikTok dans **Edge** (ou Chrome) et ouvrez le LIVE du
   créateur pour vérifier que vous y avez accès.
2. **Fermez le navigateur** : il verrouille le fichier de ses cookies.
3. Dans l'application, cliquez sur **Connexion TikTok**, puis sur
   **Connexion automatique**.
4. Relancez l'enregistrement.

La session est relue à chaque connexion automatique : si TikTok l'expire,
connectez-vous de nouveau dans le navigateur et recliquez sur le bouton.

Windows protège ces cookies par le compte utilisateur courant : la lecture
n'est possible que depuis votre propre session Windows. Aucune valeur n'est
écrite dans le journal. Chrome, à partir de sa version 127, protège ses cookies
par un chiffrement que l'application ne peut pas lire ; Edge reste compatible,
et l'import manuel décrit ci-dessous reste disponible dans les deux cas.

### Import manuel (si la connexion automatique échoue)

L'application fournit une petite extension **auditable**, limitée à TikTok.

1. Dans l'application, cliquez sur **Connexion TikTok → Ouvrir le dossier de l'exportateur**.
2. Dans le navigateur : `edge://extensions` (ou `chrome://extensions`), activez le
   **mode développeur**, puis **Charger l'extension non empaquetée** et
   sélectionnez le dossier `tiktok-cookie-exporter`.
3. Connectez-vous à TikTok et vérifiez que vous voyez bien le LIVE.
4. Ouvrez **Exportateur de connexion TikTok** depuis le menu des extensions et
   cliquez sur **Exporter la connexion TikTok**.
5. Dans la fenêtre **Connexion TikTok** de l'application, cliquez sur
   **Importer les cookies** et sélectionnez `tiktok-recorder-cookies.json`.
6. Relancez l'enregistrement. Réexportez si TikTok expire la session.

Le fichier d'export contient les informations d'accès au compte : **gardez-le privé**.
Ne le joignez jamais à un ticket ni à un commit. L'extension n'a ni service en
arrière-plan, ni statistiques, ni envoi vers Internet. Source complète dans
[`browser-extension/tiktok-cookie-exporter`](browser-extension/tiktok-cookie-exporter).
Importer des cookies ne donne pas accès à un LIVE que le compte ne peut pas regarder.

## Mises à jour

L'application se met à jour seule : elle vérifie douze secondes après son
démarrage, puis toutes les quatre heures, si une version plus récente existe.
L'archive se télécharge en arrière-plan et un bouton **« Installer la mise à
jour »** apparaît en bas de la fenêtre quand elle est prête.

- Rien ne s'installe sans votre accord, et jamais pendant un enregistrement.
- L'archive est vérifiée par son empreinte SHA-256 avant utilisation.
- Le dossier `data` est déplacé intact : réglages, liste des créateurs et
  connexion TikTok sont conservés.
- L'ancienne version est conservée jusqu'au premier démarrage réussi de la
  nouvelle ; si celui-ci échoue, elle est restaurée et relancée automatiquement.
- Les mises à jour sont désactivées quand l'application tourne depuis les
  sources (`Start.pyw`, `Run from source.cmd`).

Chaque release publie un fichier `latest.json` qui décrit la version, l'adresse
de l'archive et son empreinte. Sans ce fichier, aucune mise à jour n'est
proposée : l'intégration continue refuse de publier une release qui l'omettrait.

## Fichiers, réglages et mises à jour

L'application crée un dossier **`data`** à côté de l'exécutable. Les vidéos vont
par défaut dans **`data/recordings`** ; vous pouvez choisir un autre dossier dans
**Réglages**. Les réglages, la liste des créateurs, FFmpeg et les cookies importés
restent dans `data`. Les cookies sont stockés localement en clair, protégés par
les droits normaux du compte Windows ; voir [Privacy](PRIVACY.md).

Gardez `data` privé. Pour mettre à jour, extrayez la nouvelle version dans un
dossier séparé, fermez l'ancienne après sauvegarde, puis copiez votre dossier
`data` si vous le souhaitez. Aucun remplacement de code ni mise à jour cachée.

## Limites et dépannage

- **Qualité 480p indisponible** : TikTok ne diffuse pas toujours de 480p.
  L'application prend alors la variante la plus proche et indique la résolution
  réellement enregistrée dans l'historique.
- **Connexion requise / accès refusé** : vérifiez l'accès dans le navigateur,
  puis importez un nouvel export. Ne partagez pas le fichier de cookies. Un VPN,
  un proxy, une restriction régionale ou une limite TikTok peuvent aussi bloquer.
- **Échec du moteur vidéo** : vérifiez Internet et l'espace disque. Les empreintes
  non conformes sont refusées. Les utilisateurs avancés peuvent installer FFmpeg
  et ffprobe ensemble et les placer dans le PATH, ou définir
  `TIKTOK_RECORDER_FFMPEG` vers l'exécutable FFmpeg (ffprobe doit être dans le
  même dossier).
- **L'arrêt prend du temps** : attendez **Sauvegarde**. Fermer ou tuer un
  processus pendant cette étape peut laisser une vidéo incomplète.
- **Échec de sauvegarde / disque plein** : l'application signale l'erreur et
  conserve la capture dans un dossier `.recording-…`. Libérez de l'espace, puis
  récupérez le contenu ; ne supprimez pas ce dossier avant récupération.
- **Avertissement Windows** : les versions ne sont pas signées. Vérifiez les
  empreintes de la release, ou compilez depuis la source publiée. Ne désactivez
  pas l'antivirus pour lancer l'application.
- **Installation depuis la source** : installez Python 3.11+ avec Tcl/Tk, puis
  double-cliquez sur **Run from source.cmd**. Le script crée un environnement
  local et installe les dépendances épinglées depuis PyPI.

TikTok modifie fréquemment ses services. La disponibilité, les commentaires,
les invités et l'authentification peuvent changer sans préavis. Cette application
est non officielle et n'est pas affiliée à TikTok. Enregistrez uniquement les
contenus que vous avez le droit de conserver, dans le respect des lois, des droits
des créateurs et des conditions d'utilisation de TikTok.

## Transparence et sécurité

La release inclut le code source lisible dans `source/`. Aucun packing UPX,
aucune obfuscation, aucune télémétrie, aucun démarrage automatique, aucune
capture d'écran, aucune prise de son par le microphone et aucun envoi
automatique de fichiers. L'application télécharge le flux média du LIVE ; elle
ne filme pas l'écran.

Voir [Security](SECURITY.md) pour les contrôles de release, [Privacy](PRIVACY.md)
pour les destinations réseau et les données locales, et les
[notices tierces](THIRD-PARTY-NOTICES.md) pour les licences des composants.
Chaque release fournit **SHA256SUMS.txt** et un rapport de sécurité lié à
l'empreinte exacte du ZIP.

## Compiler et tester

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools/build_release.py
```

La compilation produit le ZIP Windows et le ZIP source dans `release-artifacts`.
Compilez sous Windows x64 ; PyInstaller ne fait pas de compilation croisée.
Les tests d'interface (`tests/test_gui.py`, `tests/test_high_dpi_ui.py`) exigent
un bureau Windows : ailleurs, ils sont ignorés automatiquement et le reste de la
suite s'exécute normalement.
La spécification de packaging, les dépendances épinglées et les tests sont
publics. Voir [Contributing](CONTRIBUTING.md).

## Crédits et licence

Licence MIT. Basé sur [Michele0303/tiktok-live-recorder](https://github.com/Michele0303/tiktok-live-recorder),
avec le copyright et la licence d'origine conservés. Ce fork propose l'interface
Windows en français, l'enregistrement concurrent isolé par processus, l'historique
des vidéos, le choix de qualité et l'empaquetage portable.

Le téléchargement et la conversion utilisent [FFmpeg](https://ffmpeg.org),
téléchargé séparément depuis [Gyan.dev](https://www.gyan.dev/ffmpeg/builds/) sous
la licence GPLv3 de cette compilation. Les licences des dépendances sont distinctes
de la licence MIT de l'application.

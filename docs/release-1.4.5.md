# BOITIER TIKTOK LIVE 1.4.5

## La connexion TikTok se fait en un clic

Jusqu'ici, connecter TikTok demandait d'installer une extension dans le
navigateur, de se connecter, d'exporter un fichier JSON, puis de l'importer dans
l'application. Cinq étapes, dont aucune n'était évidente.

Désormais : **Connexion TikTok → Connexion automatique**. C'est tout.

L'application lit la session TikTok déjà ouverte dans **Edge**. Pas d'extension,
pas de fichier, rien à copier. Si vous utilisez Chrome, cela fonctionne aussi
tant que sa version est antérieure à la 127.

## Ce qu'il faut savoir

- **Fermez Edge avant de cliquer.** Un navigateur ouvert verrouille le fichier
  de ses cookies ; l'application vous le dit clairement si c'est le cas.
- Vous devez être **connecté à TikTok dans Edge**, avec accès au LIVE concerné.
  Une session ne donne pas accès à un LIVE que votre compte ne peut pas voir.
- La session est relue à chaque connexion : si TikTok l'expire, reconnectez-vous
  dans le navigateur et recliquez sur le bouton.

Vos cookies restent sur votre PC. Windows les protège par votre compte
utilisateur : seule votre propre session Windows permet de les lire. Aucune
valeur de cookie n'apparaît dans le journal.

## Le bouton était invisible

Le message d'erreur disait « Ouvrez « Connexion TikTok » ». Ce bouton se trouvait
**sous la zone défilante** du panneau de gauche, caché sous « Qualité vidéo ».
Il fallait deviner qu'il fallait faire défiler pour le trouver.

Le bouton **Connexion TikTok** est maintenant fixé en bas du panneau, juste
au-dessus de la case de cadrage : visible sans jamais faire défiler. C'est la
même correction que celle apportée à « Retirer les bandes noires » en 1.4.3.

## Ce qui ne change pas

- L'import manuel par extension reste disponible, sous le bouton automatique.
- Les enregistrements, le cadrage, la jauge et les réglages sont intacts.
- Sans connexion configurée, l'application fonctionne comme avant : TikTok
  demande rarement une session.

## Installation

1. Fermez l'application après la fin des sauvegardes.
2. Téléchargez `BOITIER-TIKTOK-LIVE-1.4.5-Windows-x64.zip` et extrayez-le dans
   un nouveau dossier.
3. Copiez votre dossier `data` de l'ancienne version pour garder la liste des
   créateurs, les cookies et les réglages.
4. Ouvrez `BOITIER TIKTOK LIVE.exe`.

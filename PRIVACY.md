# Confidentialité et réseau

L'application de bureau conserve localement les enregistrements, les réglages,
la liste des créateurs, les journaux et les cookies TikTok importés. Elle ne
contient ni statistiques d'usage, ni remontée d'incident, ni capture d'écran,
ni micro, ni démarrage automatique, ni envoi automatique des enregistrements.

## Connexions

- `www.tiktok.com`, les points d'accès webcast de TikTok et les CDN média :
  recherche du créateur et de la salle, vérification de l'accès, média.
- `tikrec.com` : service de signature hérité pour retrouver l'identifiant de
  salle. Ses requêtes reçoivent le pseudo du créateur, jamais les cookies TikTok.
- `www.gyan.dev` : téléchargement unique et épinglé de FFmpeg si aucun moteur
  n'est disponible. L'empreinte SHA-256 complète est vérifiée avant toute
  extraction d'exécutable.
- `github.com` et son stockage de releases : vérification des mises à jour,
  douze secondes après le démarrage puis toutes les quatre heures, et
  téléchargement de l'archive quand une version plus récente existe. Aucune
  donnée locale n'est envoyée : seule une requête de lecture est faite. Les
  mises à jour sont désactivées lorsque l'application tourne depuis les sources.

Toute requête Internet révèle l'adresse IP et l'agent utilisateur au service
destinataire. TikTok peut associer une requête authentifiée à un compte.
L'application ne contrôle ni la conservation ni le suivi des services tiers.

Les cookies de connexion configurés sont installés comme cookies sécurisés de
domaine `.tiktok.com` dans les clients HTTP. Ils ne sont transmis ni aux CDN
média, ni à un autre domaine, ni au service de signature tiers. Voir
`src/http_utils/http_client.py` et ses tests de portée des cookies.

## Fichiers de connexion locaux

L'exportateur Chrome ne lit les cookies TikTok applicables qu'après un clic sur
Exporter. Il crée un fichier JSON local et n'effectue aucun envoi réseau.
L'enregistreur valide le format et l'importe dans `data/src/cookies.local.json`.
Ce fichier est **en clair**, non chiffré par l'application. Toute personne ayant
accès à ce fichier peut utiliser la session. Gardez le dossier `data` et les
exports JSON privés, supprimez les exports inutiles et révoquez l'accès via la
gestion des sessions TikTok.

Les vidéos peuvent contenir la voix, l'image et des informations d'autres
personnes. Les journaux peuvent contenir des pseudos, des identifiants de salle,
des noms de fichiers locaux et des détails d'erreur. Inspectez-les avant de les
partager. Aucune de ces données personnelles n'a sa place dans un rapport public.

Le dépôt et les archives de release ne contiennent ni cookie de mainteneur, ni
session de compte, ni liste de créateurs, ni enregistrement, ni journal privé,
ni fichier de configuration.

# Sécurité

## Vérifier une release

Téléchargez uniquement les fichiers attachés à une release de ce dépôt. Comparez
l'empreinte du ZIP avec le `SHA256SUMS.txt` de cette release, par exemple :

```powershell
Get-FileHash .\BOITIER-TIKTOK-LIVE-1.4.6-Windows-x64.zip -Algorithm SHA256
```

Le rapport de sécurité de la release enregistre l'empreinte exacte de l'artefact,
le moteur antivirus, la version de signatures, la date d'analyse et le résultat.
Les rapports distinguent une analyse terminée d'un analyseur indisponible. Un
résultat sans détection n'est pas une preuve d'innocuité.

L'exécutable est actuellement **non signé**. Aucune certification Microsoft,
GitHub ou d'un éditeur antivirus n'est revendiquée. Le projet ne demande jamais
de désactiver l'antivirus, d'ajouter des exclusions ou de contourner un
avertissement du navigateur.

## Mises à jour

L'application compare sa version au fichier `latest.json` publié avec chaque
release, qui indique la version, l'adresse de l'archive et son empreinte
SHA-256. L'archive téléchargée est vérifiée avant utilisation ; un fichier dont
l'empreinte diffère est supprimé et jamais installé.

L'adresse du manifeste est fixe et pointe vers ce dépôt : elle n'est jamais lue
depuis un fichier local modifiable. Seules les adresses HTTPS de GitHub sont
acceptées continuent, et le nom du fichier d'archive doit contenir la version
annoncée.

L'installation n'a lieu qu'après confirmation, jamais pendant un enregistrement.
L'ancienne version est conservée jusqu'au premier démarrage réussi de la
nouvelle ; à défaut de ce signal, elle est restaurée et relancée. Le dossier
`data` est déplacé intact et n'est jamais réécrit.

L'intégration continue refuse de publier une release dont le manifeste serait
absent, incohérent avec la version du produit ou avec l'archive livrée.

## Contrôles de release

- Tests de régression : isolation des workers, portée des cookies par domaine,
  masquage des secrets, validation des options IPC, refus des empreintes FFmpeg
  non conformes, vérification de la présence de l'audio.
- Résolution de dépendances fraîche et rapport `pip-audit` pour les paquets
  d'exécution livrés. Il couvre les avis connus, pas les vulnérabilités inconnues.
- Contrôles du contenu de l'archive excluant identifiants, enregistrements,
  données privées et chemins absolus propres au développeur.
- Auto-tests hors ligne de l'interface empaquetée et du worker companion.
- Analyse antivirus de l'application extraite et de son ZIP, avec le rapport réel.

## Ce que l'application ne fait pas

Aucune mise à jour automatique du code, aucun UPX, aucune obfuscation, aucun
enregistrement d'écran, aucune prise de son par le microphone, aucun démarrage
automatique, aucune télémétrie. L'application télécharge le flux média du LIVE.

## Signaler un problème

N'incluez jamais de cookies, de fichier `cookies.local.json`, d'identifiants de
session ni d'enregistrement dans un ticket public. Utilisez les canaux privés
prévus par le dépôt pour tout élément sensible.

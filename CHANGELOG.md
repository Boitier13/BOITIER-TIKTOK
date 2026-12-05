# Changelog

Updated automatically from published GitHub release notes, newest first.

<!-- BEGIN AUTOMATED RELEASE NOTES -->

## 1.4.1 — 2026-12-05

- **Menu clic droit** dans les champs de saisie (pseudo, recherche, durée) et dans
  le journal : Couper, Copier, Coller, Tout sélectionner. Le collage d'un lien
  LIVE fonctionne enfin au clic droit, comme dans un champ Windows normal.
- **Clic droit sur un créateur** : « Arrêter l'enregistrement de @pseudo »,
  « Enregistrer maintenant », « Vérifier s'il est en direct », « Retirer de la
  liste ». Les entrées s'activent ou se grisent selon l'état réel de la session.
- **Choix du dossier visible** : deux boutons « Choisir… » et « Ouvrir » dans la
  barre latérale, au lieu du seul « Ouvrir le dossier ».
- **Nouvel emplacement par défaut** : `Vidéos\BOITIER TIKTOK LIVE`, pour retrouver
  les enregistrements depuis l'Explorateur sans chercher le dossier de
  l'application. Une configuration existante reste respectée.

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

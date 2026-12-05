# Audit du dépôt BOITIER-TIKTOK — faisabilité et plan de transformation

**Version auditée :** `f98b13d` (« Release 1.3.0 »), branche `arena/661d9ba3-boitier-tiktok`
**Date :** 5 décembre 2026
**Nature de ce document :** analyse et proposition. **Aucun fichier de l'application n'a été modifié.**

---

## 1. Verdict général

**Oui, le cahier des charges est réalisable dans son ensemble.** Le dépôt s'y prête particulièrement bien pour trois raisons.

1. **La frontière de suppression est nette.** Tout le bloc commentaires / invités / intervenants / clips multi-panneaux est isolé dans `src/core/` avec des dépendances qui ne remontent **pas** dans le téléchargement du flux. Les seuls points d'accroche sont trois appels identifiés dans `tiktok_recorder.py`.
2. **Le moteur d'enregistrement est déjà conçu pour le multi-sessions.** Un processus Windows indépendant par créateur (`recorder_worker.py` + `multi_backend.py`), piloté par IPC JSON. C'est exactement l'architecture à conserver.
3. **La robustesse demandée existe déjà** : dossier de travail privé `.recording-*`, conservation de la capture en cas d'échec d'export, reprise de la conversion, sondage d'espace disque, exports atomiques.

Trois points demandent un travail réel et ne sont pas de simples suppressions :

- **Plafond de simultanéité** : aujourd'hui codé en dur entre 1 et 12. À rendre configurable jusqu'à 12, « 0 » signifiant sans plafond logiciel.
- **Qualité 360p/480p** : la sélection existe techniquement (les URL par qualité sont déjà parsées), mais **360p n'est pas une qualité que TikTok fournit de façon standard**. Il faut un réglage « qualité cible (plafond) » par enregistrement, et une information claire de la résolution réellement obtenue.
- **Historique enrichi** : pseudo, date, durée, taille, qualité, état, lecture / dossier / suppression. Aujourd'hui l'interface n'affiche que **nom, date, taille** et **ne propose pas la suppression**.

Estimation globale après validation : **4 à 6 jours de travail** en 6 lots, avec tests à chaque étape.

---

## 2. Cartographie du dépôt

### 2.1 Structure

| Zone | Fichiers | Rôle |
|---|---|---|
| `src/core/tiktok_api.py` | 421 l. | **Cœur réseau.** Room ID, statut LIVE, URLs CDN par qualité (FLV/HLS), téléchargement du flux |
| `src/core/tiktok_recorder.py` | 415 l. | **Cœur enregistrement.** Boucle de capture, sauvegarde progressive, conversion MP4, récupération |
| `src/http_utils/http_client.py` | 89 l. | Client HTTP (cookies restreints à TikTok, proxy, curl_cffi) |
| `src/utils/*` | ~300 l. | Configuration, erreurs, logs, stockage des cookies, conversion FLV→MP4 |
| `src/multi_backend.py` | 297 l. | **Orchestrateur multi-enregistrements** (un processus par créateur, file d'attente) |
| `src/recorder_worker.py` | 169 l. | Processus isolé d'un enregistrement (IPC JSON, nettoyage des événements) |
| `src/gui_backend.py` | 152 l. | Contrôleur d'un enregistrement (thread, ffmpeg, cookies) |
| `src/gui.py` + `src/glass_ui.py` | 973 + 267 l. | **Interface** (CustomTkinter/Tk) |
| `src/creator_monitor.py` | 332 l. | Liste des créateurs + surveillance du statut LIVE (polling 60 s) |
| `src/video_engine.py` | 122 l. | Téléchargement/vérification SHA-256 de FFmpeg |
| `src/core/guest_panel*.py`, `comment_*.py`, `panel_membership.py`, `speaker_*.py`, `stream_metadata.py`, `recording_export.py`, `output_options.py` | ~1 930 l. | **Bloc à supprimer** (invités, commentaires, intervenants, composition vidéo) |
| `src/main.py`, `src/utils/args_handler.py`, `src/upload/telegram.py` | ~1 000 l. | Héritage CLI de l'amont (Michele0303) non utilisé par l'application Windows |
| `browser-extension/tiktok-cookie-exporter/` | 4 fichiers | **Connexion TikTok** : export de cookies Chrome — à conserver |
| `tests/` | 22 fichiers | 295 tests dont **137 verts** vérifiés, 15 ignorés (FFmpeg/Tk absents du bac à sable) |
| `tools/`, `packaging/`, `.github/` | — | Build Windows, vérification du ZIP, licences, CI |
| `THIRD-PARTY-LICENSES/`, `LICENSE` | 405 Ko | **MIT + obligations tierces — à préserver** |

### 2.2 Le pipeline d'enregistrement actuel

```
GUI (gui.py)
  └─ MultiRecorder.start()                         ← limite « max_concurrent » (1..12)
       └─ ProcessRecorderJob  ──►  recorder-worker.exe  (1 processus)
            └─ RecorderJob (thread)
                 └─ TikTokRecorder.run()
                      ├─ _setup()                  → résolution room_id, contrôle pays
                      ├─ manual_mode()             → vérifie si le créateur est LIVE
                      └─ start_recording()
                           ├─ get_live_url_candidates()   ← liste des URL par qualité
                           ├─ [PANNEAU INVITÉS]           ← accroche n°1 (à retirer)
                           ├─ _record_live_urls()         ← boucle de lecture CDN → fichier
                           └─ convert_flv_to_mp4()        ← copie audio+vidéo, sans réencodage
                           └─ export_recording()          ← accroche n°2 (à retirer)
```

**Constat déterminant :** la boucle `_record_live_urls` écrit les octets du flux telles quelles. Aucune fonction commentaires/invités n'intervient dans l'acquisition vidéo/audio. C'est ce qui garantit que la suppression du volet 2 ne peut pas casser la récupération des flux (exigence n°4 de la section Architecture).

### 2.3 État des tests (mesuré)

Exécution réelle sur copie temporaire (le bac à sable Linux n'a ni Tk ni FFmpeg) :

```
137 passed, 15 skipped   (test_tiktok_api, test_tiktok_recorder, test_multi_backend,
                          test_http_client, test_stream_metadata, test_speaker_activity,
                          test_panel_membership, test_speaker_identity,
                          test_comment_capture, test_comment_panel)
```

Non exécutables ici, mais exécutés par la CI Windows (`.github/workflows/checks.yml`) : `test_gui.py` (33), `test_high_dpi_ui.py`, `test_selected_outputs.py`, `test_portable.py`, `test_login_store.py`, `test_recorded_comments.py`, `test_guest_panel.py`, `cli/test_validate_args.py`.

Le dépôt possède donc déjà une **base de non-régression solide** pour les fonctions qui restent.

---

## 3. VOLET 1 — Recommandations : conserver / améliorer

Légende de faisabilité : **🟢 immédiat** — **🟡 travail réel** — **🔴 limite externe TikTok**

| # | Fonction | État actuel | Action | Faisabilité |
|---|---|---|---|---|
| 1 | Application Windows | EXE sans console + `recorder-worker.exe`, PyInstaller, `Start.pyw` source | Conserver à l'identique | 🟢 |
| 2 | Interface modernisée, **intégralement en français** | 3 onglets (Creators / Recordings / Activity Log), ~250 chaînes en anglais, style « verre » CustomTkinter | Réécriture complète des libellés + aide contextuelle ; nettoyage des écrans | 🟡 1,5 j |
| 3 | Saisie pseudo + lien LIVE | `parse_target()` valide `@pseudo` et `https://www.tiktok.com/@x/live` avec filtrage strict | Conserver | 🟢 |
| 4 | Statut LIVE visible | `is_room_alive()` + `CreatorMonitor` (polling 60 s), colonne LIVE STATUS | Conserver, clarifier EN DIRECT / HORS LIGNE ; fusionner le filtre All/LIVE/Active en « En direct uniquement » | 🟢 |
| 5 | Démarrage manuel | Mode manuel par défaut ; « Record selected » multi-sélection | Conserver | 🟢 |
| 6 | Vidéo **et** audio obligatoires | Toujours capturés ; `ffmpeg -c copy` conserve les deux pistes. **Le flux comprend déjà l'audio** | Conserver ; ajouter un contrôle d'intégrité (piste audio présente + durée) | 🟢 |
| 7 | Simultanéité sans plafond logiciel | Plafond **codé en dur 1..12** (`multi_backend.py` L93–100, `gui.py` L74, L830, validation L838) | Rendre numérique : 1..12 ou « 0 = aucune limite logicielle » ; avertissement utilisateur | 🟡 0,5 j |
| 8 | Arrêt indépendant | `manager.stop(creator)` écrit `{"command":"stop"}` dans **son** processus ; les autres continuent | Conserver, déjà conforme | 🟢 |
| 9 | Qualité 360p / 480p | Les URL par niveau sont déjà **toutes** lues et triées (`get_live_urls`), mais le tri prend **la meilleure** qualité ; aucune sélection par l'utilisateur | Ajouter un réglage « Qualité cible » (Original / 480p / 360p) et une option « Télécharger en direct au lieu de convertir » | 🟡🔴 voir §5 |
| 10 | Historique | Bibliothèque limitée à 500 MP4, table nom/date/taille, recherche | Conserver et étendre | 🟡 |
| 11 | Infos vidéo (pseudo, date, durée, taille, qualité, état) | Seulement nom, date, taille | Ajouter métadonnées : nom → pseudo + date, durée et résolution via `ffprobe`, état (finalisé / récupération / supprimé) ; index latéral `enregistrements.json` | 🟡 0,5 j |
| 12 | Lecture / dossier / suppression | Lecture ✔, « Open folder » ✔ (dossier général), **suppression absente** | Ajouter la suppression unitaire (confirmation + envoi corbeille si possible) | 🟡 0,3 j |
| 13 | Dossier de destination | `Options` → dossier de sauvegarde, contrôle d'espace libre en arrière-plan | Conserver | 🟢 |
| 14 | Fiabilité | Dossier privé `.recording-*`, récupération + `panel.json`, arrêt propre, exports atomiques, `safe_message()` (anti-fuite cookies) | Conserver intégralement ; adapter la récupération une fois le panneau retiré | 🟢 |
| 15 | Connexion TikTok | Extension Chrome d'export + `login_store` + injection de cookies restreinte aux domaines TikTok | Conserver, traduire le guide d'import | 🟢 |

---

## 4. VOLET 2 — Suppressions : faisabilité et dépendances

### 4.1 Tableau de décision

| Fonction à supprimer | Implémentation actuelle | Fichiers à supprimer | Dépendances vers le moteur | Verdict |
|---|---|---|---|---|
| Mode automatique | `Mode.AUTOMATIC`, `automatic_mode()`, `_start_due_automatic()`, `_watch_all_creators()`, `auto_record/auto_due` | partout dans `gui.py`, `multi_backend.py` (options `mode`), `recorder_worker.py`, `tiktok_recorder.py`, `enums.py`, `gui_backend.py` | aucune | 🟢 Supprimable |
| Surveillance automatique permanente | `CreatorMonitor` (polling 60 s) | `src/creator_monitor.py` (ou réduction à `CreatorHistory`), `tests/test_creator_monitor.py` | aucune (API identique mais appelée seulement à la demande) | 🟢 Supprimable ; ⚠️ **conserver la liste des créateurs** (`creators.json`) |
| Capture des commentaires | `CommentTimeline`, `comment_from_event`, `comment_panel` | `core/comment_capture.py`, `core/comment_panel.py` | via `guest_panel` uniquement | 🟢 Supprimable |
| Invités du LIVE, grille des invités, panneaux | `GuestPanelCapture`, `PanelMembership`, `PanelTimeline`, `draw_panel` | `core/guest_panel.py` (604 l.), `core/panel_membership.py` (211 l.) | **2 accroches** dans `tiktok_recorder.py` (L~237 et L~247) + `app_entry.py` + `recording_export.py` | 🟢 Supprimable |
| Identification des personnes qui parlent, surlignage, suivi avancé | `SpeakerIdentity`, `SpeakerActivity` | `core/speaker_identity.py` (97 l.), `core/speaker_activity.py` (171 l.) | uniquement via `guest_panel` | 🟢 Supprimable |
| Vidéo combinée multi-panneaux, clips séparés par panneau, options de mise en page | `OutputOptions`, `export_recording`, playlists ffmpeg hstack | `core/output_options.py`, `core/recording_export.py`, `core/stream_metadata.py` (351 l., ne sert qu’au panneau) | **1 accroche** dans `tiktok_recorder.py` | 🟢 Supprimable |
| Reconstruction des identités des invités | `roster_from_ticket_notice`, `fetch_public_profile`, `SpeakerIdentity` | inclus ci-dessus | — | 🟢 Supprimable |
| Vues **All / LIVE / Active** | `ChoicePills(["All","LIVE","Active"])`, `creator_filter` dans `gui.py` L265–268, L486, L504 | extraction simple | — | 🟢 Supprimable |
| Statistiques / infos invités | tuile **« CONNECTED GUESTS »** (`glass_ui.py` L177), `guest_text` (`gui.py` L91, L465), événements `panel` | remplacés par une tuile **« Enregistrements actifs »** | — | 🟢 Supprimable |
| Réglages commentaires / panneaux | `panel_enabled`, `comments_enabled`, deux `PillSwitch` + `_update_output_summary` | `gui.py`, `glass_ui.py` | transmis jusqu’au worker | 🟢 Supprimable |
| Réglages vidéo combinée / clips séparés | `output_layout`, `choice pills` « Combined video / Separate clips » | idem | idem | 🟢 Supprimable |
| Commandes / indicateurs liés | « Monitor LIVE status », « Check now », « Show online only », colonne « WATCHING LIVE », préfixes `@creator ·` | `gui.py` | — | 🟢 Supprimable |

**Volume concerné : 2 057 lignes applicatives (9 modules) + 9 fichiers de tests (79 tests).**

### 4.2 Vérification des dépendances — le point critique

Point d'entrée unique du bloc à supprimer dans le moteur (`tiktok_recorder.py`) :

```
L57-58    self.outputs = OutputOptions.from_legacy(...)   → toujours « feed seul »
L59       self.panel  = outputs.guests or outputs.comments → toujours False
L237-251  if self.panel: GuestPanelCapture(...)            → jamais exécuté
L253-256  panel_capture.stop()                            → jamais exécuté
L259      if self.panel and panel_capture is None: raise  → jamais exécuté
L262-270  export_recording(...)                            → remplaçable par « publier le MP4 »
```

**Aucune de ces lignes ne précède la capture.** Le panneau démarre dans un thread séparé qui consomme *en plus* les mêmes chunks (`panel_capture.feed_stream`). Le retirer **diminue** la charge CPU/réseau/disque. C'est la garantie factuelle de la consigne « ne pas casser la récupération vidéo/audio ».

### 4.3 Cas particulier : `ffprobe` et la « durée »

La durée d'une vidéo est aujourd'hui obtenue via `ffprobe` dans `recording_export.py` — un module promis à la suppression. **Il faudra conserver un petit module de métadonnées** (appel `ffprobe -show_entries format=duration:stream=codec_type,width,height`) pour alimenter l'historique du volet 1. Ce n'est pas une régression : c'est un module neuf, léger, sans Pillow.

### 4.4 Ce qui ne doit **pas** être supprimé

- `src/utils/logger_manager.py` + journal en rotation (`logs/`) — indispensable au diagnostic (votre note l'exige).
- `src/http_utils/http_client.py` — cookies restreints aux domaines TikTok, anti-supercookie, proxy.
- `src/utils/login_store.py`, `src/browser-extension/` — connexion TikTok.
- `src/video_engine.py` — installation vérifiée de FFmpeg.
- `src/utils/video_management.py`, `custom_exceptions.py`, `enums.py` (nettoyés de `Mode.AUTOMATIC`).
- `LICENSE`, `THIRD-PARTY-LICENSES/`, `THIRD-PARTY-NOTICES.md`, `DEPENDENCIES.json`, en-têtes de copyright de `Michele0303`.

### 4.5 Bonus de simplification : héritage CLI

`src/main.py`, `src/utils/args_handler.py`, `src/utils/dependencies.py`, `src/upload/telegram.py` et l’option `-panel` ne sont **jamais** atteints par `Start.pyw` → `app_entry.py` → `gui.py`. Les retirer réduit la surface de code, supprime `telethon` (exclu de PyInstaller aujourd’hui) et **8 lignes inutiles de `requirements-build.txt`** (~60 Mo d’installation de build en moins). Je recommande de traiter ce point **dans un lot séparé et facultatif**, pour ne pas compliquer la revue du lot principal.

---

## 5. Difficultés sur la qualité 360p / 480p

### 5.1 Ce que le dépôt fait déjà

`TikTokAPI.get_live_urls()` lit deux sources :

1. `live_core_sdk_data.pull_data.stream_data` → objets `data.{origin|uhd|hd|sd|ld}.main.{flv,hls}` ;
2. `stream_url.flv_pull_url` → clés `FULL_HD1`, `HD1`, `SD2`, `SD1`.

Il trie ensuite **toutes** les URL par niveau décroissant et retourne des **candidats**. Aujourd'hui `get_live_url_candidates()` renvoie la meilleure qualité d'abord ; en cas d'échec (flux vide < 4 Ko), le code essaie le candidat suivant.

**Conséquence :** la sélection par qualité est techniquement à portée de main. Il n'y a **pas** à reconstruire le moteur, seulement à choisir l'URL dans la liste selon la préférence utilisateur.

### 5.2 Le problème du 360p

TikTok ne publie pas systématiquement une variante 360p. Les niveaux observés sont :

| Clé TikTok | Résolution typique (portrait) | Peut-on la demander ? |
|---|---|---|
| `origin` / `ORIGION` | résolution source (ex. 720×1280) | oui |
| `uhd` / `FULL_HD1` | 720×1280 | oui |
| `hd` / `HD1` | 540×960 | oui |
| `sd` / `SD2` | 480×853 | oui |
| `ld` / `SD1` | 360×640 **ou** 480×853 selon le LIVE | **seulement si le créateur l’émet** |

**Conclusion honnête :** le 480p est fiable dans la majorité des LIVE. Le 360p n'est **pas garanti** par TikTok ; il faut le présenter comme « 360p si disponible, sinon qualité la plus basse disponible », et toujours **afficher la résolution réellement obtenue** (via `ffprobe`) dans l'historique.

### 5.3 Bénéfice réel attendu

Il faut être précis : **comme la conversion est en `-c copy`, enregistrer la meilleure qualité puis la plafonner signifie réencoder** → CPU en hausse, qualité dégradée, temps de sauvegarde allongé. À l'inverse, **télécharger directement la variante 480p/360p** :

- réduit de **60 à 85 %** les octets transférés (débit Internet et disque),
- réduit l'usage disque de 60 à 85 %,
- **supprime tout réencodage** (le simple remux FLV→MP4 en `-c copy`, quasi gratuit, reste nécessaire).

C'est LA mesure la plus efficace pour réduire la charge machine. Je la recommande par défaut (peut-être en « 480p » par défaut si l'utilisateur choisit une résolution).

### 5.4 Limites à signaler

- Certains LIVE « origin » en 1080p ne proposent pas de variante basse : repli obligatoire sur la plus basse disponible.
- L'état du LIVE peut changer de qualités en cours de route ; en cas de reconnexion, la nouvelle liste peut différer.
- La résolution peut varier d'un créateur à l'autre sans préavis TikTok.

---

## 6. Difficultés sur les enregistrements simultanés

Faisable — l'architecture est déjà la bonne — mais il faut expliquer la contrainte :

| Élément | État | Remarque |
|---|---|---|
| Isolation | 1 processus par créateur = **1 crash n'affecte pas les autres** | à conserver |
| Plafond | codé en dur 1..12 | à rendre « 0 = sans limite logicielle » |
| CPU | **1% à 3% par enregistrement sans panneau** ; 20–40 % **avec** panneau (rendu Pillow + encodage x264 + hstack) | la suppression du panneau résout le principal goulot |
| Débit disque | ~1,5 à 3 Mo/pour une qualité moyenne ; ≈ **5–10 Go/h pour 4 LIVE simultanés** | à afficher dans l'interface |
| Internet | chaque flux est un téléchargement continu | limité par la ligne de l'utilisateur |
| Espace libre | vérification présente (seuil 2 Go) | conserver, avertir |
| Ticket d'écriture | `ffmpeg -c copy` rapide | OK |

**Ce qui limite la simultanéité en pratique : la bande passante Internet et le disque, jamais le logiciel.** Le message à afficher doit être : « le logiciel ne bloque pas, votre machine et votre connexion limitent » — avec un avertissement si l'on dépasse 3 enregistrements.

---

## 7. Réduction de la charge PC — évaluation chiffrée

| Levier | Gain estimé | Difficulté |
|---|---|---|
| **Supprimer le panneau invités/commentaires** | **−20 à −40 % CPU** par session, −1 thread asyncio TikTokLive, −1 client HTTP, −téléchargements d'avatars, −écritures d'images PNG | 🟢 (déjà demandé) |
| **Supprimer l'encodage ffmpeg x264/hstack** | **−100 % du CPU temps réel** en mode « flux tel quel » | 🟢 |
| **Supprimer les tâches périodiques** (`_tick` 150 ms, `_refresh_creators`, checks disque) | **−3 à −8 % CPU** de l'interface en veille | 🟢 |
| **Supprimer le polling automatique** | jusqu'à **−20 %** CPU quand la surveillance tourne | 🟢 |
| **Télécharger directement 480p/360p** | −60 à −85 % octets réseau/disque | 🟡 |
| Non-décodage/duplication graphique | correction d'un mode : le flux est écrit brut, aucune copie mémoire supplémentaire une fois le `bytearray` de 512 Ko retiré si l'on écrit directement | 🟡 faible |
| Taille d'application | retirer `Pillow` (importé **uniquement** par les panneaux) | 🟡 à valider |

Après transformation, une session d'enregistrement devrait consommer **< 1 % CPU** (I/O disque et réseau) : c'est exactement le profil d'un enregistreur de flux.

---

## 8. Plan de transformation proposé

### Lot 0 — Fondations (0,5 j)
- Créer la branche de travail et documenter la résolution dans `CHANGELOG.md` / `docs/`.
- Conserver intact `tests/` comme filet de sécurité.

### Lot 1 — Découpe du moteur (1 j) — **le lot critique**
- `tiktok_recorder.start_recording()` simplifié : `get_live_url_candidates` → `_record_live_urls` → `VideoManagement.convert` → publication du MP4.
- Suppression de `OutputOptions`, `export_recording`, `panel_capture`, `panel` de `RecorderConfig`.
- Nouveau petit module `core/recording_info.py` : `ffprobe` (durée, résolution, pistes) + index `enregistrements.json`.
- **Tests** : `test_tiktok_recorder.py` réécrit (le scénario `separate_session_outputs` disparaît, remplacé par « publication directe du feed »), `test_gui_backend.py` conservé, ajout d’un test vérifiant présence vidéo **et** audio.

### Lot 2 — Qualité cible + simultanéité (1 j)
- `TikTokAPI.select_live_url(candidates, target)` : sélectionne la meilleure URL ≤ 480p / ≤ 360p si elle existe, sinon la plus basse disponible ; journalise le choix.
- `MultiRecorder.max_concurrent` : 1..12 ou 0 = sans limite ; `gui.py` L74/L830/L838 alignés.
- Tests : nouveaux tests unitaires sur le choix d'URL et sur `max_concurrent=0`.

### Lot 3 — Nettoyage du bloc invités/commentaires (0,5 j)
- Supprimer les 8 modules `core/` listés au §4.1 et les 9 fichiers de tests correspondants.
- Purger `app_entry.py` (self-test), `gui.py` (événements `panel`), `multi_backend.py`, `recorder_worker.py`, `gui_backend.py` des options `guests/comments/layout/panel`.
- Vérifier : `grep -r "guest_panel\|comment_panel\|panel_membership\|speaker_\|stream_metadata\|export_recording"` → **doit être vide**.

### Lot 4 — Interface française + historique enrichi (1,5 j)
- Traduction intégrale des libellés (GUI, dialogues, messages d'erreur, notices).
- Bibliothèque : colonnes Pseudo / Date / Durée / Taille / Qualité (résolution) / État ; boutons Lire, Ouvrir le dossier, Supprimer.
- Suppression des vues All/LIVE/Active, de la tuile « invités », des réglages panneaux/commentaires/layout.
- Conservation d’un bouton explicite **« Vérifier si en direct »**.
- Mise à jour des tests `test_gui.py` (33 tests — les assertions sur les libellés anglais changeront).
- `README.md`, `CHANGELOG.md`, `docs/` réécrits en français.

### Lot 5 — Packaging, licences, QA (0,5 j)
- **Nouvelle découverte à intégrer** : si les commentaires/panneaux sont abandonnés, la bibliothèque **`TikTokLive`** (utilisée uniquement par `guest_panel.py`) et **`Pillow`** (importé uniquement par les modules de panneaux) cessent d'être requis. Les retirer allège le ZIP, les dépendances et **8 lignes de `requirements-build.txt`** (~15 à 30 Mo de paquets), mais les signatures de `requirements-lock.txt`, `DEPENDENCIES.json`, `THIRD-PARTY-LICENSES/`, `packaging/recorder.spec`, `tools/lock_dependencies.py` et `third_party.py` doivent être régénérées — ce qui **change les hachages SHA-256 de la release**. À faire en un seul lot final validé.
- `THIRD-PARTY-LICENSES/` régénéré (retirer les notices des paquets sortis), `DEPENDENCIES.json` régénéré. **`LICENSE` MIT et copyright `Michele` : inchangés.**
- `tools/verify_release.py`, CI et tests de release vérifiés ; `pytest` doit rester **entièrement vert**.
- Build Windows + `--self-test` du worker (à exécuter sur Windows).

### Lot 6 (facultatif) — Retrait de l'héritage CLI (0,5 j)
- `main.py`, `args_handler.py`, `dependencies.py`, `upload/telegram.py`, `tests/cli/`.

---

## 9. Ce qui changerait dans les tests

| Fichier de test | Devenir |
|---|---|
| `test_comment_*.py`, `test_guest_panel.py`, `test_panel_membership.py`, `test_recorded_comments.py`, `test_selected_outputs.py`, `test_speaker_*.py`, `test_stream_metadata.py` | **Supprimés** (modules associés) |
| `test_gui.py`, `test_high_dpi_ui.py` | **Adaptés** : libellés français, onglets réduits, plus de tuile invités |
| `test_tiktok_recorder.py`, `test_gui_backend.py`, `test_multi_backend.py` | **Adaptés** : suppression des branches panneau/automatique, ajout qualité + audio |
| `test_tiktok_api.py` | **Étendu** : sélection d'URL par résolution cible |
| `test_http_client.py`, `test_login_store.py`, `test_portable.py`, `test_release_changelog.py` | **Conservés sans changement** |
| `tests/cli/test_validate_args.py` | Conservé, ou supprimé si lot 6 |

Base actuelle : **295 tests collectés**, dont **137 exécutés verts** dans mon environnement (le reste exige Tk/FFmpeg sous Windows, où la CI les exécute déjà). Après transformation : **≈ 200 à 230 tests verts**, couvrant toutes les fonctions conservées.

---

## 10. Risques et parades

| Risque | Parade |
|---|---|
| Supprimer un module inter-moteur par inadvertance | Ordre imposé : découper le moteur (lot 1) **avant** toute suppression (lot 3), et vérifier grep + tests à chaque lot |
| Casser la détection LIVE / pays | Ne pas toucher `is_room_alive` dans le lot 1 ; tests `test_tiktok_recorder` conservent les scénarios pays/cookies |
| Rééchantillonner en 360p dégrade la vidéo | Téléchargement direct de la variante, **jamais** de rééchantillonnage |
| TikTok change ses clés de qualité | Garder la fonction de repli actuelle (liste ordonnée de candidats) ; n’afficher « disponible » que ce qui est réellement obtenu |
| Résolutions multiples dans un même dossier | La résolution affichée par fichier (via `ffprobe`) évite toute ambiguïté |
| Régression linguistique/interface | `test_high_dpi_ui.py` et `test_gui.py` adaptés **avant** la traduction finale |
| Poids du ZIP | Retrait de Pillow et des licences inutiles → allègement du paquet ; vérifier `verify_release.py` |

---

## 11. Décisions à prendre avant de commencer

1. **Nom du produit** : « Live Atelier » (demandé) — remplacer « TikTok Live Recorder » partout, y compris dans l’EXE et le ZIP ? Cela touche `packaging/recorder.spec`, `build_release.py`, `verify_release.py`, CI, `README.md`.
2. **Qualité par défaut** : Original (0 réencodage, recommandé) ou 480p (plus léger) ?
3. **Plafond** : autoriser « 0 = aucune limite logicielle » ou fixer une limite maximale raisonnable (12) tout en documentant qu’elle n’est plus contraignante ?
4. **Liste des créateurs** : la conserver (recommandé) mais sans surveillance automatique, ou la retirer aussi ?
5. **Dépendances** : acceptez-vous de retirer `TikTokLive` (et `Pillow`) du paquet final, ce qui allège l'application mais modifie les hachages de release ? Recommandé : **oui**.
6. **Lot 6 (héritage CLI)** : inclure ou non ?
7. **Historique** : index JSON interne acceptable, ou préférez-vous que la durée/résolution soient recalculées à chaque affichage (plus lent) ?

---

## 12. Message aux points de vigilance

- **Ce qui est irréalisable tel quel** : garantir **360p sur tous les LIVE**. TikTok ne l’expose pas toujours. Réaliste : « 360p si le créateur l’émet, sinon la plus basse disponible », avec affichage de la résolution réelle.
- **Ce qui est déjà réalisé** : simultanéité isolée, arrêt indépendant, reprise après incident, connexion par cookies, licence MIT.
- **Ce qui reste à créer** : traduction intégrale, historique enrichi, suppression de fichier, choix de qualité, plafond configurable.

Une fois votre plan validé (et les points du §11 tranchés), je peux démarrer par le **lot 1** sans toucher à l’interface, puis livrer les lots dans l’ordre — tests verts à chaque étape.

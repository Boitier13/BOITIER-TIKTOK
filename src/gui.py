"""Interface Windows de BOITIER TIKTOK LIVE."""

import json
import math
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from glass_ui import Button, Entry, PillSwitch, ChoicePills, build_shell, palette
from glass_ui import label as native_label
from glass_ui import CARD as CTK_CARD
from glass_ui import attach_log_menu, configure_if_changed, set_if_changed
import updater
from version import __version__

from core.recording_library import (RecordingIndex, format_duration, format_quality,
                                    format_size, scan_recordings)
from creator_monitor import CreatorHistory, CreatorStatusChecker
from gui_backend import parse_target
from multi_backend import MultiRecorder
from utils.browser_login import BrowserLoginError, read_browser_login
from utils.login_store import has_login, load_login_settings, read_cookie_export, save_login_settings
from app_paths import application_dir, data_dir, default_recordings_dir

ROOT_DIR = data_dir()
BG, CARD, FIELD, TEXT, MUTED, LINE, PINK, TEAL = (
    palette()[key] for key in ("BG", "CARD", "FIELD", "TEXT", "MUTED", "LINE", "ACCENT", "GREEN"))

QUALITY_LABELS = {"Originale": "original", "480p": "480p"}
QUALITY_NAMES = {value: key for key, value in QUALITY_LABELS.items()}
QUALITY_TEXT = {"original": "Originale", "480p": "480p"}


class RecorderApp:
    def __init__(self, root, root_dir=ROOT_DIR):
        self.root, self.root_dir = root, Path(root_dir)
        self.events = queue.Queue()
        # Résultats du fil de mise à jour : exécutés dans le fil graphique par
        # `_tick`, comme les événements des enregistrements.
        self.update_actions = queue.Queue()
        self.settings_path = self.root_dir / "gui-settings.json"
        self.state = "ready"
        self.closing = False
        self.recent_paths = {}
        self.library_records = []
        self.file_signature = None
        self.presence = {}
        self.last_storage_check = 0
        self._storage_pending = False
        self.last_scan = 0
        self._table_scale = None

        settings = self._load_settings()
        self.dark_mode = tk.BooleanVar(value=bool(settings.get("dark_mode", False)))
        self._set_palette()
        self.target = tk.StringVar(value="")
        self.output = tk.StringVar(value=settings.get("output") or str(default_recordings_dir()))
        self.quality = tk.StringVar(value=settings.get("quality", "480p")
                                    if settings.get("quality") in QUALITY_LABELS.values() else "480p")
        self.quality_display = tk.StringVar(value=QUALITY_NAMES[self.quality.get()])
        self.quality_text = tk.StringVar(value=QUALITY_TEXT[self.quality.get()])
        self.creator_query = tk.StringVar()
        self.online_only = tk.BooleanVar(value=False)
        self.creator_count = tk.StringVar()
        self.recording_query = tk.StringVar()
        self.recording_count = tk.StringVar()
        self.storage_text = tk.StringVar(value="Espace disque : vérification…")
        self.storage_free = None
        self.duration = tk.StringVar(value=str(settings.get("duration", 0)))
        self.crop_black_bars = tk.BooleanVar(value=bool(settings.get("crop_black_bars", False)))

        self.manager = MultiRecorder(self.root_dir, self.events.put)
        self.history = CreatorHistory(self.root_dir)
        self.checker = CreatorStatusChecker(self.root_dir, self.events.put)
        self.index = RecordingIndex(self.root_dir)
        self.selected_creator = tk.StringVar(value=self.history.creators[0] if self.history.creators else "")

        self.status_text = tk.StringVar(value="Prêt à enregistrer")
        self.elapsed_text = tk.StringVar(value="00:00:00")
        self.session_text = tk.StringVar(value="0 actif")
        self.notice = tk.StringVar(value="Saisissez un créateur, puis démarrez l'enregistrement.")
        self.login_text = tk.StringVar(value="Connexion TikTok : non configurée")
        self._refresh_login_status()
        self.version_text = tk.StringVar(value=__version__)
        self.update_manifest = None
        self.update_archive = None
        self.update_button = None
        self._update_step = -1

        root.title("BOITIER TIKTOK LIVE")
        scale = root._get_window_scaling() if hasattr(root, "_get_window_scaling") else 1
        width = min(1360, root.winfo_screenwidth() - 60)
        height = min(1000, root.winfo_screenheight() - 90)
        root.geometry(f"{width}x{height}")
        root.minsize(min(1100, width), min(680, height))
        root.configure(fg_color=BG) if isinstance(root, (ctk.CTk, ctk.CTkToplevel)) else root.configure(bg=BG)
        self._style()
        self._build()
        root.protocol("WM_DELETE_WINDOW", self._close)
        root.bind("<Control-Return>", lambda _: self.start())
        self._scan_recordings()
        self._refresh_creators()
        self._request_storage_check()
        message = updater.announce_success()
        if message:
            self._append_log(message)
        root.after(150, self._tick)
        # Première recherche différée : le démarrage ne doit pas attendre le réseau.
        root.after(12000, self._check_updates)


    # ------------------------------------------------------------ mises à jour
    UPDATES_INTERVAL_MS = 4 * 60 * 60 * 1000

    def _post(self, callback):
        """Dépose un résultat de fil de fond pour le fil graphique."""
        self.update_actions.put(callback)

    def _check_updates(self):
        if not updater.enabled():
            self._append_log("Mises à jour désactivées (version de développement).")
            return
        self._append_log(f"Recherche d'une mise à jour… version actuelle {updater.current_version()}.")
        self._update_step = -1
        threading.Thread(target=self._update_worker, daemon=True).start()
        self.root.after(self.UPDATES_INTERVAL_MS, self._check_updates)

    def _update_worker(self):
        """Comparaison, téléchargement et vérification : hors du fil graphique."""
        try:
            manifest = updater.fetch_manifest()
            if not manifest:
                self._post(lambda: self._append_log("Aucune mise à jour disponible."))
                return
            self._post(lambda: self._append_log(
                f"Mise à jour {manifest['version']} disponible. Téléchargement en arrière-plan…"))
            archive = updater.download(manifest, updater.updates_folder(),
                                       on_progress=self._update_progress)
        except Exception as exc:  # noqa: BLE001 - un échec réseau ne doit rien bloquer
            # La variable d'exception disparaît à la sortie du bloc : elle est
            # fixée comme valeur par défaut, sinon le rappel différé échouerait.
            self._post(lambda error=str(exc): self._append_log(f"Mise à jour : {error}"))
            return
        self._post(lambda: self._update_ready(manifest, archive))

    def _update_progress(self, fraction):
        step = int(fraction * 10)
        if step <= self._update_step:
            return
        self._update_step = step
        percent = int(fraction * 100)
        self._post(lambda: self._append_log(f"Téléchargement de la mise à jour… {percent} %"))

    def _update_ready(self, manifest, archive):
        self.update_manifest, self.update_archive = manifest, archive
        self.notice.set(f"Mise à jour {manifest['version']} prête. "
                        f"Cliquez sur « Installer la mise à jour ».")
        self._append_log(f"Mise à jour {manifest['version']} prête à installer.")
        if self.update_button is not None:
            self.update_button.configure(text=f"Installer la mise à jour {manifest['version']}")
            if not self.update_button.winfo_manager():
                self.update_button.pack(side="right", padx=(0, 8))

    def _install_update(self):
        manifest = self.update_manifest
        if not manifest or not self.update_archive:
            return
        if self.manager.is_running or self.closing:
            self.notice.set("Terminez les enregistrements avant d'installer la mise à jour.")
            return
        if not messagebox.askyesno(
                "Installer la mise à jour",
                f"L'application va se fermer, s'installer en version {manifest['version']} "
                "puis redémarrer.\n\n"
                "Vos enregistrements, réglages et données sont conservés.\n\n"
                "Continuer ?", parent=self.root):
            return
        self._append_log("Installation de la mise à jour…")
        try:
            updater.launch_helper(self.update_archive)
        except (updater.UpdateError, OSError) as exc:
            self.notice.set(str(exc))
            self._append_log(f"Mise à jour impossible : {exc}")
            return
        self.checker.stop()
        self.root.destroy()

    # ------------------------------------------------------------- préférences
    def _load_settings(self):
        try:
            value = json.loads(self.settings_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_settings(self):
        value = dict(output=self.output.get(), quality=self.quality.get(),
                     duration=int(self.duration.get() or 0), dark_mode=self.dark_mode.get(),
                     crop_black_bars=bool(self.crop_black_bars.get()))
        try:
            temporary = self.settings_path.with_suffix(".json.tmp")
            temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
            temporary.replace(self.settings_path)
        except OSError:
            pass

    def _set_palette(self):
        global BG, CARD, FIELD, TEXT, MUTED, LINE, PINK, TEAL
        self.colors = palette(self.dark_mode.get())
        BG, CARD, FIELD, TEXT, MUTED, LINE, PINK, TEAL = (
            self.colors[key] for key in ("BG", "CARD", "FIELD", "TEXT", "MUTED", "LINE", "ACCENT", "GREEN"))
        ctk.set_appearance_mode("dark" if self.dark_mode.get() else "light")

    def _toggle_dark_mode(self):
        self._set_palette()
        self.root.configure(fg_color=BG) if isinstance(self.root, (ctk.CTk, ctk.CTkToplevel)) else self.root.configure(bg=BG)
        self._style()
        self.log.configure(bg=FIELD, fg=MUTED, insertbackground=TEXT)
        self._apply_creator_colors()
        self._set_controls()
        self._apply_storage_color()
        self._save_settings()

    def _apply_creator_colors(self):
        self.creators.tag_configure("live", foreground=TEAL)
        self.creators.tag_configure("recording", foreground=PINK)
        self.creators.tag_configure("error", foreground=self.colors["ERROR"])

    def _style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        scale = self.root._get_window_scaling() if hasattr(self.root, "_get_window_scaling") else 1
        self.root.tk.call("tk", "scaling", scale * 96 / 72)
        self.root.option_add("*Font", "{Segoe UI} 11")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=CARD, foreground=TEXT)
        style.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=("Segoe UI", 10))
        style.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, padding=9,
                        bordercolor=LINE, insertcolor=TEXT)
        style.configure("TSpinbox", fieldbackground=FIELD, background=LINE, foreground=TEXT,
                        arrowcolor=MUTED, bordercolor=LINE, insertcolor=TEXT)
        style.configure("TCombobox", fieldbackground=FIELD, background=LINE, foreground=TEXT,
                        padding=8, arrowcolor=MUTED)
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        style.configure("TCheckbutton", background=CARD, foreground=TEXT, padding=6)
        style.map("TCheckbutton", background=[("active", CARD)])
        style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT,
                        rowheight=round(42 * scale), borderwidth=0, bordercolor=LINE,
                        lightcolor=LINE, darkcolor=LINE, font=("Segoe UI", -round(13 * scale)))
        style.configure("Vertical.TScrollbar", background=LINE, troughcolor=FIELD,
                        bordercolor=CARD, arrowcolor=MUTED, lightcolor=LINE, darkcolor=LINE)
        style.map("Vertical.TScrollbar", background=[("active", self.colors["HOVER"])])
        style.configure("Treeview.Heading", background=CARD, foreground=MUTED, padding=10,
                        font=("Segoe UI", -round(11 * scale), "bold"), relief="flat")
        style.map("Treeview.Heading", background=[("active", self.colors["HOVER"]), ("pressed", self.colors["HOVER"])],
                  foreground=[("active", TEXT)])
        style.map("Treeview", background=[("selected", self.colors["SELECTED"])],
                  foreground=[("selected", self.colors["SELECTED_TEXT"])])

    # ------------------------------------------------------------------ mise en page
    def _build(self):
        self.tabs = build_shell(self)
        creators = ttk.Frame(self.tabs.content, style="Card.TFrame", padding=8)
        recordings = ttk.Frame(self.tabs.content, style="Card.TFrame", padding=8)
        activity = ttk.Frame(self.tabs.content, style="Card.TFrame", padding=8)
        self.tabs.add(creators, text="Créateurs")
        self.tabs.add(recordings, text="Enregistrements")
        self.tabs.add(activity, text="Journal")

        ttk.Label(creators, text="Ajoutez un pseudo ou un lien LIVE, puis vérifiez s'il est en direct.",
                  style="Muted.TLabel", wraplength=700).pack(anchor="w", pady=(0, 12))
        creator_filters = ctk.CTkFrame(creators, fg_color=CTK_CARD, corner_radius=0)
        creator_filters.pack(fill="x", pady=(0, 6))
        creator_filters.columnconfigure(0, weight=1)
        native_label(creator_filters, "Rechercher un créateur", size=11, muted=True).grid(
            row=0, column=0, sticky="w", pady=(0, 4))
        self.creator_search_entry = Entry(creator_filters, textvariable=self.creator_query,
            placeholder_text="Rechercher un créateur")
        self.creator_search_entry.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.online_switch = PillSwitch(creator_filters, text="En direct uniquement",
            variable=self.online_only)
        self.online_switch.grid(row=1, column=1, sticky="e")
        ttk.Label(creators, textvariable=self.creator_count, style="Muted.TLabel").pack(
            anchor="w", pady=(0, 8))

        creator_table = ttk.Frame(creators, style="Card.TFrame")
        creator_table.pack(fill="both", expand=True)
        self.creators = ttk.Treeview(creator_table,
            columns=("creator", "live", "recording", "elapsed"), show="headings",
            selectmode="extended", height=8)
        for name, label, width in (("creator", "CRÉATEUR", 240), ("live", "STATUT LIVE", 140),
                                   ("recording", "ENREGISTREMENT", 150), ("elapsed", "DURÉE", 110)):
            self.creators.heading(name, text=label,
                command=lambda column=name: self._sort_creators(column))
            scale = self.root._get_window_scaling() if hasattr(self.root, "_get_window_scaling") else 1
            self.creators.column(name, width=round(width * scale), minwidth=round(80 * scale),
                                 stretch=name == "creator")
        self.creator_sort_column, self.creator_sort_reverse = None, False
        self._apply_creator_colors()
        scrollbar = ttk.Scrollbar(creator_table, orient="vertical", command=self.creators.yview)
        scrollbar.pack(side="right", fill="y")
        self.creators.configure(yscrollcommand=scrollbar.set)
        self.creators.pack(side="left", fill="both", expand=True)
        self.creators.bind("<<TreeviewSelect>>", self._select_creator)
        # Clic droit : agir sur le créateur visé sans changer la sélection multiple.
        for sequence in ("<Button-3>", "<Control-Button-1>"):
            self.creators.bind(sequence, self._creator_menu)

        creator_actions = ttk.Frame(creators, style="Card.TFrame")
        creator_actions.pack(side="bottom", before=creator_table, fill="x", pady=(12, 0))
        Button(creator_actions, text="Enregistrer la sélection", style="Start.TButton",
               command=self._record_selected).pack(side="left")
        Button(creator_actions, text="Arrêter la sélection",
               command=self._stop_selected).pack(side="left", padx=(8, 0))
        Button(creator_actions, text="Vérifier si en direct",
               command=self._check_now).pack(side="left", padx=(8, 0))
        Button(creator_actions, text="Retirer", command=self._remove_selected).pack(side="right")

        toolbar = ttk.Frame(recordings, style="Card.TFrame")
        toolbar.pack(fill="x", pady=(0, 12))
        ttk.Label(toolbar, text="Historique des enregistrements",
                  font=("Segoe UI", 13, "bold")).pack(side="left")
        Button(toolbar, text="Actualiser", command=self._scan_recordings).pack(side="right")
        Button(toolbar, text="Ouvrir le dossier", command=self._open_folder).pack(
            side="right", padx=(0, 8))
        library_search = ctk.CTkFrame(recordings, fg_color=CTK_CARD, corner_radius=0)
        library_search.pack(fill="x", pady=(0, 8))
        native_label(library_search, "Rechercher un enregistrement", size=11,
                     muted=True).pack(anchor="w", pady=(0, 4))
        self.recording_search_entry = Entry(library_search, textvariable=self.recording_query,
            placeholder_text="Rechercher un enregistrement")
        self.recording_search_entry.pack(fill="x")
        ttk.Label(recordings, textvariable=self.recording_count,
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 8))

        library_table = ttk.Frame(recordings, style="Card.TFrame")
        library_table.pack(fill="both", expand=True)
        columns = (("creator", "CRÉATEUR", 150), ("date", "DATE", 150),
                   ("duration", "DURÉE", 90), ("size", "TAILLE", 90),
                   ("quality", "QUALITÉ", 130), ("state", "ÉTAT", 110))
        self.files = ttk.Treeview(library_table, columns=[c[0] for c in columns],
                                  show="headings", selectmode="browse")
        for name, label, width in columns:
            self.files.heading(name, text=label)
            anchor = "e" if name in ("size",) else "w"
            self.files.column(name, width=width, minwidth=70,
                              stretch=name in ("creator", "date"), anchor=anchor)
        file_scroll = ttk.Scrollbar(library_table, orient="vertical", command=self.files.yview)
        file_scroll.pack(side="right", fill="y")
        self.files.configure(yscrollcommand=file_scroll.set)
        self.files.pack(side="left", fill="both", expand=True)
        self.files.bind("<Double-1>", lambda _: self._play_selected())
        self.files.bind("<Return>", lambda _: self._play_selected())

        file_actions = ttk.Frame(recordings, style="Card.TFrame")
        file_actions.pack(fill="x", pady=(12, 0))
        Button(file_actions, text="Lire la vidéo", command=self._play_selected).pack(side="left")
        Button(file_actions, text="Ouvrir le dossier",
               command=self._reveal_selected).pack(side="left", padx=(8, 0))
        Button(file_actions, text="Supprimer", style="Stop.TButton",
               command=self._delete_selected).pack(side="right")

        self.log = tk.Text(activity, bg=FIELD, fg=MUTED, insertbackground=TEXT, relief="flat",
                           wrap="word", padx=12, pady=12, font=("Consolas", 10), state="disabled")
        self.log.pack(fill="both", expand=True)
        attach_log_menu(self.log)
        ttk.Label(activity, text="Journaux techniques complets : dossier data (fichier .log).",
                  style="Muted.TLabel").pack(anchor="w", pady=(8, 0))

        self.creator_query.trace_add("write", lambda *_: self._refresh_creators())
        self.recording_query.trace_add("write", lambda *_: self._render_recordings())
        self.output.trace_add("write", lambda *_: self._request_storage_check(force=True))
        self.creator_search_entry.bind("<Escape>", lambda _: self.creator_query.set(""))
        self.recording_search_entry.bind("<Escape>", lambda _: self.recording_query.set(""))

    # ------------------------------------------------------------------ actions
    def start(self):
        try:
            self._start_creator(self.target.get().strip())
        except (ValueError, OSError, RuntimeError) as exc:
            self.notice.set(str(exc))
            messagebox.showerror("Enregistrement impossible", str(exc), parent=self.root)

    def _start_creator(self, target):
        if self.closing:
            return
        try:
            duration = int(self.duration.get() or 0)
        except ValueError:
            raise ValueError("La durée maximale doit être un nombre entier positif.") from None
        if duration < 0:
            raise ValueError("La durée maximale doit être 0 ou plus.")
        creator = self.history.add(target)
        options = dict(target=creator, output=self.output.get().strip(), duration=duration,
                       quality=self.quality.get(),
                       crop_black_bars=bool(self.crop_black_bars.get()))
        if not options["output"]:
            raise ValueError("Choisissez un dossier pour les enregistrements.")
        self.manager.start(**options)
        self.selected_creator.set(creator)
        self.notice.set(f"@{creator} : enregistrement lancé.")
        self._save_settings()
        self._refresh_creators()
        self._set_controls()

    def stop(self):
        self.manager.stop_all()
        self.notice.set("Arrêt des enregistrements. Gardez la fenêtre ouverte pendant la sauvegarde.")
        self._set_controls()

    def _add_creator(self):
        try:
            creator = self.history.add(self.target.get())
        except (ValueError, OSError) as exc:
            messagebox.showerror("Ajout impossible", str(exc), parent=self.root)
            return
        self.selected_creator.set(creator)
        self._refresh_creators()
        self.creators.selection_set(creator)
        self.notice.set(f"@{creator} ajouté à votre liste.")
        self._check_creators([creator])

    def _record_selected(self):
        selected = self.creators.selection()
        if not selected:
            self.notice.set("Sélectionnez d'abord un ou plusieurs créateurs.")
            return
        errors = []
        for creator in selected:
            try:
                self._start_creator(creator)
            except (ValueError, OSError, RuntimeError) as exc:
                errors.append(str(exc))
        if errors:
            self.notice.set(errors[0])

    def _creator_menu(self, event):
        """Menu clic droit sur un créateur : arrêter, enregistrer, vérifier, retirer."""
        row = self.creators.identify_row(event.y) if event is not None else ""
        if row:
            # Le clic droit cible cette ligne sans détruire une sélection existante.
            self.creators.selection_set(row)
            self.selected_creator.set(row)
        creator = row or next(iter(self.creators.selection()), "")
        if not creator:
            return "break"
        session = next((s for s in self.manager.snapshot() if s["creator"] == creator), {})
        state = session.get("state")
        running = state not in (None, "finished", "error")
        busy = state in ("connecting", "recording", "finalizing", "stopping")

        menu = tk.Menu(self.creators, tearoff=False)
        menu.add_command(label=f"Arrêter l'enregistrement de @{creator}",
                         command=lambda: self._stop_one(creator),
                         state="normal" if running else "disabled")
        menu.add_command(label=f"Enregistrer @{creator} maintenant",
                         command=lambda: self._record_one(creator),
                         state="normal" if not running else "disabled")
        menu.add_separator()
        menu.add_command(label="Vérifier s'il est en direct",
                         command=lambda: self._check_creators([creator]))
        menu.add_command(label="Retirer de la liste",
                         command=self._remove_selected,
                         state="disabled" if busy else "normal")
        try:
            menu.tk_popup(event.x_root, event.y_root)
        except tk.TclError:
            pass
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass
        return "break"

    def _stop_one(self, creator):
        if self.manager.stop(creator):
            self.notice.set(f"Arrêt de @{creator}. Gardez la fenêtre ouverte pendant la sauvegarde.")
        else:
            self.notice.set(f"@{creator} n'est pas en cours d'enregistrement.")
        self._refresh_creators()
        self._set_controls()

    def _record_one(self, creator):
        try:
            self._start_creator(creator)
        except (ValueError, OSError, RuntimeError) as exc:
            self.notice.set(str(exc))

    def _stop_selected(self):
        for creator in self.creators.selection():
            self.manager.stop(creator)
        self._refresh_creators()
        self._set_controls()

    def _remove_selected(self):
        busy = {s["creator"] for s in self.manager.snapshot()
                if s["state"] not in ("finished", "error")}
        for creator in self.creators.selection():
            if creator in busy:
                self.notice.set(f"Arrêtez @{creator} avant de le retirer de la liste.")
                continue
            try:
                self.history.remove(creator)
            except (OSError, ValueError):
                self.notice.set("La liste des créateurs n'a pas pu être enregistrée.")
                continue
            self.presence.pop(creator, None)
        if self.selected_creator.get() not in self.history.creators:
            self.selected_creator.set(self.history.creators[0] if self.history.creators else "")
        self._refresh_creators()

    def _check_now(self):
        creators = list(self.history.creators)
        if not creators:
            self.notice.set("Ajoutez d'abord un créateur à votre liste.")
            return
        self._check_creators(creators)
        self.notice.set("Vérification du statut LIVE en cours…")

    def _check_creators(self, creators):
        try:
            self.checker.check(creators)
        except Exception as exc:  # noqa: BLE001 - affichage seulement
            self.notice.set(str(exc))

    def _select_creator(self, _event=None):
        selected = self.creators.selection()
        if selected:
            self.selected_creator.set(selected[0])
            self.target.set(selected[0])

    def _set_quality(self, value):
        self.quality.set(QUALITY_LABELS.get(value, "480p"))
        set_if_changed(self.quality_text, QUALITY_TEXT[self.quality.get()])
        self._save_settings()

    @staticmethod
    def _elapsed(started_at, ended_at=None):
        if started_at is None:
            return "—"
        seconds = max(0, int((ended_at if ended_at is not None else time.monotonic()) - started_at))
        return f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"

    # ------------------------------------------------------------------ créateurs
    def _refresh_creators(self):
        sessions = {s["creator"]: s for s in self.manager.snapshot()}
        all_names = self.history.creators
        query = self.creator_query.get().strip().lstrip("@").casefold()
        now = time.time()
        online_only = getattr(self, "online_only", None)
        live = {name for name in all_names
                if self.presence.get(name, {}).get("live") is True
                and now - (self.presence[name].get("checked_at") or 0) <= 300}
        names = [name for name in all_names if query in name.casefold()
                 and (not online_only or not online_only.get() or name in live)]
        if self.creator_sort_column:
            def sort_key(name):
                row, presence = sessions.get(name, {}), self.presence.get(name, {})
                column = self.creator_sort_column
                if column == "live":
                    rank = {"live": 0, "checking": 1, "offline": 2, "error": 3}
                    return (rank.get(presence.get("state"), 4), name.casefold())
                if column == "recording":
                    return (row.get("state", ""), name.casefold())
                if column == "elapsed":
                    started = row.get("started_at")
                    elapsed = (max(0, (row.get("ended_at") or time.monotonic()) - started)
                               if started is not None else -1)
                    return (elapsed, name.casefold())
                return name.casefold()
            names.sort(key=sort_key, reverse=self.creator_sort_reverse)
        active = sum(1 for s in sessions.values() if s.get("state") == "recording")
        set_if_changed(self.creator_count,
                       f"{len(names)} créateur(s) affiché(s) · {len(live)} en direct · {active} en cours")
        for creator in set(self.creators.get_children()) - set(names):
            self.creators.delete(creator)
        live_labels = dict(live="EN DIRECT", offline="Hors ligne", error="Échec", checking="Vérification…")
        recording_labels = dict(connecting="Connexion", recording="Enregistrement",
                                finalizing="Sauvegarde", finished="Terminé",
                                error="À vérifier", stopping="Arrêt")
        for position, creator in enumerate(names):
            presence = self.presence.get(creator, {})
            session = sessions.get(creator, {})
            state = session.get("state")
            recording = recording_labels.get(state, "—")
            if state == "finalizing" and session.get("progress") is not None:
                recording = f"Sauvegarde {session['progress']:.0%}"
            values = ("@" + creator, live_labels.get(presence.get("state"), "Non vérifié"),
                      recording, self._elapsed(session.get("started_at"), session.get("ended_at")))
            tag = ""
            if state == "recording":
                tag = "recording"
            elif values[1] == "EN DIRECT":
                tag = "live"
            elif presence.get("state") == "error":
                tag = "error"
            if self.creators.exists(creator):
                if tuple(self.creators.item(creator, "values")) != values:
                    self.creators.item(creator, values=values, tags=(tag,))
            else:
                self.creators.insert("", "end", iid=creator, values=values, tags=(tag,))
            self.creators.move(creator, "", position)

        selected = sessions.get(self.selected_creator.get(), {})
        set_if_changed(self.elapsed_text,
                       self._elapsed(selected.get("started_at"), selected.get("ended_at")))

    def _sort_creators(self, column):
        if self.creator_sort_column == column:
            self.creator_sort_reverse = not self.creator_sort_reverse
        else:
            self.creator_sort_column = column
            self.creator_sort_reverse = False
        headings = dict(creator="CRÉATEUR", live="STATUT LIVE",
                        recording="ENREGISTREMENT", elapsed="DURÉE")
        for key, title in headings.items():
            suffix = ((" ▼" if self.creator_sort_reverse else " ▲")
                      if key == column else "")
            self.creators.heading(key, text=title + suffix)
        self._refresh_creators()

    # ------------------------------------------------------------------ événements
    def _event(self, event):
        kind = event.get("type")
        creator = event.get("creator")
        if kind == "storage":
            self._storage_pending = False
            if event.get("folder") != self.output.get():
                self.last_storage_check = 0
                return
            self.storage_free = event.get("free")
            if self.storage_free is None:
                self.storage_text.set("Espace disque : indisponible")
            else:
                amount = self.storage_free / (1024 ** 3)
                self.storage_text.set(("Espace disque faible · " if amount < 2 else "Espace disque · ")
                                      + f"{amount:.1f} Go libres")
            self._apply_storage_color()
            return
        if kind == "presence":
            if creator in self.history.creators:
                if event.get("state") == "checking":
                    previous = self.presence.get(creator, {})
                    event = dict(event, live=previous.get("live"),
                                 checked_at=previous.get("checked_at", event.get("checked_at")))
                self.presence[creator] = event
                self._refresh_creators()
            return
        if kind == "log":
            self._append_log((f"@{creator} · " if creator else "") + event.get("message", ""))
        elif kind == "state":
            self.state = event.get("state", "ready")
            message = event.get("message", "")
            if message:
                labelled = (f"@{creator} · " if creator else "") + message
                self.notice.set(labelled[:140])
                if "progress" not in event:
                    self._append_log(labelled)
            if self.state == "error":
                self.status_text.set("À vérifier")
                if any(text in message.lower() for text in ("login", "connexion", "cookie")):
                    self.status_text.set("Connexion requise")
                    # La cause exacte est conservée : un conseil générique qui
                    # remplace le message d'origine empêche tout diagnostic.
                    self.notice.set(
                        (f"{message} Cliquez sur « Connexion TikTok », puis sur "
                         "« Connexion automatique ».")[:200])
            if self.state in ("finished", "error"):
                self._scan_recordings()
            self._set_controls()

    def _set_controls(self):
        busy = self.manager.is_running
        for widget in self.inputs:
            configure_if_changed(widget, state="disabled" if self.closing else "normal")
        configure_if_changed(self.login_button,
            state="disabled" if self.manager.is_running or self.closing else "normal")
        configure_if_changed(self.start_button, state="disabled" if self.closing else "normal")
        configure_if_changed(self.stop_button,
            state="normal" if busy and not self.closing else "disabled")
        sessions = self.manager.snapshot()
        self._update_saving_progress(sessions)
        active = sum(s["state"] == "recording" for s in sessions)
        if active:
            strength = (1 + math.sin(time.monotonic() * 2 * math.pi)) / 2
            red = tuple(round(low + (high - low) * strength)
                        for low, high in zip((150, 35, 50), (255, 75, 90)))
            dot_color = "#%02x%02x%02x" % red
        else:
            dot_color = MUTED
        configure_if_changed(self.recording_dot, text_color=dot_color)
        active_count = self.manager.active_count
        set_if_changed(self.session_text,
                       f"{active_count} actif" if active_count in (0, 1)
                       else f"{active_count} actifs")
        if active:
            set_if_changed(self.status_text, f"{active} enregistrement")
        elif self.manager.is_running:
            set_if_changed(self.status_text,
                           "Sauvegarde" if any(s["state"] == "finalizing" for s in sessions)
                           else "Connexion")
        elif self.state == "error":
            # Après une erreur, le badge reste « À vérifier » ou « Connexion
            # requise » : seul un nouvel événement de session doit le changer.
            current = self.status_text.get()
            if current not in ("À vérifier", "Connexion requise"):
                set_if_changed(self.status_text, "Prêt à enregistrer")
        else:
            set_if_changed(self.status_text, "Prêt à enregistrer")
        configure_if_changed(self.badge,
                             fg_color=("#e6eaff", "#27375a") if active else ("#def2eb", "#18382f"),
                             text_color=PINK if active else TEAL)

    def _update_saving_progress(self, sessions):
        saving = [s for s in sessions if s["state"] in ("stopping", "finalizing")]
        if not saving and not (self.closing and self.manager.is_running):
            self.saving_bar.stop()
            self.saving_bar_mode = None
            self._saving_fraction = None
            self.saving_panel.pack_forget()
            return
        if not self.saving_panel.winfo_manager():
            self.saving_panel.pack(fill="x", pady=(0, 12), before=self.saving_body)
        session = saving[0] if saving else {}
        fraction = session.get("progress") if session.get("state") == "finalizing" else None
        if fraction is not None:
            # Une jauge ne recule jamais : une valeur inférieure à l'affichée est
            # ignorée (rapports FFmpeg arrivés dans le désordre, par exemple).
            # ``or 0.0`` : après une étape sans mesure, _saving_fraction vaut
            # None et ne peut pas être comparé à un nombre.
            previous = getattr(self, "_saving_fraction", None) or 0.0
            fraction = min(1.0, max(fraction, previous))
            self._saving_fraction = fraction
        # Étape sans mesure (conversion) : on garde la dernière valeur connue
        # pour que le retour du cadrage ne fasse jamais reculer la barre.
        stage = session.get("message") or "Arrêt de la capture…"
        creator = f"@{session['creator']} · " if session.get("creator") else ""
        heading = "Sauvegarde avant fermeture" if self.closing else "Sauvegarde de la vidéo"
        if len(saving) > 1:
            heading = f"Sauvegarde de {len(saving)} vidéos" + (" avant fermeture" if self.closing else "")
        text = f"{heading} · {creator}{stage}"
        if fraction is not None:
            text += f" · {fraction:.0%}"
        configure_if_changed(self.saving_label, text=text)
        mode = "indeterminate" if fraction is None else "determinate"
        if self.saving_bar_mode != mode:
            self.saving_bar.stop()
            self.saving_bar.configure(mode=mode)
            self.saving_bar_mode = mode
            if mode == "indeterminate":
                self.saving_bar.start()
        if fraction is not None:
            self.saving_bar.set(fraction)

    def _append_log(self, text):
        if not text:
            return
        self.log.configure(state="normal")
        self.log.insert("end", f"{datetime.now():%H:%M:%S}  {text}\n")
        if int(self.log.index("end-1c").split(".")[0]) > 700:
            self.log.delete("1.0", "100.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _tick(self):
        self.manager.poll()
        try:
            for _ in range(200):
                self._event(self.events.get_nowait())
        except queue.Empty:
            pass
        try:
            for _ in range(32):
                callback = self.update_actions.get_nowait()
                try:
                    callback()
                except (tk.TclError, RuntimeError):
                    pass  # fenêtre déjà fermée : plus rien à afficher
        except queue.Empty:
            pass
        self._refresh_creators()
        self._request_storage_check()
        scale = self.root._get_window_scaling() if hasattr(self.root, "_get_window_scaling") else 1
        if scale != self._table_scale:
            self._table_scale = scale
            self._style()
        self._set_controls()
        if not self.manager.is_running and self.closing:
            errors = [s for s in self.manager.snapshot() if s["state"] == "error"]
            if errors:
                self.closing = False
                self.notice.set("Certains enregistrements demandent votre attention. Voir le Journal.")
                self._set_controls()
                messagebox.showerror("Enregistrement à vérifier", errors[0].get("message") or
                    "La sauvegarde a échoué. Consultez le Journal pour le dossier de récupération.",
                    parent=self.root)
            else:
                self.root.destroy()
                return
        if time.monotonic() - self.last_scan > 10:
            self._scan_recordings()
        self.root.after(200, self._tick)

    # ------------------------------------------------------------------ dossiers
    def _browse(self):
        path = filedialog.askdirectory(initialdir=self.output.get(), parent=self.root)
        if path:
            self.output.set(path)
            self._scan_recordings()

    def _refresh_login_status(self):
        try:
            configured = has_login(load_login_settings(self.root_dir))
            self.login_text.set("Connexion TikTok : enregistrée" if configured
                                else "Connexion TikTok : non configurée")
        except (OSError, ValueError):
            self.login_text.set("Connexion TikTok : à réimporter")

    def _import_login(self, path):
        if self.manager.is_running:
            raise RuntimeError("Terminez l'enregistrement en cours avant de changer la connexion TikTok.")
        cookies = read_cookie_export(path)
        save_login_settings(self.root_dir, cookies)
        self._refresh_login_status()
        self.notice.set("Connexion TikTok enregistrée. Démarrez un enregistrement pour vérifier l'accès.")

    def _auto_login(self):
        """Lit la session TikTok déjà présente dans Edge, sans manipulation."""
        if self.manager.is_running:
            self.notice.set("Terminez l'enregistrement en cours avant de changer la connexion TikTok.")
            return False
        try:
            cookies, browser = read_browser_login()
        except BrowserLoginError as exc:
            self.notice.set(str(exc)[:220])
            self._append_log(f"Connexion automatique : {exc}")
            return False
        try:
            save_login_settings(self.root_dir, cookies)
        except (OSError, ValueError) as exc:
            self.notice.set(f"Connexion TikTok non enregistrée : {exc}")
            return False
        self._refresh_login_status()
        self.notice.set(f"Connexion TikTok récupérée depuis {browser}. "
                        f"Vous pouvez enregistrer.")
        self._append_log(f"Connexion TikTok récupérée depuis {browser}.")
        return True

    def _login(self):
        if self.manager.is_running:
            return
        dialog = ctk.CTkToplevel(self.root)
        dialog.title("Connexion TikTok")
        dialog.configure(fg_color=CARD)
        dialog.transient(self.root)
        dialog.resizable(False, False)
        box = ttk.Frame(dialog, style="Card.TFrame", padding=24)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text="Utiliser votre connexion TikTok d'Edge",
                  font=("Segoe UI", 15, "bold")).pack(anchor="w")
        ttk.Label(box, textvariable=self.login_text, style="Muted.TLabel").pack(anchor="w", pady=(7, 14))

        def automatic():
            if self._auto_login():
                dialog.destroy()

        Button(box, text="Connexion automatique", style="Start.TButton",
               command=automatic).pack(anchor="w", pady=(0, 6))
        ttk.Label(box, text=(
            "L'application lit la session TikTok déjà ouverte dans Edge. "
            "Aucune extension à installer, aucun fichier à manipuler.\n"
            "Si Edge est ouvert, fermez-le d'abord : il verrouille ses cookies."),
            style="Muted.TLabel", wraplength=650).pack(anchor="w", pady=(0, 16))

        ttk.Label(box, text="Ou, à la main, en important un export de cookies :",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        instructions = (
            "1. Dans Edge, ouvrez edge://extensions et activez le mode développeur.\n"
            "2. Choisissez « Charger l'extension non empaquetée » et sélectionnez le dossier ci-dessous.\n"
            "3. Connectez-vous à TikTok dans Edge et ouvrez le LIVE du créateur.\n"
            "4. Cliquez sur l'extension TikTok Login Exporter, puis Export TikTok login.\n"
            "5. Importez le fichier JSON téléchargé ici, puis démarrez l'enregistrement."
        )
        ttk.Label(box, text=instructions, justify="left", wraplength=650).pack(anchor="w", pady=(0, 12))
        actions = ttk.Frame(box, style="Card.TFrame")
        actions.pack(fill="x", pady=(0, 12))

        def open_folder():
            try:
                os.startfile(str(application_dir() / "browser-extension" / "tiktok-cookie-exporter"))
            except OSError:
                messagebox.showerror("Dossier de l'exportateur indisponible",
                                     "Réinstallez le dossier tiktok-cookie-exporter.", parent=dialog)

        def open_live():
            try:
                username, _ = parse_target(self.target.get())
                url = f"https://www.tiktok.com/@{username}/live"
            except ValueError:
                url = "https://www.tiktok.com/"
            webbrowser.open(url)

        Button(actions, text="Ouvrir le dossier de l'exportateur", command=open_folder).pack(side="left")
        Button(actions, text="Ouvrir le LIVE dans le navigateur", command=open_live).pack(
            side="left", padx=(10, 0))

        def import_file():
            path = filedialog.askopenfilename(parent=dialog, title="Importer les cookies TikTok",
                                              filetypes=(("Fichier de cookies JSON", "*.json"),))
            if not path:
                return
            try:
                self._import_login(path)
            except (OSError, ValueError, RuntimeError):
                messagebox.showerror("Import impossible",
                    "Choisissez un fichier JSON récent exporté depuis Chrome.\n"
                    "Connectez-vous à TikTok avant l'export.", parent=dialog)
                return
            dialog.destroy()

        Button(box, text="Importer les cookies…", style="Start.TButton",
               command=import_file).pack(anchor="w", pady=(4, 12))
        ttk.Label(box, text="Le fichier contient votre connexion TikTok : gardez-le privé.\n"
                  "Les cookies sont enregistrés sur ce PC et envoyés uniquement à TikTok en HTTPS.\n"
                  "Importer une connexion ne garantit pas l'accès ; le prochain enregistrement le vérifie.",
                  style="Muted.TLabel", wraplength=650).pack(anchor="w", pady=(0, 4))
        Button(box, text="Fermer", command=dialog.destroy).pack(anchor="e", pady=(12, 0))
        dialog.grab_set()

    def _options(self):
        dialog = ctk.CTkToplevel(self.root)
        dialog.title("Réglages")
        dialog.configure(fg_color=CARD)
        dialog.transient(self.root)
        dialog.resizable(False, False)
        box = ttk.Frame(dialog, style="Card.TFrame", padding=24)
        box.pack(fill="both", expand=True)
        folder = tk.StringVar(value=self.output.get())
        quality = tk.StringVar(value=QUALITY_NAMES[self.quality.get()])
        ttk.Label(box, text="Enregistrer les vidéos dans",
                  font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Entry(box, textvariable=folder, width=56).pack(fill="x", pady=(8, 8))

        def browse():
            selected = filedialog.askdirectory(initialdir=folder.get(), parent=dialog)
            if selected:
                folder.set(selected)

        Button(box, text="Choisir un dossier", command=browse).pack(anchor="e", pady=(0, 20))
        ttk.Label(box, text="Qualité vidéo", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ChoicePills(box, values=["Originale", "480p"], variable=quality,
                    height=36, font=("Segoe UI", 12)).pack(fill="x", pady=(8, 5))
        ttk.Label(box, text="La qualité 480p réduit fortement les données utilisées et l'espace disque.\n"
                            "Si une qualité n'est pas disponible, la qualité inférieure est utilisée.",
                  style="Muted.TLabel", justify="left").pack(anchor="w", pady=(0, 18))
        ttk.Label(box, text="Enregistrements simultanés",
                  font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(box, text="Aucune limite n'est imposée par le logiciel : chaque créateur enregistré\n"
                            "utilise son propre processus indépendant.",
                  style="Muted.TLabel", justify="left").pack(anchor="w", pady=(5, 18))

        def save():
            if not folder.get().strip():
                messagebox.showerror("Vérifier les réglages",
                                     "Choisissez un dossier pour les enregistrements.", parent=dialog)
                return
            self.output.set(folder.get().strip())
            self._set_quality(quality.get())
            self._save_settings()
            self._scan_recordings()
            dialog.destroy()

        Button(box, text="Enregistrer les réglages", style="Start.TButton",
               command=save).pack(anchor="e")
        dialog.grab_set()

    def _open_folder(self):
        path = Path(self.output.get())
        try:
            path.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(path))
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except OSError as exc:
            messagebox.showerror("Ouverture impossible", str(exc), parent=self.root)

    # ------------------------------------------------------------------ bibliothèque
    def _scan_recordings(self):
        self.last_scan = time.monotonic()
        self.library_records = scan_recordings(self.output.get(), self.index)
        self._render_recordings()

    def _render_recordings(self):
        query = self.recording_query.get().strip().casefold()
        visible = [r for r in self.library_records if query in r["path"].name.casefold()]
        set_if_changed(self.recording_count,
                       f"{len(visible)} enregistrement(s) affiché(s) · plus récent d'abord (500 max)")
        signature = [(str(r["path"]), r["size"], r["mtime"], r["duration"],
                      r["width"], r["height"]) for r in visible]
        if signature == self.file_signature:
            return
        self.file_signature = signature
        wanted = {str(r["path"]) for r in visible}
        for key in set(self.files.get_children()) - wanted:
            self.files.delete(key)
        self.recent_paths = {}
        for index, record in enumerate(visible):
            key = str(record["path"])
            self.recent_paths[key] = record["path"]
            values = ("@" + record["creator"],
                      datetime.fromtimestamp(record["mtime"]).strftime("%d/%m/%Y %H:%M"),
                      format_duration(record["duration"]), format_size(record["size"]),
                      format_quality(record["width"], record["height"]),
                      "Audio vérifié" if record["has_audio"] else "Audio non vérifié")
            if self.files.exists(key):
                if tuple(self.files.item(key, "values")) != values:
                    self.files.item(key, values=values)
                self.files.move(key, "", index)
            else:
                self.files.insert("", "end", iid=key, values=values)

    def _selected_path(self):
        selection = self.files.selection()
        return self.recent_paths.get(selection[0]) if selection else None

    def _play_selected(self):
        path = self._selected_path()
        if path:
            self._play(path)

    def _reveal_selected(self):
        path = self._selected_path()
        if path is None:
            self._open_folder()
            return
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path.parent)])
        except OSError as exc:
            messagebox.showerror("Ouverture impossible", str(exc), parent=self.root)

    def _delete_selected(self):
        path = self._selected_path()
        if path is None:
            self.notice.set("Sélectionnez un enregistrement à supprimer.")
            return
        if not messagebox.askyesno("Supprimer l'enregistrement ?",
                                   f"Supprimer définitivement « {path.name} » ?",
                                   parent=self.root):
            return
        try:
            path.unlink()
        except OSError as exc:
            messagebox.showerror("Suppression impossible", str(exc), parent=self.root)
            return
        self.index.forget(path)
        self.file_signature = None
        self._scan_recordings()
        self.notice.set("Enregistrement supprimé.")

    def _play_latest(self):
        self._scan_recordings()
        if self.library_records:
            self._play(self.library_records[0]["path"])
        else:
            self.notice.set("Vos enregistrements apparaîtront ici.")

    def _play(self, path):
        try:
            os.startfile(str(path))
        except OSError as exc:
            messagebox.showerror("Lecture impossible", str(exc), parent=self.root)

    # ------------------------------------------------------------------ espace disque
    def _request_storage_check(self, force=False):
        if force:
            self.storage_free = None
            self.storage_text.set("Espace disque : vérification…")
            self.last_storage_check = 0
            self._apply_storage_color()
        if self._storage_pending or (not force and time.monotonic() - self.last_storage_check < 60):
            return
        self._storage_pending = True
        self.last_storage_check = time.monotonic()
        folder = self.output.get()

        def check():
            free = None
            try:
                path = Path(folder).expanduser()
                while not path.exists() and path.parent != path:
                    path = path.parent
                free = shutil.disk_usage(path).free
            except (OSError, ValueError):
                pass
            self.events.put(dict(type="storage", folder=folder, free=free))

        threading.Thread(target=check, name="Vérification espace disque", daemon=True).start()

    def _apply_storage_color(self):
        low = self.storage_free is not None and self.storage_free < 2 * 1024 ** 3
        configure_if_changed(self.storage_label,
                             text_color=self.colors["ERROR"] if low else self.colors["MUTED"])

    # ------------------------------------------------------------------ fermeture
    def _close(self):
        if self.manager.is_running:
            if not messagebox.askyesno("Terminer les enregistrements ?",
                                       "Arrêter tous les enregistrements et fermer une fois les vidéos sauvegardées ?",
                                       parent=self.root):
                return
            self.closing = True
            self.checker.stop()
            self.stop()
        else:
            self.checker.stop()
            self.root.destroy()


def main():
    root = ctk.CTk()
    try:
        RecorderApp(root)
    except (OSError, ValueError) as exc:
        root.withdraw()
        messagebox.showerror("Ouverture impossible", str(exc), parent=root)
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()

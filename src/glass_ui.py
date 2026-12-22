"""Contrôles natifs adaptés au DPI et coquille d'interface cohérente."""
import tkinter as tk

import customtkinter as ctk
from tkinter import ttk
from customtkinter.windows.widgets.core_rendering import DrawEngine

LIGHT = dict(BG="#edf0f7", CARD="#fafbff", FIELD="#ffffff", TEXT="#202b46",
             MUTED="#60708b", LINE="#dce2ef", ACCENT="#5267e8", GREEN="#147c66",
             HOVER="#e8ecf7", SELECTED="#e7ecff", SELECTED_TEXT="#3547a0", ERROR="#986319")
DARK = dict(BG="#101521", CARD="#192130", FIELD="#111a28", TEXT="#edf2ff",
            MUTED="#a5b3cc", LINE="#344159", ACCENT="#9aabff", GREEN="#67d6b0",
            HOVER="#2a3650", SELECTED="#303f67", SELECTED_TEXT="#edf2ff", ERROR="#ffc475")


def palette(dark=False):
    return DARK if dark else LIGHT


BG, CARD, FIELD, TEXT, MUTED, LINE, ACCENT, GREEN = (
    (LIGHT[key], DARK[key]) for key in ("BG", "CARD", "FIELD", "TEXT", "MUTED", "LINE", "ACCENT", "GREEN"))
SURFACE, HOVER = ("#e8ecf7", "#263149"), ("#dce3f5", "#33415d")
BORDER, BAR = ("#cbd3e2", "#344159"), ("#e9edf7", "#131c2b")
SELECTED, SELECTED_HOVER = ("#d2dcff", "#354777"), ("#c4d0fa", "#435789")
WARN, WARN_HOVER = ("#e7a33a", "#a86f14"), ("#f2b95c", "#c4862a")
PRIMARY = "#5267e8"

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")


def configure_if_changed(widget, **options):
    """Évite un redessin CTk quand l'état périodique ne change pas."""
    changed = {key: value for key, value in options.items() if widget.cget(key) != value}
    if changed:
        widget.configure(**changed)


def set_if_changed(variable, value):
    """Les variables Tk notifient même sans changement : on filtre."""
    if variable.get() != value:
        variable.set(value)


class StateMixin:
    def instate(self, states):
        disabled = self.cget("state") == "disabled"
        return all(disabled if s == "disabled" else not disabled for s in states)


def attach_context_menu(entry):
    """Ajoute un menu clic droit : couper, copier, coller, tout sélectionner.

    Tk n'offre aucun menu contextuel natif sous Windows : sans cela, l'utilisateur
    ne peut pas corriger un pseudo au clic droit comme dans n'importe quel champ.
    """

    def show_menu(event):
        if str(entry.cget("state")) == "disabled":
            return None
        menu = tk.Menu(entry, tearoff=False)
        try:
            has_selection = bool(entry.selection_present())
        except tk.TclError:
            has_selection = False
        try:
            has_clipboard = bool(entry.clipboard_get())
        except tk.TclError:
            has_clipboard = False
        menu.add_command(label="Couper", accelerator="Ctrl+X",
                         command=lambda: entry.event_generate("<<Cut>>"),
                         state="normal" if has_selection else "disabled")
        menu.add_command(label="Copier", accelerator="Ctrl+C",
                         command=lambda: entry.event_generate("<<Copy>>"),
                         state="normal" if has_selection else "disabled")
        menu.add_command(label="Coller", accelerator="Ctrl+V",
                         command=lambda: entry.event_generate("<<Paste>>"),
                         state="normal" if has_clipboard else "disabled")
        menu.add_separator()
        menu.add_command(label="Tout sélectionner", accelerator="Ctrl+A",
                         command=lambda: entry.event_generate("<<SelectAll>>"))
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

    # Button-3 : clic droit sous Windows/Linux ; Control-Button-1 : macOS.
    for sequence in ("<Button-3>", "<Control-Button-1>"):
        entry.bind(sequence, show_menu)
    return entry


def attach_log_menu(text_widget):
    """Menu clic droit pour le journal : copier un message d'erreur."""

    def show_menu(event):
        menu = tk.Menu(text_widget, tearoff=False)
        try:
            has_selection = bool(text_widget.tag_ranges("sel"))
        except tk.TclError:
            has_selection = False
        menu.add_command(label="Copier", accelerator="Ctrl+C",
                         command=lambda: text_widget.event_generate("<<Copy>>"),
                         state="normal" if has_selection else "disabled")
        menu.add_separator()
        menu.add_command(label="Tout sélectionner", accelerator="Ctrl+A",
                         command=lambda: text_widget.tag_add("sel", "1.0", "end"))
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

    for sequence in ("<Button-3>", "<Control-Button-1>"):
        text_widget.bind(sequence, show_menu)
    return text_widget


class Entry(StateMixin, ctk.CTkEntry):
    def __init__(self, master, **kw):
        super().__init__(master, height=38, corner_radius=10, border_color=LINE,
                         fg_color=FIELD, text_color=TEXT, font=("Segoe UI", 13), **kw)
        attach_context_menu(self._entry)


class Button(StateMixin, ctk.CTkButton):
    def __init__(self, master, style=None, **kw):
        primary = style == "Start.TButton"
        secondary = style == "Stop.TButton"
        if isinstance(master, ttk.Frame):
            kw.setdefault("bg_color", CARD)
        if secondary:
            fg, hover, text = WARN, WARN_HOVER, "#ffffff"
        else:
            fg = PRIMARY if primary else SURFACE
            hover = "#4255ce" if primary else HOVER
            text = "white" if primary else TEXT
        super().__init__(master, height=36, corner_radius=10, fg_color=fg,
                         hover_color=hover, text_color=text,
                         font=("Segoe UI", 12, "bold"), **kw)


class _InsetPillEngine(DrawEngine):
    """Garde le curseur à l'intérieur de la piste bordée du moteur CTk figé."""
    def draw_rounded_slider_with_border_and_button(self, width, height, corner_radius,
            border_width, button_length, button_corner_radius, slider_value, orientation):
        changed = self.draw_rounded_progress_bar_with_border(width, height, corner_radius,
            border_width, 0, slider_value, orientation)
        if slider_value == 0:
            self._canvas.delete("progress_parts")
        radius = max(1, round(min(corner_radius, height / 2) - max(border_width, height * .12)))
        center = corner_radius + (width - 2 * corner_radius) * slider_value
        for tag, angle in (("pill_thumb_a", 0), ("pill_thumb_b", 180)):
            if not self._canvas.find_withtag(tag):
                self._canvas.create_aa_circle(0, 0, 0, tags=(tag, "slider_parts"), anchor="center", angle=angle)
                changed = True
            self._canvas.coords(tag, center, height / 2, radius)
        self._canvas.tag_raise("slider_parts")
        return changed


class PillSwitch(StateMixin, ctk.CTkSwitch):
    """Contrôle binaire : curseur à gauche = désactivé, à droite = activé."""
    def __init__(self, master, **kw):
        if isinstance(master, ttk.Frame):
            kw.setdefault("bg_color", CARD)
        defaults = dict(height=36, switch_width=52, switch_height=28,
                        corner_radius=14, border_width=2, button_length=0,
                        border_color=("#52627e", "#70819f"),
                        fg_color=("#7a89a3", "#44516a"), progress_color=PRIMARY,
                        button_color="#ffffff", button_hover_color=("#f1f4ff", "#e0e7ff"),
                        text_color=TEXT, text_color_disabled=MUTED,
                        font=("Segoe UI", 13))
        defaults.update(kw)
        super().__init__(master, **defaults)
        self._canvas.delete("slider_parts")
        self._draw_engine = _InsetPillEngine(self._canvas)
        self._draw()


class ChoicePills(ctk.CTkSegmentedButton):
    """Groupe de choix arrondi commun (qualité, thème, filtres)."""
    def __init__(self, master, **kw):
        defaults = dict(height=36, corner_radius=18, border_width=3, fg_color=LINE,
            selected_color=SELECTED, selected_hover_color=SELECTED_HOVER,
            unselected_color=SURFACE, unselected_hover_color=HOVER, text_color=TEXT,
            text_color_disabled=MUTED, font=("Segoe UI", 13))
        defaults.update(kw)
        super().__init__(master, **defaults)


def label(parent, text=None, variable=None, size=13, bold=False, muted=False, **kw):
    return ctk.CTkLabel(parent, text=text or "", textvariable=variable,
                        text_color=MUTED if muted else TEXT, anchor="w",
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kw)


class Tabs(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color=CARD, corner_radius=18, border_width=1, border_color=BORDER)
        self.bar = ctk.CTkFrame(self, fg_color=BAR, corner_radius=12)
        self.bar.pack(fill="x", padx=16, pady=(16, 8))
        self.content = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0)
        self.content.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.pages, self.buttons = [], []
        self.current = 0

    def add(self, page, text):
        index = len(self.pages)
        self.pages.append(page)
        self.bar.columnconfigure(index, weight=1, uniform="tab")
        button = ctk.CTkButton(self.bar, text=text, height=36, corner_radius=9,
                               font=("Segoe UI", 12, "bold"), command=lambda: self.select(index))
        button.grid(row=0, column=index, sticky="ew", padx=4, pady=4)
        self.buttons.append(button)
        self.select(self.current)

    def select(self, index):
        self.current = int(index)
        for i, (page, button) in enumerate(zip(self.pages, self.buttons)):
            page.pack_forget()
            button.configure(fg_color=FIELD if i == self.current else "transparent",
                             text_color=ACCENT if i == self.current else MUTED,
                             hover_color=HOVER)
        self.pages[self.current].pack(fill="both", expand=True)


def build_shell(app):
    """Construit l'interface ; le contrôleur RecorderApp porte le comportement."""
    outer = ctk.CTkFrame(app.root, fg_color=BG, corner_radius=0)
    outer.pack(fill="both", expand=True, padx=24, pady=20)

    header = ctk.CTkFrame(outer, fg_color="transparent")
    header.pack(fill="x", pady=(0, 16))
    title = ctk.CTkFrame(header, fg_color="transparent")
    title.pack(side="left")
    app.title_label = label(title, "BOITIER TIKTOK LIVE", size=28, bold=True)
    app.title_label.pack(anchor="w")
    label(title, "Enregistrement des LIVE TikTok", size=11, muted=True).pack(anchor="w")

    app.dark_mode_switch = PillSwitch(header, text="Thème sombre", variable=app.dark_mode,
        command=app._toggle_dark_mode)
    app.dark_mode_switch.pack(side="right", padx=(18, 0))
    app.recording_dot = ctk.CTkLabel(header, text="●", width=28, height=34,
        text_color=MUTED, font=("Segoe UI", 22))
    app.recording_dot.pack(side="right", padx=(10, 0))
    app.badge = ctk.CTkLabel(header, textvariable=app.status_text, fg_color=("#def2eb", "#18382f"),
                            text_color=GREEN, corner_radius=16, height=34, width=170,
                            font=("Segoe UI", 12, "bold"))
    app.badge.pack(side="right")

    stats = ctk.CTkFrame(outer, fg_color="transparent")
    stats.pack(fill="x", pady=(0, 16))
    for column, (name, value) in enumerate((("ENREGISTREMENTS ACTIFS", app.session_text),
            ("DURÉE DE LA SESSION", app.elapsed_text), ("QUALITÉ PAR DÉFAUT", app.quality_text))):
        stats.columnconfigure(column, weight=1, uniform="stats")
        box = ctk.CTkFrame(stats, fg_color=CARD, corner_radius=16, border_width=1, border_color=BORDER)
        box.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 12, 0))
        label(box, name, size=10, bold=True, muted=True).pack(anchor="w", padx=18, pady=(12, 0))
        label(box, variable=value, size=21, bold=True).pack(anchor="w", padx=18, pady=(0, 12))

    footer = ctk.CTkFrame(outer, fg_color="transparent")
    footer.pack(side="bottom", fill="x", pady=(12, 0))
    label(footer, variable=app.notice, size=11, muted=True, wraplength=760).pack(side="left")
    Button(footer, text="Lire le dernier", width=120,
           command=app._play_latest).pack(side="right")
    label(footer, variable=app.version_text, size=11, muted=True).pack(side="right", padx=12)
    # Bouton masqué tant qu'aucune mise à jour n'est prête : il apparaît dans le
    # pied de page, toujours visible, sans jamais déplacer le reste de l'écran.
    app.update_button = Button(footer, text="Installer la mise à jour",
                               style="Start.TButton", command=app._install_update)

    body = ctk.CTkFrame(outer, fg_color="transparent")
    body.pack(fill="both", expand=True)
    app.saving_panel = ctk.CTkFrame(outer, fg_color=CARD, corner_radius=12)
    app.saving_label = label(app.saving_panel, "Sauvegarde de la vidéo", size=13, bold=True,
                             wraplength=950, justify="left")
    app.saving_label.pack(fill="x", padx=16, pady=(10, 5))
    app.saving_bar = ctk.CTkProgressBar(app.saving_panel, height=8, corner_radius=4,
        fg_color=LINE, progress_color=PRIMARY)
    app.saving_bar.pack(fill="x", padx=16, pady=(0, 12))
    app.saving_body = body
    app.saving_bar_mode = None

    body.columnconfigure(1, weight=1)
    body.rowconfigure(0, weight=1)
    sidebar = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18,
                          border_width=1, border_color=BORDER)
    sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 18))

    fixed_actions = ctk.CTkFrame(sidebar, fg_color="transparent")
    fixed_actions.pack(side="bottom", fill="x", padx=24, pady=(8, 18))
    # La connexion TikTok reste hors de la zone défilante : les messages
    # d'erreur renvoient à ce bouton, il doit donc être visible sans défiler.
    app.login_button = Button(fixed_actions, text="Connexion TikTok", command=app._login)
    app.login_button.pack(fill="x", pady=(0, 3))
    label(fixed_actions, variable=app.login_text, size=11, muted=True,
          wraplength=275, justify="left").pack(fill="x", pady=(0, 9))
    # Case de cadrage juste au-dessus du démarrage : jamais masquée, même avec
    # une petite fenêtre, puisqu'elle ne dépend pas de la zone défilante.
    app.crop_switch = PillSwitch(fixed_actions, text="Retirer les bandes noires",
        variable=app.crop_black_bars, command=app._save_settings)
    app.crop_switch.pack(fill="x", pady=(0, 8))
    app.start_button = Button(fixed_actions, text="Démarrer l'enregistrement",
                              style="Start.TButton", command=app.start)
    app.start_button.pack(fill="x", pady=(0, 8))
    app.stop_button = Button(fixed_actions, text="Tout arrêter", style="Stop.TButton",
                             command=app.stop, state="disabled")
    app.stop_button.pack(fill="x")

    setup = ctk.CTkScrollableFrame(sidebar, width=308, fg_color=CARD, corner_radius=18)
    setup.pack(fill="both", expand=True, padx=2, pady=(6, 0))
    setup.columnconfigure(0, weight=1)
    row = 0

    def put(widget, pady=(0, 8)):
        nonlocal row
        widget.grid(row=row, column=0, sticky="ew", padx=14, pady=pady)
        row += 1
        return widget

    put(label(setup, "Ajouter un créateur", size=20, bold=True), (12, 12))
    put(label(setup, "Pseudo ou lien LIVE", muted=True), (0, 4))
    app.target_entry = put(Entry(setup, textvariable=app.target,
                                 placeholder_text="@pseudo ou lien LIVE"))
    put(Button(setup, text="+  Ajouter à la liste", command=app._add_creator), (0, 16))

    put(label(setup, "Dossier d'enregistrement", bold=True), (0, 4))
    put(label(setup, variable=app.output, muted=True, size=11, wraplength=275,
              justify="left"), (0, 3))
    app.storage_label = put(label(setup, variable=app.storage_text, muted=True, size=11,
                                  wraplength=275), (0, 5))
    folder_actions = ctk.CTkFrame(setup, fg_color="transparent")
    put(folder_actions, (0, 16))
    folder_actions.columnconfigure((0, 1), weight=1, uniform="folder")
    Button(folder_actions, text="Choisir…", command=app._browse).grid(
        row=0, column=0, sticky="ew", padx=(0, 6))
    Button(folder_actions, text="Ouvrir", command=app._open_folder).grid(
        row=0, column=1, sticky="ew")

    put(label(setup, "Qualité vidéo", bold=True), (2, 5))
    app.quality_switch = put(ChoicePills(setup, values=["Originale", "480p"],
        variable=app.quality_display, height=36,
        font=("Segoe UI", 12), command=app._set_quality))
    put(label(setup, "480p économise des données ; « Originale » garde la qualité maximale.",
              muted=True, size=11, wraplength=275, justify="left"), (0, 10))

    put(label(setup, "Durée maximale", bold=True), (0, 4))
    put(Entry(setup, textvariable=app.duration), (0, 3))
    put(label(setup, "En secondes. 0 = jusqu'à la fin du LIVE ou jusqu'à l'arrêt.",
              muted=True, size=11, wraplength=275, justify="left"), (0, 16))

    app.options_button = put(Button(setup, text="Réglages", command=app._options), (0, 4))

    app.inputs = (app.target_entry, app.options_button)
    right = Tabs(body)
    right.grid(row=0, column=1, sticky="nsew")
    return right

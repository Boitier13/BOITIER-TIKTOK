"""Interface : états, absence des fonctions supprimées, français et historique."""

import json
import os
import sys
import time
from pathlib import Path

import pytest

try:
    import tkinter as tk
except Exception:  # pragma: no cover - dépend de la plateforme
    tk = None

# Il ne suffit pas que Tkinter soit importable : il faut un affichage.
_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
GUI = tk is not None and (sys.platform in ("win32", "darwin") or _DISPLAY)
if not GUI:
    # Import de gui/customtkinter impossible sans Tk : on saute tout le module.
    pytest.skip("Interface graphique indisponible", allow_module_level=True)

from tests.conftest import GUI_REASON, _graphical_session  # noqa: E402

pytestmark = pytest.mark.skipif(not _graphical_session(), reason=GUI_REASON)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import gui


class FakeManager:
    def __init__(self, root_dir, on_event):
        self.jobs = {}
        self.options = []
        self.stopped = []

    @property
    def active_count(self):
        return sum(job["state"] not in ("finished", "error") for job in self.jobs.values())

    @property
    def is_running(self):
        return any(job["state"] not in ("finished", "error") for job in self.jobs.values())

    def start(self, **options):
        creator = options["target"].lstrip("@").lower()
        if creator in self.jobs and self.jobs[creator]["state"] not in ("finished", "error"):
            raise RuntimeError("@%s est déjà en cours d'enregistrement." % creator)
        self.options.append(options)
        self.jobs[creator] = dict(creator=creator, state="connecting", started_at=None,
                                  session_id=creator)
        return creator

    def stop(self, creator):
        # Contrat du vrai MultiRecorder : True si une session a été arrêtée.
        if creator not in self.jobs or self.jobs[creator]["state"] in ("finished", "error"):
            return False
        self.stopped.append(creator)
        self.jobs[creator]["state"] = "stopping"
        return True

    def stop_all(self):
        for creator in list(self.jobs):
            self.stop(creator)

    def snapshot(self):
        return list(self.jobs.values())

    def poll(self):
        pass


class FakeChecker:
    def __init__(self, root_dir, on_event):
        self.checked = []
        self.running = False

    def check(self, creators, cookies=None):
        self.checked.append(list(creators))
        return 1

    def stop(self):
        self.running = False


@pytest.fixture
def app(monkeypatch, tmp_path, gui_root):
    monkeypatch.setattr(gui, "MultiRecorder", FakeManager)
    monkeypatch.setattr(gui, "CreatorStatusChecker", FakeChecker)
    root = tk.Toplevel(gui_root)
    root.withdraw()
    result = gui.RecorderApp(root, tmp_path)
    yield result
    result.checker.stop()
    try:
        root.destroy()
    except tk.TclError:
        pass


def test_header_uses_the_requested_product_name(app):
    assert app.root.title() == "BOITIER TIKTOK LIVE"
    assert app.title_label.cget("text") == "BOITIER TIKTOK LIVE"


def test_tabs_are_french_and_limited_to_three(app):
    assert [b.cget("text") for b in app.tabs.buttons] == [
        "Créateurs", "Enregistrements", "Journal"]


def test_removed_features_are_absent(app):
    for attribute in ("mode", "mode_combo", "panel_enabled", "comments_enabled",
                      "output_layout", "auto_record", "auto_due", "monitor",
                      "guest_text", "creator_filter", "layout_switch"):
        assert not hasattr(app, attribute), f"{attribute} doit avoir été supprimé"
    assert not any("All" in str(w.cget("values")) for w in [app.quality_switch])
    assert "360p" not in str(app.quality_switch.cget("values"))


def test_default_quality_is_480p_and_switch_updates_it(app):
    assert app.quality.get() == "480p"
    assert list(app.quality_switch.cget("values")) == ["Originale", "480p"]
    app._set_quality("Originale")
    assert app.quality.get() == "original"


def test_new_session_controls_remain_available_during_other_recordings(app):
    app.target.set("@alice")
    app.start()
    app.manager.jobs["alice"].update(state="recording", started_at=time.monotonic())
    app.target.set("bob")
    app.start()
    assert [options["target"] for options in app.manager.options] == ["alice", "bob"]
    assert not app.start_button.instate(["disabled"])
    assert not app.target_entry.instate(["disabled"])
    app.stop()
    assert set(app.manager.stopped) == {"alice", "bob"}


def test_session_quality_is_captured_per_session(app):
    app.quality_display.set("480p")
    app._set_quality("480p")
    app._start_creator("alice")
    app.quality_display.set("Originale")
    app._set_quality("Originale")
    app._start_creator("bob")
    assert [o["quality"] for o in app.manager.options] == ["480p", "original"]


def test_record_selected_starts_every_selected_creator(app):
    app.history.add("alice")
    app.history.add("bob")
    app._refresh_creators()
    app.creators.selection_set(("alice", "bob"))
    app._record_selected()
    assert [o["target"] for o in app.manager.options] == ["alice", "bob"]


def test_stop_selected_is_independent(app):
    app._start_creator("alice")
    app._start_creator("bob")
    app._refresh_creators()
    app.creators.selection_set(("alice",))
    app._stop_selected()
    assert app.manager.stopped == ["alice"]
    assert app.manager.jobs["bob"]["state"] == "connecting"


@pytest.mark.parametrize("value", ["-5", "abc"])
def test_invalid_duration_is_refused_before_any_recording(app, monkeypatch, value):
    # Une durée invalide est signalée à l'utilisateur et rien ne démarre :
    # le créateur ne doit pas être ajouté ni un processus lancé.
    dialogues = []
    monkeypatch.setattr(gui.messagebox, "showerror",
                        lambda title, message, **k: dialogues.append((title, message)))
    app.duration.set(value)
    app.start()
    assert len(dialogues) == 1
    assert "durée" in dialogues[0][1].lower()
    assert "durée" in app.notice.get().lower()
    assert app.manager.options == []
    assert app.history.creators == []


def test_check_now_checks_saved_creators(app):
    app.history.add("alice")
    app.history.add("bob")
    app._check_now()
    assert app.checker.checked[-1] == ["alice", "bob"]


def test_adding_a_creator_checks_only_that_creator(app):
    app.target.set("@nouveau")
    app._add_creator()
    assert app.history.creators == ["nouveau"]
    assert app.checker.checked[-1] == ["nouveau"]


def test_recording_indicator_pulses_only_for_active_capture(app, monkeypatch):
    app._set_controls()
    idle = app.recording_dot.cget("text_color")
    app._start_creator("alice")
    app.manager.jobs["alice"]["state"] = "recording"
    app._set_controls()
    assert app.recording_dot.cget("text_color") != idle


def test_saving_banner_shows_stage_progress_and_safe_closing(app):
    app._start_creator("alice")
    app.manager.jobs["alice"].update(state="finalizing", progress=0.4,
                                     message="Sauvegarde de la vidéo")
    app._set_controls()
    assert app.saving_panel.winfo_manager()
    assert "40" in app.saving_label.cget("text")


def test_failed_save_prevents_automatic_close(app, monkeypatch):
    monkeypatch.setattr(gui.messagebox, "showerror", lambda *a, **k: None)
    app._start_creator("alice")
    app.manager.jobs["alice"].update(state="error", message="disque plein")
    app.closing = True
    app._tick()
    assert app.closing is False


def test_library_lists_final_videos_with_metadata(app):
    folder = Path(app.output.get())
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "BTL_alice_2026.01.02_03-04-05.mp4").write_bytes(b"x" * 2048)
    (folder / "BTL_alice_2026.01.02_03-04-05_flv.mp4").write_bytes(b"brut")
    app._scan_recordings()
    rows = app.files.get_children()
    names = [app.files.item(row, "values")[0] for row in rows]
    assert names == ["@alice"]  # la capture brute reste masquée
    values = app.files.item(rows[0], "values")
    assert values[3].endswith("Ko") and values[4] == "—"  # taille ; qualité inconnue sans index


def test_library_search_filters_and_keeps_paths(app):
    folder = Path(app.output.get())
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("BTL_alice_2026.01.02_03-04-05.mp4", "BTL_bob_2026.01.02_03-04-05.mp4"):
        (folder / name).write_bytes(b"x")
    app._scan_recordings()
    app.recording_query.set("bob")
    app._render_recordings()
    assert [app.files.item(r, "values")[0] for r in app.files.get_children()] == ["@bob"]


def test_deleting_a_recording_removes_the_file(app, monkeypatch):
    folder = Path(app.output.get())
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "BTL_alice_2026.01.02_03-04-05.mp4"
    path.write_bytes(b"x")
    app._scan_recordings()
    app.files.selection_set(str(path))
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: True)
    app._delete_selected()
    assert not path.exists()


def test_delete_cancelled_by_the_user_keeps_the_file(app, monkeypatch):
    folder = Path(app.output.get())
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "BTL_alice_2026.01.02_03-04-05.mp4"
    path.write_bytes(b"x")
    app._scan_recordings()
    app.files.selection_set(str(path))
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: False)
    app._delete_selected()
    assert path.exists()


def test_online_only_filter_uses_fresh_status(app):
    app.history.add("alice")
    app.history.add("bob")
    app.presence["alice"] = {"state": "live", "live": True, "checked_at": time.time()}
    app.presence["bob"] = {"state": "offline", "live": False, "checked_at": time.time()}
    app.online_only.set(True)
    app._refresh_creators()
    assert app.creators.get_children() == ("alice",)
    app.presence["alice"]["checked_at"] = time.time() - 3600
    app._refresh_creators()
    assert app.creators.get_children() == (), "un statut trop ancien n'est pas fiable"


def test_filters_never_change_saved_creators(app):
    app.history.add("alice")
    app.history.add("bob")
    app.creator_query.set("ali")
    app._refresh_creators()
    assert app.creators.get_children() == ("alice",)
    assert app.history.creators == ["alice", "bob"]
    app.creator_query.set("")
    app._refresh_creators()
    assert set(app.creators.get_children()) == {"alice", "bob"}


def test_creator_headings_sort(app):
    for name in ("carol", "alice", "bob"):
        app.history.add(name)
    app._sort_creators("creator")
    assert app.creators.get_children() == ("alice", "bob", "carol")
    app._sort_creators("creator")
    assert app.creators.get_children() == ("carol", "bob", "alice")


def test_storage_result_for_another_folder_is_ignored(app):
    app._event({"type": "storage", "folder": "/autre/dossier", "free": 10})
    assert app.storage_free is None


def test_low_space_is_highlighted_without_stopping(app):
    app._event({"type": "storage", "folder": app.output.get(), "free": 1024})
    assert "faible" in app.storage_text.get()
    assert not app.manager.is_running


def test_dark_mode_saves_preference_and_keeps_output_settings(app, gui_root):
    from glass_ui import DARK
    from tkinter import ttk
    original = (app.quality.get(), app.duration.get())
    app.dark_mode.set(True)
    app._toggle_dark_mode()
    assert ttk.Style(app.root).lookup("Treeview", "background") == DARK["FIELD"]
    saved = json.loads(app.settings_path.read_text())
    assert saved["dark_mode"] is True
    assert (app.quality.get(), app.duration.get()) == original


def test_settings_persist_quality_and_folder(app):
    app._set_quality("Originale")
    app._save_settings()
    saved = json.loads(app.settings_path.read_text())
    assert saved["quality"] == "original"
    assert saved["output"] == app.output.get()


def test_no_cookie_data_is_written_to_settings_or_log(app):
    app.settings_path.write_text(json.dumps({"output": app.output.get()}))
    app._append_log("connexion importée")
    assert "sessionid" not in app.settings_path.read_text().lower()
    assert "sessionid" not in app.log.get("1.0", "end").lower()


def test_gui_keeps_elapsed_time_frozen_once_finished(app, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(gui.time, "monotonic", lambda: now[0])
    app._start_creator("alice")
    app.manager.jobs["alice"].update(state="recording", started_at=50.0)
    now[0] = 110.0
    app._refresh_creators()
    assert app._elapsed(50.0) == "00:01:00"
    app.manager.jobs["alice"].update(state="finished", ended_at=50.0 + 20)
    assert app._elapsed(50.0, 70.0) == "00:00:20"


def test_generic_failure_keeps_the_error_badge(app):
    # Un échec signalé par le worker laisse le badge en erreur, même après un
    # nouveau passage de la boucle de contrôle.
    app._event(dict(type="state", creator="alice", state="error", message="Échec de la capture"))
    assert app.status_text.get() == "À vérifier"
    app._set_controls()
    assert app.status_text.get() == "À vérifier"


def test_login_failure_shows_connection_badge(app):
    app._event(dict(type="state", creator="alice", state="error",
                    message="Connexion requise : cookies absents"))
    assert app.status_text.get() == "Connexion requise"
    app._set_controls()
    assert app.status_text.get() == "Connexion requise"


def test_desktop_fields_have_a_right_click_menu(app):
    """Sans menu contextuel, impossible de coller un pseudo au clic droit."""
    assert app.target_entry._entry.bind("<Button-3>")
    assert app.creator_search_entry._entry.bind("<Button-3>")
    assert app.recording_search_entry._entry.bind("<Button-3>")
    assert app.log.bind("<Button-3>")


def test_recordings_go_to_a_user_visible_folder(app):
    """Le dossier par défaut doit être retrouvable depuis l'Explorateur."""
    from app_paths import default_recordings_dir
    expected = str(default_recordings_dir())
    assert app.output.get() == expected
    assert "BOITIER TIKTOK LIVE" in expected


def test_choosing_a_folder_changes_where_recordings_are_saved(app, monkeypatch, tmp_path):
    chosen = tmp_path / "Videos"
    chosen.mkdir()
    monkeypatch.setattr(gui.filedialog, "askdirectory", lambda **k: str(chosen))
    app._browse()
    assert app.output.get() == str(chosen)
    app._start_creator("alice")
    assert app.manager.options[-1]["output"] == str(chosen)


def test_cancelling_folder_choice_keeps_the_current_folder(app, monkeypatch):
    before = app.output.get()
    monkeypatch.setattr(gui.filedialog, "askdirectory", lambda **k: "")
    app._browse()
    assert app.output.get() == before


def test_settings_without_folder_fall_back_to_the_videos_folder(app):
    """Une configuration vide ou héritée ne doit pas produire un chemin invalide."""
    from app_paths import default_recordings_dir
    app.settings_path.write_text(json.dumps({"output": ""}))
    fresh = gui.RecorderApp(app.root, app.root_dir)
    try:
        assert fresh.output.get() == str(default_recordings_dir())
    finally:
        fresh.checker.stop()


def test_right_click_on_a_creator_stops_only_that_one(app):
    """Le clic droit doit cibler une ligne sans arrêter les autres captures."""
    app._start_creator("alice")
    app._start_creator("bob")
    app._start_creator("carol")
    app.manager.jobs["alice"]["state"] = "recording"
    app.manager.jobs["bob"]["state"] = "recording"
    app.manager.jobs["carol"]["state"] = "recording"

    app._stop_one("bob")

    assert app.manager.stopped == ["bob"]
    assert app.manager.jobs["alice"]["state"] == "recording"
    assert app.manager.jobs["carol"]["state"] == "recording"


def test_stopping_an_idle_creator_explains_instead_of_failing(app):
    app.history.add("alice")
    app._stop_one("alice")
    assert app.manager.stopped == []
    assert "pas en cours" in app.notice.get()


def test_creator_menu_offers_stop_for_a_running_session(app):
    app._start_creator("alice")
    app.manager.jobs["alice"]["state"] = "recording"
    menus = []

    class FakeMenu:
        def __init__(self, *a, **k):
            self.entries = []
            menus.append(self)

        def add_command(self, label=None, command=None, state=None, **k):
            self.entries.append((label, state))

        def add_separator(self):
            pass

        def tk_popup(self, *a):
            pass

        def grab_release(self):
            pass

    event = type("E", (), {"x": 0, "y": 0, "x_root": 0, "y_root": 0})()
    # identify_row dépend de l'affichage : on cible explicitement la ligne du créateur.
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(gui.tk, "Menu", FakeMenu)
    monkeypatch.setattr(app.creators, "identify_row", lambda y: "alice")
    try:
        app._creator_menu(event)
    finally:
        monkeypatch.undo()

    assert menus, "un menu doit être construit"
    labels = {label: state for label, state in menus[0].entries}
    assert any("Arrêter l'enregistrement de @alice" in k for k in labels)
    assert labels["Arrêter l'enregistrement de @alice"] == "normal"


def test_cropping_switch_is_visible_without_scrolling(app):
    """Le réglage de cadrage ne doit jamais être caché sous le bord visible.

    Défaut réel constaté en 1.4.2 : la case était placée après la qualité dans
    la zone défilante, donc invisible tant qu'on ne faisait pas défiler. Une
    option qu'on ne voit pas n'existe pas.
    """
    assert app.crop_switch.winfo_manager() == "pack"
    assert app.crop_switch.cget("text") == "Retirer les bandes noires"
    # Elle doit partager le même conteneur fixe que le bouton de démarrage,
    # et non la zone défilante.
    assert app.crop_switch.master is app.start_button.master


def test_cropping_switch_defaults_to_off_and_reaches_the_manager(app):
    assert app.crop_black_bars.get() is False
    app.target.set("@alice")
    app.start()
    assert app.manager.options[-1]["crop_black_bars"] is False
    app.crop_black_bars.set(True)
    app.target.set("@bob")
    app.start()
    assert app.manager.options[-1]["crop_black_bars"] is True


def test_cropping_choice_survives_a_restart(monkeypatch, tmp_path, gui_root):
    monkeypatch.setattr(gui, "MultiRecorder", FakeManager)
    monkeypatch.setattr(gui, "CreatorStatusChecker", FakeChecker)
    first = gui.RecorderApp(tk.Toplevel(gui_root), tmp_path)
    first.crop_black_bars.set(True)
    first._save_settings()
    second = gui.RecorderApp(tk.Toplevel(gui_root), tmp_path)
    try:
        assert second.crop_black_bars.get() is True
        assert json.loads((tmp_path / "gui-settings.json").read_text(
            encoding="utf-8"))["crop_black_bars"] is True
    finally:
        first.checker.stop()
        second.checker.stop()


def test_saving_gauge_never_goes_backwards(app):
    """Une jauge normée ne recule pas : elle ne doit aller que vers l'avant."""
    vus = []

    class FakeBar:
        def set(self, value):
            vus.append(value)

        def configure(self, **kw):
            pass

        def stop(self):
            pass

        def start(self):
            pass

    app.saving_bar = FakeBar()
    app.saving_bar_mode = "determinate"
    app._saving_fraction = None
    # Le None reproduit l'étape de conversion, sans mesure, qui précède le
    # cadrage : il ne doit provoquer ni recul ni exception.
    for valeur in (0.2, 0.5, None, 0.3, 0.9, None, 0.8, 1.0):
        app._update_saving_progress([{"creator": "alice", "state": "finalizing",
                                      "progress": valeur, "message": "Cadrage…",
                                      "started_at": time.monotonic()}])
    assert vus, "la jauge doit recevoir des valeurs"
    assert all(gauche <= droite for gauche, droite in zip(vus, vus[1:])), vus
    assert vus[-1] == 1.0


def test_login_button_is_visible_without_scrolling(app):
    """Le message d'erreur renvoie à ce bouton : il doit toujours être visible.

    Défaut réel constaté en 1.4.4 : « Connexion TikTok » vivait dans la zone
    défilante, sous « Qualité vidéo ». L'aide affichée demandait de l'ouvrir
    alors qu'il était hors écran.
    """
    assert app.login_button.winfo_manager() == "pack"
    assert app.login_button.cget("text") == "Connexion TikTok"
    assert app.login_button.master is app.start_button.master


def test_error_message_points_to_the_automatic_login(app):
    app._event(dict(type="state", creator="alice", state="error",
                    message="Une connexion TikTok est requise."))
    assert "Connexion automatique" in app.notice.get()


def test_automatic_login_saves_the_browser_session(app, monkeypatch):
    monkeypatch.setattr(gui, "read_browser_login",
                        lambda: ({"sessionid_ss": "SESSION_TEST"}, "Edge"))
    assert app._auto_login() is True
    assert "Edge" in app.notice.get()
    saved = app.root_dir / "src" / "cookies.local.json"
    assert json.loads(saved.read_text(encoding="utf-8")) == {"sessionid_ss": "SESSION_TEST"}


def test_automatic_login_explains_a_missing_session(app, monkeypatch):
    def refuse():
        raise gui.BrowserLoginError("Aucune session TikTok trouvée.")
    monkeypatch.setattr(gui, "read_browser_login", refuse)
    assert app._auto_login() is False
    assert "Aucune session TikTok trouvée." in app.notice.get()


def test_footer_shows_the_real_product_version(app):
    assert app.version_text.get() == gui.__version__
    assert app.update_button.cget("text") == "Installer la mise à jour"


def test_update_button_stays_hidden_until_an_update_is_ready(app):
    assert app.update_button.winfo_manager() == ""  # construit mais pas affiché
    app._update_ready({"version": "9.9.9"}, Path("archive.zip"))
    assert app.update_button.winfo_manager() == "pack"
    assert "9.9.9" in app.update_button.cget("text")
    assert "9.9.9" in app.notice.get()


def test_update_is_never_installed_during_a_recording(app, monkeypatch):
    app.target.set("@alice")
    app.start()
    app.update_manifest = {"version": "9.9.9"}
    app.update_archive = Path("archive.zip")
    monkeypatch.setattr(gui.messagebox, "askyesno",
                        lambda *a, **k: pytest.fail("aucune question ne doit être posée"))
    app._install_update()
    assert "Terminez les enregistrements" in app.notice.get()


def test_updates_are_announced_as_disabled_in_development(app, monkeypatch):
    monkeypatch.setattr(gui.updater, "enabled", lambda: False)
    app._check_updates()
    assert "désactivées" in app.log.get("1.0", "end")


def test_worker_results_reach_the_interface_through_the_queue(app):
    """Le fil de mise à jour ne touche jamais Tk directement."""
    seen = []
    app._post(lambda: seen.append("exécuté"))
    assert seen == []          # rien ne s'exécute hors du fil graphique
    app._tick()
    assert seen == ["exécuté"]

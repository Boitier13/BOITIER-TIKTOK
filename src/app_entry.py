"""Point d'entrée commun source/paquet. Les workers utilisent l'EXE console."""
import os
import sys
from pathlib import Path


def main():
    from app_paths import data_dir
    root_dir = data_dir()
    root_dir.mkdir(parents=True, exist_ok=True)
    os.chdir(root_dir)
    if "--worker" in sys.argv:
        from recorder_worker import main as worker_main
        return worker_main()
    if "--self-test" in sys.argv:
        return self_test(Path(sys.argv[sys.argv.index("--self-test") + 1]))
    import customtkinter as ctk
    from tkinter import messagebox
    root = ctk.CTk()
    _apply_icon(root)
    try:
        from gui import RecorderApp
        RecorderApp(root, root_dir)
    except Exception as exc:  # noqa: BLE001 - message utilisateur
        root.withdraw()
        messagebox.showerror("BOITIER TIKTOK LIVE", str(exc), parent=root)
        root.destroy()
        return 1
    root.mainloop()
    return 0


def _apply_icon(window):
    """Icône de fenêtre, sans faire échouer le lancement si elle est absente."""
    try:
        from app_paths import icon_path
        path = icon_path()
        if path is None:
            return
        if path.suffix.lower() == ".ico":
            window.iconbitmap(default=str(path))
        else:
            import tkinter as tk
            window.iconphoto(True, tk.PhotoImage(file=str(path)))
    except Exception:  # noqa: BLE001 - l'icône est purement décorative
        pass


def self_test(report_path):
    """Contrôle hors ligne du paquet : Tk, interface, client TLS, worker IPC."""
    import json
    import tempfile
    import time
    import customtkinter as ctk
    import curl_cffi
    from core.recording_library import format_duration, format_size, parse_name
    from gui import RecorderApp
    from gui_backend import parse_target
    from multi_backend import ProcessRecorderJob

    ui = ctk.CTk()
    _apply_icon(ui)
    ui.withdraw()
    with tempfile.TemporaryDirectory() as folder:
        app = RecorderApp(ui, folder)
        assert app.target.get() == "" and app.quality.get() == "480p"
        ui.update()
    ui.destroy()
    assert parse_target("@exemple") == ("exemple", None)
    assert format_size(1048576) == "1.0 Mo" and format_duration(65) == "00:01:05"
    assert parse_name(Path("BTL_Alice_2026.01.02_03-04-05.mp4")) == ("Alice", "2026.01.02 03:04:05")
    assert callable(curl_cffi.Session)

    events = []
    with tempfile.TemporaryDirectory() as folder:
        job = ProcessRecorderJob(folder, events.append)
        job.start("cible invalide", folder)
        deadline = time.monotonic() + 15
        while job.is_running and time.monotonic() < deadline:
            time.sleep(.05)
        assert not job.is_running and any(e.get("state") == "error" for e in events), \
            "Échec de la communication avec le worker"

    report_path.write_text(json.dumps({"status": "passed", "checks": [
        "Démarrage de l'interface Tk", "Premier lancement propre",
        "Client TLS", "Bibliothèque d'enregistrements", "Worker IPC companion",
    ]}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Configuration transmise au moteur d'enregistrement."""
from dataclasses import dataclass
from threading import Event
from typing import Callable


@dataclass
class RecorderConfig:
    """Tout ce qu'un enregistrement indépendant doit savoir."""

    user: str | None = None
    url: str | None = None
    room_id: str | None = None
    cookies: dict | None = None
    proxy: str | None = None
    output: str | None = None
    duration: int | None = None
    quality: str = "480p"
    crop_black_bars: bool = False
    ffmpeg_path: str | None = None
    stop_event: Event | None = None
    event_callback: Callable[[dict], None] | None = None

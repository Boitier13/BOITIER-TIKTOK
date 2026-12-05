"""Lanceur depuis les sources ; les utilisateurs du paquet portable ouvrent
« BOITIER TIKTOK LIVE.exe »."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from app_entry import main
raise SystemExit(main())

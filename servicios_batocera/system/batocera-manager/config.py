
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent

HOST = "0.0.0.0"
PORT = 8080

WEB_DIR = APP_DIR / "web"

SCREENSHOTS_DIR = Path("/userdata/screenshots")
RECORDINGS_DIR = Path("/userdata/recordings")

SCREENSHOT_COMMAND = "batocera-screenshot"
RECORD_COMMAND = "batocera-record"

MAX_FILE_SIZE = 20 * 1024 * 1024 * 1024

SCREENSHOT_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".webp",
    ".bmp", ".gif"
}

RECORDING_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov",
    ".webm", ".m4v"
}

CACHE_CONTROL = "no-store"

# Partidas de torneo
GAMES_DIR = Path("/userdata/partidas")
GAME_SESSION_FILE = APP_DIR / "game_session.json"
GAME_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v"}

# Catálogo de juegos y parámetros de puntuación (web de torneos)
CATALOG_URL = "https://torneos.retroal.com/api/juegos_parametros.php"
CATALOG_FILE = APP_DIR / "juegos_catalogo.json"
CATALOG_MAX_AGE = 3600

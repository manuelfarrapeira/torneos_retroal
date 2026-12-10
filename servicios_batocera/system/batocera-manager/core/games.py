import json
import os
import re
import shutil
import time
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path

from config import (
    APP_DIR, GAMES_DIR, GAME_SESSION_FILE,
    SCREENSHOTS_DIR, SCREENSHOT_EXTENSIONS,
    RECORDINGS_DIR, RECORDING_EXTENSIONS,
    CATALOG_URL, CATALOG_FILE, CATALOG_MAX_AGE
)
from core.commands import take_screenshot, start_recording, stop_recording, recording_status
from core.images import create_summary_image
from core.files import get_safe_file


def _snapshot(directory, extensions):
    result = {}
    directory = Path(directory)
    if directory.is_dir():
        for item in directory.iterdir():
            try:
                if item.is_file() and not item.is_symlink() and item.suffix.lower() in extensions:
                    stat = item.stat()
                    result[item.name] = {"mtime": stat.st_mtime, "size": stat.st_size}
            except OSError:
                pass
    return result


def _newest_new_file(directory, extensions, baseline, not_before=0):
    candidates = []
    directory = Path(directory)
    if not directory.is_dir():
        return None
    for item in directory.iterdir():
        try:
            if item.is_symlink() or not item.is_file() or item.suffix.lower() not in extensions:
                continue
            stat = item.stat()
            old = baseline.get(item.name)
            changed = old is None or stat.st_mtime > old.get("mtime", 0) or stat.st_size != old.get("size", 0)
            if changed and stat.st_mtime >= not_before - 3:
                candidates.append((stat.st_mtime, item))
        except OSError:
            pass
    return max(candidates, key=lambda pair: pair[0])[1] if candidates else None


def _read_session():
    try:
        with Path(GAME_SESSION_FILE).open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError, TypeError):
        return None


def _write_session(session):
    Path(APP_DIR).mkdir(parents=True, exist_ok=True)
    temporary = Path(str(GAME_SESSION_FILE) + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(session, handle, ensure_ascii=False)
    os.replace(str(temporary), str(GAME_SESSION_FILE))


def _clear_session():
    try:
        Path(GAME_SESSION_FILE).unlink()
    except FileNotFoundError:
        pass


def _slug(value, fallback):
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-").lower()
    return (value[:48].strip("-") or fallback)


def _unique_path(directory, stem, suffix):
    candidate = directory / (stem + suffix)
    number = 2
    while candidate.exists():
        candidate = directory / (stem + "-" + str(number) + suffix)
        number += 1
    return candidate


def _read_catalog_cache():
    try:
        with Path(CATALOG_FILE).open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except (OSError, ValueError, TypeError):
        return []


def get_catalog():
    """Juegos con sus parámetros desde la web de torneos (siempre se consulta); solo si falla usa la última copia descargada."""
    try:
        request = urllib.request.Request(CATALOG_URL, headers={"User-Agent": "batocera-manager"})
        with urllib.request.urlopen(request, timeout=6) as response:
            data = json.loads(response.read().decode("utf-8"))
        if isinstance(data, list) and data:
            temporary = Path(str(CATALOG_FILE) + ".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(str(temporary), str(CATALOG_FILE))
            return data
    except Exception as error:
        print("[Batocera Manager] No se pudo descargar el catálogo:", error)
    return _read_catalog_cache()


def _find_catalog_game(game_id, name):
    try:
        game_id = int(game_id)
    except (TypeError, ValueError):
        return None
    for item in get_catalog():
        if item.get("id") == game_id and str(item.get("nombre", "")).strip().lower() == name.strip().lower():
            return item
    return None


def _clean_value(param, value):
    value = str(value if value is not None else "").strip()[:100]
    if value and param.get("tipo") == "numero" and not re.fullmatch(r"-?[\d.,\s]+", value):
        raise ValueError("«{}» debe ser un número.".format(param.get("nombre")))
    if value and param.get("tipo") == "tiempo" and not re.fullmatch(r"\d{1,3}(:\d{1,2}){0,2}([.,]\d+)?", value):
        raise ValueError("«{}» debe ser un tiempo (por ejemplo 01:23).".format(param.get("nombre")))
    return value


def get_session():
    session = _read_session()
    if not session:
        return None
    # Do not expose internal baseline snapshots to the browser.
    return {
        "status": session.get("status"),
        "game": session.get("game"),
        "game_id": session.get("game_id"),
        "params": session.get("params") or [],
        "player": session.get("player"),
        "started_at": session.get("started_at"),
        "started_epoch": session.get("started_epoch"),
        "screenshot": session.get("screenshot")
    }


def start_game(game, player, game_id=None):
    game = str(game or "").strip()
    player = str(player or "").strip()
    if not game or not player:
        raise ValueError("Debes indicar el juego y el jugador.")
    if len(game) > 100 or len(player) > 80:
        raise ValueError("El juego admite 100 caracteres y el jugador 80.")
    if _read_session():
        raise RuntimeError("Ya hay una partida en curso o pendiente de guardar.")
    status = recording_status()
    if status != "stopped":
        raise RuntimeError("No se puede iniciar la partida: la grabación general no está detenida.")

    catalog_game = _find_catalog_game(game_id, game) if game_id is not None else None
    recordings_before = _snapshot(RECORDINGS_DIR, RECORDING_EXTENSIONS)
    started_epoch = time.time()
    result = start_recording()
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError("No se pudo iniciar la grabación." + (" " + detail[:250] if detail else ""))

    params = []
    if catalog_game:
        params = sorted(
            (p for p in catalog_game.get("parametros", []) if isinstance(p, dict)),
            key=lambda p: (p.get("orden", 0), p.get("id", 0))
        )

    session = {
        "status": "recording",
        "game": game,
        "game_id": catalog_game.get("id") if catalog_game else None,
        "params": params,
        "player": player,
        "started_epoch": started_epoch,
        "started_at": datetime.fromtimestamp(started_epoch).isoformat(timespec="seconds"),
        "recordings_before": recordings_before
    }
    try:
        _write_session(session)
    except Exception:
        try:
            stop_recording()
        finally:
            raise
    return get_session()


def capture_game_end():
    session = _read_session()
    if not session:
        raise RuntimeError("No hay ninguna partida en curso.")
    if session.get("status") == "finishing":
        return get_session()
    if session.get("status") != "recording":
        raise RuntimeError("El estado de la partida no es válido.")

    screenshots_before = _snapshot(SCREENSHOTS_DIR, SCREENSHOT_EXTENSIONS)
    result = take_screenshot()
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError("No se pudo realizar la captura final." + (" " + detail[:250] if detail else ""))

    screenshot = _newest_new_file(
        SCREENSHOTS_DIR, SCREENSHOT_EXTENSIONS,
        screenshots_before, time.time() - 10
    )
    if screenshot is None:
        raise RuntimeError("La captura se ha ejecutado, pero no se ha podido localizar el archivo generado en /userdata/screenshots.")

    session["status"] = "finishing"
    session["screenshot"] = screenshot.name
    session["finished_capture_epoch"] = time.time()
    _write_session(session)
    return get_session()


def cancel_game():
    """Descarta la partida en curso o pendiente. Los ficheros ya generados no se borran."""
    session = _read_session()
    if not session:
        raise RuntimeError("No hay ninguna partida en curso.")
    if not session.get("recording_stopped"):
        try:
            if recording_status() != "stopped":
                stop_recording()
        except Exception as error:
            print("[Batocera Manager] No se pudo detener la grabación al cancelar:", error)
    _clear_session()


def complete_game(score="", phase="", values=None):
    session = _read_session()
    if not session or session.get("status") != "finishing":
        raise RuntimeError("Primero debes terminar la partida para obtener la captura final.")

    screenshot = get_safe_file(SCREENSHOTS_DIR, session.get("screenshot"), SCREENSHOT_EXTENSIONS)
    if screenshot is None:
        raise RuntimeError("No se encuentra la captura final. No se ha detenido la grabación para evitar perder la partida.")

    params = session.get("params") or []
    param_values = []
    details = ""
    if params:
        values = values if isinstance(values, dict) else {}
        ranking = sorted(
            (p for p in params if p.get("es_ranking")),
            key=lambda p: (p.get("orden_ranking") if p.get("orden_ranking") is not None else 99, p.get("orden", 0))
        )
        required = {p.get("id") for p in (ranking or params[:1])}
        for param in params:
            value = _clean_value(param, values.get(str(param.get("id"))))
            if not value and param.get("id") in required:
                raise ValueError("Debes indicar «{}».".format(param.get("nombre")))
            param_values.append({
                "id": param.get("id"), "nombre": param.get("nombre"),
                "tipo": param.get("tipo"), "valor": value
            })
        main = next((v for v in param_values if v["id"] == (ranking or params[:1])[0].get("id")), param_values[0])
        score = main["valor"]
        phase = ""
        details = " · ".join(
            "{}: {}".format(v["nombre"], v["valor"]) for v in param_values if v["valor"] and v is not main
        )
    else:
        score = str(score or "").strip()[:60]
        phase = str(phase or "").strip()[:100]
        if not score:
            raise ValueError("Debes indicar la puntuación. La fase es opcional.")

    # Detener solo una vez. Si el resto del guardado falla, se puede reintentar.
    if not session.get("recording_stopped"):
        result = stop_recording()
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise RuntimeError("No se pudo detener la grabación." + (" " + detail[:250] if detail else ""))
        session["recording_stopped"] = True
        _write_session(session)

    GAMES_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.fromtimestamp(session["started_epoch"]).strftime("%Y%m%d-%H%M%S")
    base_stem = "{}_{}_{}".format(timestamp, _slug(session["game"], "juego"), _slug(session["player"], "jugador"))

    if session.get("video_saved"):
        video_target = get_safe_file(GAMES_DIR, session["video_saved"], RECORDING_EXTENSIONS)
        if video_target is None:
            raise RuntimeError("No se encuentra el vídeo de la partida guardado anteriormente.")
        stem = video_target.stem
    else:
        video = _newest_new_file(
            RECORDINGS_DIR, RECORDING_EXTENSIONS,
            session.get("recordings_before", {}), session.get("started_epoch", 0)
        )
        if video is None:
            raise RuntimeError("La grabación se ha detenido, pero no encuentro el vídeo nuevo en /userdata/recordings. La sesión se conserva para poder recuperarla.")

        stem = base_stem
        number = 2
        while any((GAMES_DIR / (stem + suffix)).exists() for suffix in (".json", video.suffix.lower(), "_resumen.svg")):
            stem = base_stem + "-" + str(number)
            number += 1
        video_target = GAMES_DIR / (stem + video.suffix.lower())
        shutil.move(str(video), str(video_target))
        session["video_saved"] = video_target.name
        _write_session(session)

    elapsed = max(0, int(time.time() - session["started_epoch"]))
    image_target = GAMES_DIR / (stem + "_resumen.svg")
    image_name = create_summary_image(
        screenshot, image_target, session["game"], session["player"], score, phase, details
    )

    completed_epoch = time.time()
    record = {
        "id": stem,
        "game": session["game"],
        "player": session["player"],
        "score": score,
        "phase": phase,
        "params": param_values,
        "duration_seconds": elapsed,
        "started_at": session.get("started_at"),
        "completed_at": datetime.fromtimestamp(completed_epoch).isoformat(timespec="seconds"),
        "image": image_name,
        "video": video_target.name,
        "screenshot": screenshot.name
    }
    metadata_target = GAMES_DIR / (stem + ".json")
    with metadata_target.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)

    _clear_session()
    return record


def list_games():
    GAMES_DIR.mkdir(parents=True, exist_ok=True)
    games = []
    for item in GAMES_DIR.glob("*.json"):
        try:
            with item.open("r", encoding="utf-8") as handle:
                record = json.load(handle)
            if (GAMES_DIR / record.get("image", "")).is_file() and (GAMES_DIR / record.get("video", "")).is_file():
                games.append(record)
        except (OSError, ValueError, TypeError):
            continue
    games.sort(key=lambda item: item.get("completed_at", ""), reverse=True)
    return games


def get_game_media(filename):
    extensions = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v"}
    return get_safe_file(GAMES_DIR, filename, extensions)


def remove_game(game_id):
    if not game_id or "/" in game_id or "\\" in game_id:
        return False
    GAMES_DIR.mkdir(parents=True, exist_ok=True)
    metadata = get_safe_file(GAMES_DIR, game_id + ".json", {".json"})
    if metadata is None:
        return False
    try:
        with metadata.open("r", encoding="utf-8") as handle:
            record = json.load(handle)
        for key in ("image", "video"):
            target = get_game_media(record.get(key, ""))
            if target:
                target.unlink()
        metadata.unlink()
        return True
    except (OSError, ValueError, TypeError):
        return False

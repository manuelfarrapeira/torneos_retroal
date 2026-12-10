
#!/usr/bin/env python3

import json
import mimetypes
import threading

from http.server import (
    BaseHTTPRequestHandler,
    ThreadingHTTPServer
)

from pathlib import Path
from urllib.parse import urlsplit, unquote, quote

import config

from core.commands import (
    take_screenshot,
    recording_status,
    start_recording,
    stop_recording
)

from api.screenshots import (
    get_screenshots,
    remove_screenshot
)

from api.recordings import (
    get_recordings,
    remove_recording
)

from api.media import (
    get_screenshot,
    get_recording
)

from core.games import (
    get_session as get_game_session,
    start_game, capture_game_end, complete_game, cancel_game
)

from api.games import get_games, get_game_file, delete_game, get_games_catalog


operation_lock = threading.Lock()


def send_json(handler, status, data):

    content = json.dumps(
        data,
        ensure_ascii=False
    ).encode("utf-8")

    handler.send_response(status)
    handler.send_header(
        "Content-Type",
        "application/json; charset=utf-8"
    )
    handler.send_header(
        "Content-Length",
        str(len(content))
    )
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("X-Frame-Options", "DENY")
    handler.end_headers()

    handler.wfile.write(content)


def send_error(handler, status, message):

    send_json(handler, status, {
        "success": False,
        "message": message
    })


class ManagerHandler(BaseHTTPRequestHandler):

    def do_GET(self):

        parsed = urlsplit(self.path)
        path = parsed.path

        # API: partidas de torneo

        if path == "/api/games":
            send_json(self, 200, {"success": True, "games": get_games()})
            return

        if path == "/api/games/catalog":
            send_json(self, 200, {"success": True, "games": get_games_catalog()})
            return

        if path == "/api/games/session":
            send_json(self, 200, {"success": True, "session": get_game_session()})
            return

        # API: estado de grabación

        if path == "/api/record/status":

            send_json(self, 200, {
                "success": True,
                "status": recording_status()
            })

            return

        # API: listado de capturas

        if path == "/api/screenshots":

            send_json(self, 200, {
                "success": True,
                "files": get_screenshots()
            })

            return

        # API: listado de grabaciones

        if path == "/api/recordings":

            send_json(self, 200, {
                "success": True,
                "files": get_recordings()
            })

            return

        if path.startswith("/media/games/"):
            filename = unquote(path[len("/media/games/"):])
            target = get_game_file(filename)
            if target is None:
                send_error(self, 404, "Archivo de partida no encontrado.")
                return
            self.serve_media(target, download="download=1" in parsed.query.split("&"))
            return

        # Archivos multimedia

        if path.startswith("/media/screenshots/"):

            filename = unquote(
                path[len("/media/screenshots/"):]
            )

            target = get_screenshot(filename)

            if target is None:
                send_error(self, 404, "Imagen no encontrada.")
                return

            self.serve_media(
                target,
                download="download=1" in parsed.query.split("&")
            )
            return

        if path.startswith("/media/recordings/"):

            filename = unquote(
                path[len("/media/recordings/"):]
            )

            target = get_recording(filename)

            if target is None:
                send_error(self, 404, "Vídeo no encontrado.")
                return

            self.serve_media(
                target,
                download="download=1" in parsed.query.split("&")
            )
            return

        # Archivos de la interfaz

        static_files = {
            "/": ("index.html", "text/html"),
            "/style.css": ("style.css", "text/css"),
            "/manifest.json": ("manifest.json", "application/manifest+json"),
            "/js/app.js": ("js/app.js", "text/javascript"),
            "/js/screenshots.js": ("js/screenshots.js", "text/javascript"),
            "/js/recordings.js": ("js/recordings.js", "text/javascript"),
            "/js/games.js": ("js/games.js", "text/javascript"),
            "/js/media.js": ("js/media.js", "text/javascript"),
            "/assets/icons/icon.svg": (
                "assets/icons/icon.svg",
                "image/svg+xml"
            ),
            "/assets/icons/icon-192.png": (
                "assets/icons/icon-192.png",
                "image/png"
            ),
            "/assets/icons/icon-512.png": (
                "assets/icons/icon-512.png",
                "image/png"
            ),
            "/assets/icons/apple-touch-icon.png": (
                "assets/icons/apple-touch-icon.png",
                "image/png"
            )
        }

        if path in static_files:

            filename, content_type = static_files[path]

            target = config.WEB_DIR / filename

            try:
                content = target.read_bytes()
            except OSError:
                send_error(self, 404, "Archivo web no encontrado.")
                return

            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()

            self.wfile.write(content)
            return

        send_error(self, 404, "Recurso no encontrado.")

    def serve_media(self, target, download=False):

        try:

            size = target.stat().st_size

            if size > config.MAX_FILE_SIZE:
                send_error(self, 413, "Archivo demasiado grande.")
                return

            content_type = mimetypes.guess_type(
                target.name
            )[0] or ("image/svg+xml" if target.suffix.lower() == ".svg" else "application/octet-stream")

            range_header = self.headers.get("Range")

            start = 0
            end = size - 1

            if range_header:

                try:

                    unit, value = range_header.split("=", 1)

                    if unit != "bytes" or "," in value:
                        raise ValueError()

                    first, last = value.split("-", 1)

                    if first:
                        start = int(first)
                        end = int(last) if last else size - 1
                    else:
                        length = int(last)
                        start = max(0, size - length)

                    if start < 0 or start >= size or end < start:
                        raise ValueError()

                    end = min(end, size - 1)

                except (ValueError, TypeError):

                    self.send_response(416)
                    self.send_header(
                        "Content-Range",
                        f"bytes */{size}"
                    )
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return

            length = end - start + 1

            self.send_response(
                206 if range_header else 200
            )


            disposition = "attachment" if download else "inline"
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self.send_header(
                "Content-Disposition",
                f"{disposition}; filename*=UTF-8''{quote(target.name)}"
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")

            if range_header:
                self.send_header(
                    "Content-Range",
                    f"bytes {start}-{end}/{size}"
                )

            self.end_headers()

            with target.open("rb") as media_file:

                media_file.seek(start)

                remaining = length

                while remaining > 0:

                    chunk = media_file.read(
                        min(65536, remaining)
                    )

                    if not chunk:
                        break

                    self.wfile.write(chunk)

                    remaining -= len(chunk)

        except (OSError, BrokenPipeError, ConnectionResetError) as error:

            print("[Batocera Manager] Error multimedia:", error)

    def do_POST(self):

        parsed = urlsplit(self.path)
        path = parsed.path
        allowed = (
            "/api/screenshot", "/api/record/start", "/api/record/stop",
            "/api/games/start", "/api/games/finish", "/api/games/complete", "/api/games/cancel"
        )
        if path not in allowed:
            send_error(self, 404, "Operación no disponible.")
            return

        if not operation_lock.acquire(blocking=False):
            send_error(self, 409, "Hay otra operación en curso.")
            return

        try:
            payload = {}
            if path.startswith("/api/games/"):
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length > 32768:
                        send_error(self, 413, "Solicitud demasiado grande.")
                        return
                    raw = self.rfile.read(length) if length else b"{}"
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ValueError()
                except (ValueError, UnicodeDecodeError):
                    send_error(self, 400, "Datos JSON no válidos.")
                    return

            if path == "/api/screenshot":
                result = take_screenshot()
                if result.returncode != 0:
                    send_error(self, 500, "No se pudo realizar la captura.")
                    return
                send_json(self, 200, {"success": True, "message": "Captura realizada correctamente."})
                return

            if path == "/api/record/start":
                result = start_recording()
                if result.returncode != 0:
                    send_error(self, 500, "No se pudo iniciar la grabación.")
                    return
                send_json(self, 200, {"success": True, "message": "Comando de inicio ejecutado.", "status": recording_status()})
                return

            if path == "/api/record/stop":
                result = stop_recording()
                if result.returncode != 0:
                    send_error(self, 500, "No se pudo detener la grabación.")
                    return
                send_json(self, 200, {"success": True, "message": "Comando de parada ejecutado.", "status": recording_status()})
                return

            if path == "/api/games/start":
                session = start_game(payload.get("game"), payload.get("player"), payload.get("game_id"))
                send_json(self, 200, {"success": True, "message": "Partida iniciada. Grabación en curso.", "session": session})
                return

            if path == "/api/games/finish":
                session = capture_game_end()
                send_json(self, 200, {"success": True, "message": "Captura final realizada. Introduce el resultado.", "session": session})
                return

            if path == "/api/games/cancel":
                cancel_game()
                send_json(self, 200, {"success": True, "message": "Partida cancelada."})
                return

            if path == "/api/games/complete":
                record = complete_game(payload.get("score", ""), payload.get("phase", ""), payload.get("values"))
                send_json(self, 200, {"success": True, "message": "Partida guardada correctamente.", "game": record})
                return

        except ValueError as error:
            send_error(self, 400, str(error))
        except RuntimeError as error:
            send_error(self, 409, str(error))
        except Exception as error:
            print("[Batocera Manager] Error:", error)
            send_error(self, 500, "Error interno del servidor.")
        finally:
            operation_lock.release()

    def do_DELETE(self):

        parsed = urlsplit(self.path)
        path = parsed.path

        if not operation_lock.acquire(blocking=False):

            send_error(self, 409, "Hay otra operación en curso.")
            return

        try:

            if path.startswith("/api/screenshots/"):

                filename = unquote(
                    path[len("/api/screenshots/"):]
                )

                success = remove_screenshot(filename)

            elif path.startswith("/api/recordings/"):

                filename = unquote(
                    path[len("/api/recordings/"):]
                )

                success = remove_recording(filename)

            elif path.startswith("/api/games/"):
                game_id = unquote(path[len("/api/games/"):])
                success = delete_game(game_id)

            else:

                send_error(self, 404, "Operación no disponible.")
                return

            if not success:
                send_error(self, 404, "Archivo no encontrado o no eliminable.")
                return

            send_json(self, 200, {
                "success": True,
                "message": "Archivo eliminado correctamente."
            })

        finally:

            operation_lock.release()

    def do_HEAD(self):

        parsed = urlsplit(self.path)

        if parsed.path.startswith("/media/"):

            if parsed.path.startswith("/media/screenshots/"):
                filename = unquote(
                    parsed.path[len("/media/screenshots/"):]
                )
                target = get_screenshot(filename)

            elif parsed.path.startswith("/media/recordings/"):
                filename = unquote(
                    parsed.path[len("/media/recordings/"):]
                )
                target = get_recording(filename)

            elif parsed.path.startswith("/media/games/"):
                filename = unquote(parsed.path[len("/media/games/"):])
                target = get_game_file(filename)

            else:
                target = None

            if target is None:
                self.send_error(404)
                return

            content_type = mimetypes.guess_type(
                target.name
            )[0] or ("image/svg+xml" if target.suffix.lower() == ".svg" else "application/octet-stream")

            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(target.stat().st_size))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            return

        self.send_error(404)

    def log_message(self, format, *args):

        print("[Batocera Manager] " + (format % args))


if __name__ == "__main__":

    print("====================================")
    print("       BATOCERA MANAGER 3.0")
    print("====================================")

    print("Puerto:", config.PORT)
    print("Capturas:", config.SCREENSHOTS_DIR)
    print("Grabaciones:", config.RECORDINGS_DIR)

    server = ThreadingHTTPServer(
        (config.HOST, config.PORT),
        ManagerHandler
    )

    try:

        print("Servidor iniciado.")

        server.serve_forever()

    except KeyboardInterrupt:

        print("Cerrando servidor...")

    finally:

        server.server_close()

        print("Servidor detenido.")

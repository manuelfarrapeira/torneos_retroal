#!/usr/bin/env python3
"""Avisos de Arcades Retroal para Batocera (pygame + mpv + yt-dlp, sin navegador)."""
import hashlib
import json
import os
import json
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

API_URL = "https://toolbox.retroal.com/api/avisos.php"
BASE_DIR = os.environ.get("RETROAL_AVISOS_DIR", "/userdata/system/retroal-avisos")
CACHE_FILE = os.path.join(BASE_DIR, "avisos.json")
THUMB_DIR = os.path.join(BASE_DIR, "thumbs")
BIN_DIR = "/userdata/system/bin"
MPV_SOCK = os.path.join(BASE_DIR, "mpv.sock")
YTDLP = os.path.join(BIN_DIR, "yt-dlp")
FORMAT = "bv*[height<=720]+ba/b[height<=720]/b"

# Paleta de recreativa de los 90: fondo casi negro azulado y neones saturados
BG = (6, 2, 20)
PANEL = (20, 8, 48)
PANEL_BORDER = (110, 50, 190)
ACCENT = (0, 240, 255)
MAGENTA = (255, 40, 200)
YELLOW = (255, 230, 0)
TEXT = (240, 240, 255)
MUTED = (160, 150, 210)

FONT_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf"]
FONT_BOLD_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf", "C:/Windows/Fonts/consolab.ttf"]

MPV_INPUT = """\
ESC quit
q quit
"""


def version_batocera():
    """Versión mayor de Batocera (p. ej. 43) o None si no se puede determinar."""
    try:
        with open("/usr/share/batocera/batocera.version", encoding="utf-8") as f:
            m = re.match(r"\s*(\d+)", f.read())
        return int(m.group(1)) if m else None
    except OSError:
        return None


def url_avisos():
    v = version_batocera()
    return API_URL + ("?batocera=%d" % v if v is not None else "")


def http_get(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "batocera-retroal-avisos"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def video_id(url):
    m = re.search(r"(?:v=|youtu\.be/|embed/)([\w-]{11})", url or "")
    return m.group(1) if m else None


def thumb_path(url):
    return os.path.join(THUMB_DIR, (video_id(url) or hashlib.md5(url.encode()).hexdigest()) + ".jpg")


def load_cache():
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_cache(data):
    try:
        os.makedirs(BASE_DIR, exist_ok=True)
        tmp = CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, CACHE_FILE)
    except OSError:
        pass


def download_thumb(url):
    path = thumb_path(url)
    vid = video_id(url)
    if os.path.exists(path) or not vid:
        return
    os.makedirs(THUMB_DIR, exist_ok=True)
    data = http_get("https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid, 15)
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)


class MpvLink:
    """Conexión persistente con mpv: envía órdenes, observa propiedades y dibuja la barra."""

    def __init__(self, path, legend=None):
        self.path = path
        self.legend = legend
        self.legend_on = False
        self.props = {}
        self.sock = None
        self.closed = False
        self.activity = time.time()
        self.last_overlay = None
        self.lock = threading.Lock()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        deadline = time.time() + 20
        while not self.closed and time.time() < deadline:
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.connect(self.path)
                break
            except OSError:
                sock.close()
                time.sleep(0.2)
        else:
            return
        self.sock = sock
        for i, name in enumerate(("time-pos", "duration", "pause", "volume", "osd-width", "osd-height")):
            self.send("observe_property", i + 1, name)
        buf = b""
        while not self.closed:
            try:
                chunk = sock.recv(4096)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get("event") == "property-change":
                    name = ev.get("name")
                    if name in ("pause", "volume") and self.props.get(name) != ev.get("data"):
                        self.activity = time.time()
                    self.props[name] = ev.get("data")

    def send(self, *args):
        if not self.sock:
            return
        try:
            with self.lock:
                self.sock.sendall((json.dumps({"command": list(args)}) + "\n").encode())
        except OSError:
            pass

    def touch(self):
        self.activity = time.time()

    @staticmethod
    def fmt(t):
        t = max(0, int(t or 0))
        h, m, sec = t // 3600, t % 3600 // 60, t % 60
        return "%d:%02d:%02d" % (h, m, sec) if h else "%02d:%02d" % (m, sec)

    def update_overlay(self):
        pos, dur = self.props.get("time-pos"), self.props.get("duration")
        paused = bool(self.props.get("pause"))
        visible = pos is not None and (paused or time.time() - self.activity < 4)
        if not visible:
            if self.last_overlay is not None:
                self.send("osd-overlay", 1, "none", "")
                self.last_overlay = None
            if self.legend_on:
                self.send("overlay-remove", 2)
                self.legend_on = False
            return
        frac = min(1.0, pos / dur) if dur else 0.0
        ow, oh = self.props.get("osd-width"), self.props.get("osd-height")
        if self.legend and not self.legend_on and ow and oh:
            try:
                path, lw, lh = self.legend()
                self.send("overlay-add", 2, (ow - lw) // 2, int(oh * 548 / 720), path, 0, "bgra", lw, lh, lw * 4)
                self.legend_on = True
            except Exception:
                self.legend = None
        x = 60 + int(1160 * frac)
        shape = "{\\pos(0,0)\\an7\\bord0\\shad0\\1c&H%s&%s\\p1}m %s{\\p0}"
        lines = [
            shape % ("000000", "\\1a&H50&", "0 540 l 1280 540 1280 720 0 720"),
            shape % ("606060", "", "60 672 l 1220 672 1220 684 60 684"),
            shape % ("FFDC00", "", "60 672 l %d 672 %d 684 60 684" % (x, x)),
            shape % ("FFFFFF", "", "%d 664 l %d 664 %d 692 %d 692" % (x - 5, x + 5, x + 5, x - 5)),
            "{\\an1\\pos(60,658)\\fs30\\bord2\\1c&HFFFFFF&}%s / %s" % (self.fmt(pos), self.fmt(dur)),
        ]
        info = "PAUSA" if paused else "Vol %d%%" % int(self.props.get("volume") or 0)
        lines.append("{\\an3\\pos(1220,658)\\fs30\\bord2\\1c&HFFDC00&}" + info)
        data = "\n".join(lines)
        if data != self.last_overlay:
            self.last_overlay = data
            self.send("osd-overlay", 1, "ass-events", data, 1280, 720)

    def close(self):
        self.closed = True
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass


LINK = None


def mpv_cmd(*args):
    if LINK:
        LINK.touch()
        LINK.send(*args)


CHUNK = 8 * 1024 * 1024
UA = {"User-Agent": "Mozilla/5.0"}


class RangeProxy:
    """YouTube limita a ~350 KB/s las descargas sin rango acotado; este proxy local
    convierte cada petición de mpv en trozos con rango cerrado, que van a toda velocidad."""

    @staticmethod
    def _size(u):
        # GET con rango de 1 byte: más fiable que HEAD, que googlevideo rechaza (403) a veces
        err = None
        for _ in range(3):
            try:
                req = urllib.request.Request(u, headers=dict(UA, Range="bytes=0-0"))
                with urllib.request.urlopen(req, timeout=15) as r:
                    return int(r.headers["Content-Range"].split("/")[-1])
            except Exception as e:
                err = e
                time.sleep(0.5)
        raise err

    def __init__(self, urls):
        self.urls = urls
        self.sizes = []
        for u in urls:
            self.sizes.append(self._size(u))
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_HEAD(self):
                self.serve(False)

            def do_GET(self):
                self.serve(True)

            def serve(self, body):
                try:
                    idx = int(self.path.strip("/"))
                    url, size = proxy.urls[idx], proxy.sizes[idx]
                except (ValueError, IndexError):
                    self.send_error(404)
                    return
                start, end, partial = 0, size - 1, False
                m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
                if m and (m.group(1) or m.group(2)):
                    partial = True
                    if m.group(1):
                        start = int(m.group(1))
                        if m.group(2):
                            end = min(int(m.group(2)), size - 1)
                    else:
                        start = max(0, size - int(m.group(2)))
                if start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */%d" % size)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(206 if partial else 200)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(end - start + 1))
                if partial:
                    self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
                self.end_headers()
                if not body:
                    return
                pos = start
                try:
                    while pos <= end:
                        last = min(pos + CHUNK - 1, end)
                        req = urllib.request.Request(url, headers=dict(UA, Range="bytes=%d-%d" % (pos, last)))
                        with urllib.request.urlopen(req, timeout=20) as r:
                            while True:
                                data = r.read(65536)
                                if not data:
                                    break
                                self.wfile.write(data)
                        pos = last + 1
                except OSError:
                    self.close_connection = True

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def local_url(self, idx):
        return "http://127.0.0.1:%d/%d" % (self.server.server_address[1], idx)

    def close(self):
        threading.Thread(target=self.server.shutdown, daemon=True).start()


def resolve_stream(url):
    """Devuelve (vídeo, audio|None) con las URLs directas de YouTube."""
    env = dict(os.environ)
    env["PATH"] = env.get("PATH", "") + os.pathsep + BIN_DIR
    out = subprocess.run(
        [YTDLP, "--no-playlist", "--no-warnings", "-g", "-f", FORMAT, url],
        capture_output=True, text=True, timeout=90, env=env,
    )
    lines = [l.strip() for l in out.stdout.splitlines() if l.strip().startswith("http")]
    if not lines:
        raise RuntimeError((out.stderr.strip().splitlines() or ["sin resultado"])[-1][:120])
    return lines[0], (lines[1] if len(lines) > 1 else None)


class App:
    def __init__(self, pg, screen):
        self.pg = pg
        self.screen = screen
        self.w, self.h = screen.get_size()
        self.s = self.h / 1080.0
        self.fonts = {}
        self.items = []
        self.thumbs = {}
        self.sel = 0
        self.scroll = 0.0
        self.max_scroll = 0.0
        self.status = "Cargando…"
        self.fetching = False
        self.fetch_result = None
        self.resolving = None  # hilo + resultado mientras se resuelve el vídeo
        self.proc = None
        self.proxy = None
        self.quit_at = 0.0
        self.quit_again = False
        self.playing_title = ""
        self.error_until = 0.0
        self.error_text = ""
        self.rects = []

    def icon(self, name, size):
        cache = self.__dict__.setdefault("_icons", {})
        key = (name, size)
        if key not in cache:
            try:
                path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iconos", name + ".png")
                cache[key] = self.pg.transform.smoothscale(self.pg.image.load(path), (size, size))
            except Exception:
                cache[key] = None
        return cache[key]

    def neon_rect(self, r, fill, color, width=2):
        """Marco de recreativa: esquinas rectas, borde de neón y un segundo borde tenue por dentro."""
        pg, s = self.pg, self.s
        pg.draw.rect(self.screen, fill, r)
        pg.draw.rect(self.screen, color, r, width=max(2, int(width * s)))
        inner = r.inflate(-int(12 * s), -int(12 * s))
        if inner.width > 0 and inner.height > 0:
            pg.draw.rect(self.screen, tuple(c // 3 for c in color), inner, width=1)

    def draw_background(self):
        """Rejilla en perspectiva estilo synthwave con degradado de horizonte y líneas de CRT."""
        pg, s = self.pg, self.s
        if "_bg" not in self.__dict__:
            bg = pg.Surface((self.w, self.h))
            bg.fill(BG)
            hor = int(self.h * 0.62)
            for y in range(hor, self.h):
                k = (y - hor) / max(1, self.h - hor)
                pg.draw.line(bg, (int(6 + 40 * (1 - k)), 2, int(20 + 50 * (1 - k))), (0, y), (self.w, y))
            cx = self.w // 2
            for i in range(-16, 17):
                pg.draw.line(bg, (90, 20, 130), (cx + i * int(40 * s), hor), (cx + i * int(300 * s), self.h))
            y, step = hor, 6 * s
            while y < self.h:
                pg.draw.line(bg, (90, 20, 130), (0, int(y)), (self.w, int(y)))
                y += step
                step *= 1.35
            for y in range(0, self.h, 4):
                pg.draw.line(bg, (0, 0, 0), (0, y), (self.w, y))
            self._bg = bg
        self.screen.blit(self._bg, (0, 0))

    def draw_scanlines(self):
        if "_scan" not in self.__dict__:
            sc = self.pg.Surface((self.w, self.h), self.pg.SRCALPHA)
            for y in range(0, self.h, 3):
                self.pg.draw.line(sc, (0, 0, 0, 55), (0, y), (self.w, y))
            self._scan = sc
        self.screen.blit(self._scan, (0, 0))

    def glow_text(self, text, size, color, shadow, x, y):
        f = self.font(size, True)
        d = max(2, int(size * 0.07 * self.s))
        sh = f.render(text, True, shadow)
        self.screen.blit(sh, (x + d, y + d))
        self.screen.blit(sh, (x + d * 2, y + d * 2))
        self.screen.blit(f.render(text, True, color), (x, y))

    def draw_hints(self, items, x, y, font):
        """Leyenda inferior: cada elemento es (icono, texto); el icono es el PNG de la carpeta iconos."""
        size = int(38 * self.s)
        cy = y + font.get_linesize() // 2
        for name, label in items:
            img = self.icon(name, size)
            if img:
                self.screen.blit(img, (x, cy - size // 2))
                x += size + int(8 * self.s)
            else:
                label = name.upper() + " " + label
            txt = font.render(label, True, MUTED)
            self.screen.blit(txt, (x, y))
            x += txt.get_width() + int(34 * self.s)
        return x

    def build_legend(self):
        """Leyenda para mpv: imagen BGRA que se superpone al vídeo con overlay-add."""
        pg, s = self.pg, self.s
        items = [("leftright", "\u00b110 s"), ("updown", "Volumen"), ("r", "-60 s"), ("l", "+60 s"),
                 ("b", "Pausa"), ("a", "Salir")]
        font = self.font(24)
        size, pad, gap = int(40 * s), int(18 * s), int(30 * s)
        width = 2 * pad + sum(size + int(8 * s) + font.size(t)[0] for _, t in items) + gap * (len(items) - 1)
        surf = pg.Surface((width, size + 2 * int(8 * s)))
        surf.fill((10, 10, 22))
        pg.draw.rect(surf, ACCENT, surf.get_rect(), width=max(2, int(2 * s)))
        x = pad
        for name, label in items:
            img = self.icon(name, size)
            surf.blit(img, (x, (surf.get_height() - size) // 2))
            x += size + int(8 * s)
            txt = font.render(label, True, TEXT)
            surf.blit(txt, (x, (surf.get_height() - txt.get_height()) // 2))
            x += txt.get_width() + gap
        path = os.path.join(BASE_DIR, "leyenda.bgra")
        with open(path, "wb") as f:
            f.write(pg.image.tostring(surf, "BGRA"))
        return path, surf.get_width(), surf.get_height()

    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            paths = FONT_BOLD_PATHS if bold else FONT_PATHS
            path = next((p for p in paths if os.path.exists(p)), None)
            self.fonts[key] = self.pg.font.Font(path, max(8, int(size * self.s)))
        return self.fonts[key]

    # --- datos ---
    def set_items(self, data):
        items = [d for d in data if isinstance(d, dict) and d.get("enlace")]
        self.items = items
        self.sel = min(self.sel, max(0, len(items) - 1))
        threading.Thread(target=self._thumbs_worker, args=(list(items),), daemon=True).start()

    def _thumbs_worker(self, items):
        for it in items:
            try:
                download_thumb(it["enlace"])
            except Exception:
                pass

    def start_fetch(self):
        if self.fetching:
            return
        self.fetching = True
        self.status = "Actualizando…"
        self.fetch_result = None

        def work():
            try:
                data = json.loads(http_get(url_avisos()).decode("utf-8"))
                if not isinstance(data, list):
                    raise ValueError("formato inesperado")
                self.fetch_result = ("ok", data)
            except Exception as e:
                self.fetch_result = ("err", str(e))

        threading.Thread(target=work, daemon=True).start()

    def poll_fetch(self):
        if self.fetch_result is None:
            return
        kind, val = self.fetch_result
        self.fetch_result = None
        self.fetching = False
        if kind == "ok":
            save_cache(val)
            self.set_items(val)
            self.status = "%d avisos" % len(self.items)
        else:
            self.status = "Sin conexión (datos guardados)" if self.items else "Error: " + val[:60]

    # --- reproducción ---
    def play(self, idx):
        if self.resolving or self.proc or not (0 <= idx < len(self.items)):
            return
        it = self.items[idx]
        self.playing_title = it.get("titulo", "")
        res = {"done": False, "ok": None, "err": None, "cancel": False}

        def work():
            try:
                res["ok"] = resolve_stream(it["enlace"])
            except Exception as e:
                res["err"] = str(e) or e.__class__.__name__
            res["done"] = True

        threading.Thread(target=work, daemon=True).start()
        self.resolving = res

    def poll_play(self):
        if self.resolving and self.resolving["done"]:
            res, self.resolving = self.resolving, None
            if res["cancel"]:
                return
            if res["err"]:
                self.error_text = "No se pudo cargar el vídeo: " + res["err"]
                self.error_until = time.time() + 5
                return
            video, audio = res["ok"]
            try:
                self.proxy = RangeProxy([u for u in (video, audio) if u])
                video = self.proxy.local_url(0)
                audio = self.proxy.local_url(1) if audio else None
            except Exception:
                self.proxy = None  # sin proxy se usan las URLs directas (más lentas)
            os.makedirs(BASE_DIR, exist_ok=True)
            conf = os.path.join(BASE_DIR, "mpv-input.conf")
            with open(conf, "w", encoding="utf-8") as f:
                f.write(MPV_INPUT)
            cmd = ["mpv", "--no-config", "--fs", "--input-conf=" + conf,
                   "--osd-level=0", "--hr-seek=no", "--cache=yes",
                   "--cache-secs=600", "--demuxer-max-bytes=400MiB", "--demuxer-max-back-bytes=200MiB",
                   "--demuxer-readahead-secs=600", "--network-timeout=15", "--input-ipc-server=" + MPV_SOCK,
                   "--force-media-title=" + self.playing_title]
            if audio:
                cmd.append("--audio-file=" + audio)
            cmd.append(video)
            try:
                os.remove(MPV_SOCK)
            except OSError:
                pass
            global LINK
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            LINK = MpvLink(MPV_SOCK, self.build_legend)
        if self.proc and self.quit_again and time.time() - self.quit_at > 0.15:
            self.quit_again = False
            mpv_cmd("quit")  # a veces la primera orden no basta y hace falta repetirla
        if self.proc and self.quit_at and time.time() - self.quit_at > 1.0 and self.proc.poll() is None:
            self.proc.kill()  # respaldo si mpv no cierra a tiempo
        if self.proc and self.proc.poll() is not None:
            dbg("mpv terminado")
            self.proc = None
            self.quit_at = 0.0
            self.quit_again = False
            if LINK:
                LINK.close()
                LINK = None
            if self.proxy:
                self.proxy.close()
                self.proxy = None
            dbg("limpieza hecha")
            try:  # al cerrar mpv el foco pasa a EmulationStation: se recupera
                subprocess.Popen("xdotool search --pid %d | xargs -r -n1 -I{} sh -c "
                                 "'xdotool windowmap {}; xdotool windowraise {}; xdotool windowactivate {}'" % os.getpid(),
                                 shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def quit_video(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.kill()  # equivale a cerrar la ventana a la fuerza
            except OSError:
                pass
        if not self.quit_at:
            self.quit_at = time.time()
            self.quit_again = True

    def cancel_play(self):
        if self.resolving:
            self.resolving["cancel"] = True
            self.resolving = None

    @property
    def busy(self):
        return bool(self.resolving or self.proc)

    # --- navegación ---
    def cols(self):
        return 3 if self.w / self.h > 1.4 else 2

    def move(self, dx, dy):
        if not self.items:
            return
        n = self.sel + dx + dy * self.cols()
        self.sel = max(0, min(len(self.items) - 1, n))
        self.ensure_visible()

    def geometry(self):
        s = self.s
        m, gap = int(48 * s), int(28 * s)
        top, bottom = int(120 * s), int(56 * s)
        cols = self.cols()
        cw = (self.w - 2 * m - gap * (cols - 1)) // cols
        th = cw * 9 // 16
        title_h = self.font(26, True).get_linesize() * 2 + int(18 * s)
        return m, gap, top, bottom, cols, cw, th, title_h

    def card_rect(self, i):
        m, gap, top, bottom, cols, cw, th, title_h = self.geometry()
        ch = th + title_h
        x = m + (i % cols) * (cw + gap)
        y = top + (i // cols) * (ch + gap) - int(self.scroll)
        return self.pg.Rect(x, y, cw, ch)

    def update_scroll_limits(self):
        m, gap, top, bottom, cols, cw, th, title_h = self.geometry()
        ch = th + title_h
        rows = (len(self.items) + cols - 1) // cols
        total = rows * (ch + gap) - gap
        self.max_scroll = max(0.0, total - (self.h - top - bottom))
        self.scroll = max(0.0, min(self.max_scroll, self.scroll))

    def ensure_visible(self):
        self.update_scroll_limits()
        m, gap, top, bottom, cols, cw, th, title_h = self.geometry()
        r = self.card_rect(self.sel)
        view_bottom = self.h - bottom
        if r.top < top:
            self.scroll += r.top - top
        elif r.bottom > view_bottom:
            self.scroll += r.bottom - view_bottom
        self.scroll = max(0.0, min(self.max_scroll, self.scroll))

    def scroll_by(self, px):
        self.update_scroll_limits()
        self.scroll = max(0.0, min(self.max_scroll, self.scroll + px))

    def hover(self, pos):
        for i in range(len(self.items)):
            if self.card_rect(i).collidepoint(pos):
                return i
        return None

    # --- dibujo ---
    def wrap(self, font, text, width, max_lines=2):
        words, lines, cur = text.split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if font.size(t)[0] <= width or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            last = lines[-1]
            while last and font.size(last + "…")[0] > width:
                last = last[:-1]
            lines[-1] = last.rstrip() + "…"
        return lines

    def get_thumb(self, url, w, h):
        key = (url, w, h)
        if key in self.thumbs:
            return self.thumbs[key]
        path = thumb_path(url)
        if not os.path.exists(path):
            return None
        try:
            img = self.pg.image.load(path)
            iw, ih = img.get_size()
            ch = iw * 9 // 16  # recorta las barras negras de hqdefault (4:3)
            img = img.subsurface((0, (ih - ch) // 2, iw, ch))
            img = self.pg.transform.smoothscale(img, (w, h))
        except Exception:
            img = None
        self.thumbs[key] = img
        return img

    def draw(self):
        pg, s = self.pg, self.s
        self.draw_background()
        self.update_scroll_limits()
        m, gap, top, bottom, cols, cw, th, title_h = self.geometry()
        self.glow_text("★ ARCADES RETROAL · AVISOS ★", 44, YELLOW, MAGENTA, m, int(26 * s))
        self.screen.set_clip(pg.Rect(0, top - int(6 * s), self.w, self.h - top - bottom + int(6 * s)))
        f_title = self.font(26, True)
        for i, it in enumerate(self.items):
            r = self.card_rect(i)
            if r.bottom < top or r.top > self.h - bottom:
                continue
            selected = i == self.sel
            self.neon_rect(r, PANEL, ACCENT if selected else PANEL_BORDER, 5 if selected else 2)
            pad = int(6 * s)
            img = self.get_thumb(it["enlace"], cw - 2 * pad, th - pad)
            tr = pg.Rect(r.x + pad, r.y + pad, cw - 2 * pad, th - pad)
            if img:
                self.screen.blit(img, tr)
            else:
                pg.draw.rect(self.screen, (30, 30, 70), tr)
            # icono de reproducir
            cx, cy, rad = tr.centerx, tr.centery, int(34 * s)
            pg.draw.circle(self.screen, (0, 0, 0), (cx, cy), rad)
            pg.draw.circle(self.screen, ACCENT if selected else TEXT, (cx, cy), rad, int(3 * s))
            pg.draw.polygon(self.screen, ACCENT if selected else TEXT,
                            [(cx - rad // 3, cy - rad // 2), (cx - rad // 3, cy + rad // 2), (cx + rad // 2, cy)])
            ty = r.y + th + int(8 * s)
            for line in self.wrap(f_title, it.get("titulo", ""), cw - 2 * int(14 * s)):
                self.screen.blit(f_title.render(line, True, YELLOW if selected else TEXT), (r.x + int(14 * s), ty))
                ty += f_title.get_linesize()
        self.screen.set_clip(None)
        if not self.items:
            self.screen.blit(self.font(30).render(self.status, True, MUTED), (m, top + int(20 * s)))
        if self.max_scroll > 0:
            view = self.h - top - bottom
            bar_h = max(int(40 * s), int(view * view / (view + self.max_scroll)))
            bar_y = top + int((view - bar_h) * self.scroll / self.max_scroll)
            pg.draw.rect(self.screen, ACCENT, (self.w - int(14 * s), bar_y, int(6 * s), bar_h), border_radius=3)
        f_foot = self.font(21)
        self.draw_hints([("updownleftright", "Mover"), ("b", "Reproducir"),
                         ("a", "Salir"), ("start", "Actualizar")], m, self.h - int(44 * s), f_foot)
        st = f_foot.render(self.status, True, MUTED)
        self.screen.blit(st, (self.w - m - st.get_width(), self.h - int(40 * s)))
        self.draw_scanlines()
        if self.busy or time.time() < self.error_until:
            self.draw_overlay()

    def draw_overlay(self):
        pg, s = self.pg, self.s
        veil = pg.Surface((self.w, self.h), pg.SRCALPHA)
        veil.fill((0, 0, 0, 200))
        self.screen.blit(veil, (0, 0))
        if self.resolving:
            dots = "." * (int(time.time() * 2) % 4)
            lines = ["Cargando vídeo" + dots, self.playing_title]
        elif self.proc:
            lines = ["Reproduciendo…", self.playing_title]
        else:
            lines = [self.error_text]
        y = self.h // 2 - int(40 * s)
        for i, text in enumerate(lines):
            f = self.font(44 if i == 0 else 30, i == 0)
            img = f.render(self.fit(f, text, self.w - int(120 * s)), True, TEXT if i == 0 else MUTED)
            self.screen.blit(img, ((self.w - img.get_width()) // 2, y))
            y += img.get_height() + int(14 * s)

    def fit(self, font, text, width):
        while text and font.size(text)[0] > width:
            text = text[:-2] + "…" if not text.endswith("…") else text[:-2] + "…"
        return text


def dbg(msg):
    with open("/tmp/avisos.log", "a") as f:
        f.write("%.3f %s\n" % (time.time(), msg))


def main():
    args = sys.argv[1:]
    shot = args[args.index("--shot") + 1] if "--shot" in args else None
    size = None
    if "--size" in args:
        w, h = args[args.index("--size") + 1].split("x")
        size = (int(w), int(h))

    os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
    import pygame

    pygame.init()
    pygame.font.init()
    pygame.joystick.init()
    if shot:
        screen = pygame.Surface(size or (1920, 1080))
    else:
        screen = pygame.display.set_mode(size or (0, 0), 0 if size else pygame.FULLSCREEN)
        pygame.display.set_caption("Retroal Avisos")

    pads = []
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        pads.append(j)

    app = App(pygame, screen)
    cached = load_cache()
    if cached:
        app.set_items(cached)
        app.status = "%d avisos (guardados)" % len(app.items)
    app.start_fetch()

    if shot:
        deadline = time.time() + 20
        while time.time() < deadline and (app.fetching or not all(
                os.path.exists(thumb_path(i["enlace"])) for i in app.items) or not app.items):
            app.poll_fetch()
            time.sleep(0.2)
        app.poll_fetch()
        app.draw()
        pygame.image.save(screen, shot)
        return

    clock = pygame.time.Clock()
    last_axis_nav = 0.0
    last_seek = last_vol = 0.0
    running = True
    while running:
        clock.tick(30)
        t0 = time.time()
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
                continue
            if e.type in (pygame.JOYBUTTONDOWN, pygame.JOYBUTTONUP):
                dbg("evento boton %s %s proc=%s" % (e.type, e.button, bool(app.proc)))
            if app.proc:
                if LINK and e.type in (pygame.JOYHATMOTION, pygame.JOYBUTTONDOWN, pygame.JOYAXISMOTION):
                    LINK.touch()
                if e.type == pygame.JOYHATMOTION:
                    if e.value[0]:
                        mpv_cmd("seek", 10 * e.value[0], "relative+keyframes")
                    if e.value[1]:
                        mpv_cmd("add", "volume", 5 * e.value[1])
                elif e.type == pygame.JOYBUTTONDOWN:
                    if e.button in (2, 5):
                        mpv_cmd("seek", 60 if e.button == 5 else -60, "relative+keyframes")
                    elif e.button in (0, 7):
                        mpv_cmd("cycle", "pause")
                    elif e.button in (1, 6):
                        dbg("B recibido")
                        app.quit_video()
                continue  # mpv tiene el control mientras reproduce
            if app.resolving:
                if (e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_q)) or \
                        (e.type == pygame.JOYBUTTONDOWN and e.button == 1):
                    app.cancel_play()
                continue
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif e.key == pygame.K_LEFT:
                    app.move(-1, 0)
                elif e.key == pygame.K_RIGHT:
                    app.move(1, 0)
                elif e.key == pygame.K_UP:
                    app.move(0, -1)
                elif e.key == pygame.K_DOWN:
                    app.move(0, 1)
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    app.play(app.sel)
                elif e.key == pygame.K_F5:
                    app.start_fetch()
            elif e.type == pygame.JOYHATMOTION:
                if e.value != (0, 0):
                    app.move(e.value[0], -e.value[1])
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button == 1:
                    running = False
                elif e.button == 0:
                    app.play(app.sel)
                elif e.button in (6, 7):
                    app.start_fetch()
            elif e.type == pygame.JOYAXISMOTION:
                now = time.time()
                if abs(e.value) > 0.7 and now - last_axis_nav > 0.25 and e.axis in (0, 1):
                    last_axis_nav = now
                    sign = 1 if e.value > 0 else -1
                    app.move(sign if e.axis == 0 else 0, sign if e.axis == 1 else 0)
            elif e.type == pygame.MOUSEMOTION:
                i = app.hover(e.pos)
                if i is not None:
                    app.sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                i = app.hover(e.pos)
                if i is not None:
                    app.sel = i
                    app.play(i)
            elif e.type == pygame.MOUSEWHEEL:
                app.scroll_by(-e.y * 120 * app.s)

        if app.proc:
            if LINK:
                LINK.update_overlay()
            now = time.time()
            for j in pads:
                if j.get_numaxes() < 2:
                    continue
                ax, ay = j.get_axis(0), j.get_axis(1)
                if abs(ax) > 0.6 and now - last_seek > 0.6:
                    mpv_cmd("seek", 10 if ax > 0 else -10, "relative+keyframes")
                    last_seek = now
                if abs(ay) > 0.6 and now - last_vol > 0.3:
                    mpv_cmd("add", "volume", -5 if ay > 0 else 5)
                    last_vol = now

        app.poll_fetch()
        app.poll_play()
        if not app.proc:
            app.draw()
            pygame.display.flip()
        else:
            dt = time.time() - t0
            if dt > 0.15:
                dbg("bucle lento %.2f" % dt)

    if app.proc:
        app.proc.terminate()
    pygame.quit()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Grabaciones de partidas de Batocera (pygame + mpv) en dos pestañas: las de RetroArch
(/userdata/screenshots) y las hechas con el port "Grabar video" (/userdata/videos_ffmpeg).
Muestra el nombre del juego, una imagen y la fecha, y las reproduce."""
import glob
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import token_urlsafe
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # segno (generador de QR) va junto al script

VIDEOS_DIR = os.environ.get("RETROAL_VIDEOS_DIR", "/userdata/screenshots")
FFMPEG_DIR = os.environ.get("RETROAL_VIDEOS_FFMPEG_DIR", "/userdata/videos_ffmpeg")
TABS = [("RETROARCH", VIDEOS_DIR), ("FFMPEG", FFMPEG_DIR)]
ROMS_DIR = os.environ.get("RETROAL_ROMS_DIR", "/userdata/roms")
BASE_DIR = os.environ.get("RETROAL_GRAB_DIR", "/userdata/system/retroal-grabaciones")
THUMB_DIR = os.path.join(BASE_DIR, "thumbs")
NAMES_FILE = os.path.join(BASE_DIR, "juegos.json")
MPV_SOCK = os.path.join(BASE_DIR, "mpv.sock")
EXTENSIONS = (".mkv", ".mp4", ".avi", ".webm")
NAME_RE = re.compile(r"^(?P<rom>.+)-(?P<d>\d{6})-(?P<t>\d{6})$")
FF_RE = re.compile(r"^(?P<nombre>.*?)(?: \((?P<juego>.+)\))? (?P<d>\d{8})-(?P<t>\d{6})$")  # "Nombre (Juego) AAAAMMDD-HHMMSS"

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


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_json(path, data):
    try:
        os.makedirs(BASE_DIR, exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(path + ".tmp", path)
    except OSError:
        pass


def parse_video(path):
    """Devuelve (rom, datetime) a partir de nombres tipo 'cninja-261209-100612.mkv'."""
    stem = os.path.splitext(os.path.basename(path))[0]
    m = NAME_RE.match(stem)
    if m:
        try:
            return m.group("rom"), datetime.strptime(m.group("d") + m.group("t"), "%y%m%d%H%M%S")
        except ValueError:
            pass
    return stem, datetime.fromtimestamp(os.path.getmtime(path))


def parse_ffmpeg(path):
    """Devuelve (juego, nombre del vídeo, datetime) de un vídeo hecho con el port Grabar video."""
    stem = os.path.splitext(os.path.basename(path))[0]
    m = FF_RE.match(stem)
    if m:
        try:
            when = datetime.strptime(m.group("d") + m.group("t"), "%Y%m%d%H%M%S")
            return m.group("juego") or "Sin juego", m.group("nombre") or stem, when
        except ValueError:
            pass
    return "Sin juego", stem, datetime.fromtimestamp(os.path.getmtime(path))


def scan_videos(tab=0):
    items = []
    for path in glob.glob(os.path.join(TABS[tab][1], "*")):
        if not path.lower().endswith(EXTENSIONS):
            continue
        try:
            if tab == 1:
                rom, label, when = parse_ffmpeg(path)
            else:
                (rom, when), label = parse_video(path), ""
            size = os.path.getsize(path)
        except OSError:
            continue
        items.append({"path": path, "rom": rom, "when": when, "size": size, "title": rom, "dur": None,
                      "label": label})
    items.sort(key=lambda i: i["when"], reverse=True)
    return items


def resolve_titles(roms):
    """Busca nombre y logo (<marquee>) de cada rom en los gamelist.xml. Se guardan en caché."""
    names = load_json(NAMES_FILE)
    pending = {r for r in roms if not isinstance(names.get(r), dict)}
    if pending:
        for gl in sorted(glob.glob(os.path.join(ROMS_DIR, "*", "gamelist.xml"))):
            if not pending:
                break
            try:
                root = ET.parse(gl).getroot()
            except (ET.ParseError, OSError):
                continue
            for g in root.iter("game"):
                p = g.findtext("path") or ""
                rom = os.path.splitext(os.path.basename(p))[0]
                name = (g.findtext("name") or "").strip()
                if rom in pending and name:
                    logo = ""
                    for tag in ("marquee", "wheel", "logo"):
                        rel = (g.findtext(tag) or "").strip()
                        cand = os.path.normpath(os.path.join(os.path.dirname(gl), rel)) if rel else ""
                        if cand and os.path.exists(cand):
                            logo = cand
                            break
                    names[rom] = {"name": name, "logo": logo}
                    pending.discard(rom)
        save_json(NAMES_FILE, names)
    return names


def resolve_logos(nombres):
    """Logo (<marquee>) de cada juego buscándolo por su nombre en los gamelist.xml (caché en juegos.json)."""
    cache = load_json(NAMES_FILE)
    pending = {n for n in nombres if ("n:" + n) not in cache}
    if pending:
        por_nombre = {n.lower(): n for n in pending}
        for gl in sorted(glob.glob(os.path.join(ROMS_DIR, "*", "gamelist.xml"))):
            if not por_nombre:
                break
            try:
                root = ET.parse(gl).getroot()
            except (ET.ParseError, OSError):
                continue
            for g in root.iter("game"):
                clave = (g.findtext("name") or "").strip().lower()
                if clave not in por_nombre:
                    continue
                logo = ""
                for tag in ("marquee", "wheel", "logo"):
                    rel = (g.findtext(tag) or "").strip()
                    cand = os.path.normpath(os.path.join(os.path.dirname(gl), rel)) if rel else ""
                    if cand and os.path.exists(cand):
                        logo = cand
                        break
                cache["n:" + por_nombre.pop(clave)] = logo
        for n in pending:
            cache.setdefault("n:" + n, "")
        save_json(NAMES_FILE, cache)
    return {n: cache.get("n:" + n, "") for n in nombres}


def probe_duration(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=15)
        return float(out.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def probe_codec(path, kind):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", kind + ":0", "-show_entries", "stream=codec_name",
             "-of", "csv=p=0", path], capture_output=True, text=True, timeout=15)
        return out.stdout.strip().split("\n")[0].strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def thumb_path(item):
    return os.path.join(THUMB_DIR, "%s-%d.jpg" % (os.path.splitext(os.path.basename(item["path"]))[0], item["size"]))


def make_thumb(item):
    out = thumb_path(item)
    if os.path.exists(out):
        return
    os.makedirs(THUMB_DIR, exist_ok=True)
    dur = item.get("dur") or 0
    at = max(1.0, min(dur * 0.3, 60.0)) if dur > 2 else 0
    tmp = out + ".tmp.jpg"
    try:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", "%.1f" % at, "-i", item["path"],
             "-frames:v", "1", "-vf", "scale=640:-2", tmp],
            stdin=subprocess.DEVNULL, timeout=30)
        if os.path.exists(tmp):
            os.replace(tmp, out)
    except (OSError, subprocess.SubprocessError):
        pass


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


def local_ip():
    for target in ("10.255.255.255", "192.168.0.1", "8.8.8.8"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
                sk.connect((target, 9))
                ip = sk.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
        except OSError:
            continue
    return None


class ShareServer:
    """Sirve un único vídeo por HTTP, bajo una ruta con token aleatorio, para descargarlo desde el móvil."""

    def __init__(self, path):
        self.path = path
        self.token = token_urlsafe(12)
        self.name = os.path.basename(path)
        self.downloads = 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.split("?")[0] != "/%s/%s" % (outer.token, quote(outer.name)):
                    self.send_error(404)
                    return
                try:
                    size = os.path.getsize(outer.path)
                    self.send_response(200)
                    self.send_header("Content-Type", "video/x-matroska" if outer.name.endswith(".mkv") else "application/octet-stream")
                    self.send_header("Content-Length", str(size))
                    self.send_header("Content-Disposition", 'attachment; filename="%s"' % outer.name)
                    self.end_headers()
                    with open(outer.path, "rb") as f:
                        while True:
                            chunk = f.read(1 << 20)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                    outer.downloads += 1
                except (OSError, ConnectionError):
                    pass

        self.httpd = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        ip = local_ip()
        self.url = "http://%s:%d/%s/%s" % (ip, self.port, self.token, quote(self.name)) if ip else None
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def mpv_cmd(*args):
    if LINK:
        LINK.touch()
        LINK.send(*args)


class App:
    def __init__(self, pg, screen):
        self.pg = pg
        self.screen = screen
        self.w, self.h = screen.get_size()
        self.s = self.h / 1080.0
        self.fonts = {}
        self.items = []
        self.tab = 0
        self.gen = 0  # cambia al cambiar de pestaña para descartar el trabajo en segundo plano de la anterior
        self.tab_rects = {}
        self.thumbs = {}
        self.sel = 0
        self.groups = []
        self.hscroll = {}  # desplazamiento horizontal de cada juego
        self.data_lock = threading.RLock()
        self.scroll = 0.0
        self.max_scroll = 0.0
        self.status = "Buscando grabaciones…"
        self.loading = False
        self.proc = None
        self.quit_at = 0.0
        self.quit_again = False
        self.playing_title = ""
        self.error_until = 0.0
        self.error_text = ""
        self.confirm = None  # vídeos pendientes de confirmar su borrado
        self.confirm_yes = False  # opción activa: False (cancelar), True (eliminar) o "multi" (elegir varios)
        self.sel_mode = False  # modo de selección múltiple
        self.marked = set()  # rutas marcadas en el modo de selección
        self.confirm_rects = {}
        self.share = None  # ShareServer activo mientras se muestra el QR
        self.share_item = None

    # --- enviar al móvil ---
    def start_share(self, idx):
        if self.proc or self.share_item or not (0 <= idx < len(self.items)):
            return
        self.share_item = self.items[idx]
        if self.share_item["path"].lower().endswith(".mp4"):
            self.share = None
            self.share_temp = None
            self.share_rects = {}
            self._qr = None
            self.open_share(self.share_item["path"], None)  # ya es mp4: no hay nada que elegir ni convertir
            return
        self.share = None
        self.share_stage = "choose"  # choose -> (converting) -> qr
        self.share_mp4 = False
        self.share_temp = None
        self.share_rects = {}
        self._qr = None

    def accept_share_choice(self):
        item = self.share_item
        if not self.share_mp4:
            self.open_share(item["path"], None)
            return
        self.share_stage = "converting"
        self.convert_started = time.time()
        self.convert_result = None
        self.convert_proc = None
        threading.Thread(target=self._convert, args=(item["path"],), daemon=True).start()

    def _convert(self, src):
        tmp_dir = os.path.join(BASE_DIR, "tmp")
        dst = os.path.join(tmp_dir, os.path.splitext(os.path.basename(src))[0] + ".mp4")
        try:
            os.makedirs(tmp_dir, exist_ok=True)
            for old in glob.glob(os.path.join(tmp_dir, "*")):
                os.remove(old)
            # Solo se recodifica lo que un mp4 no admite tal cual (H.264 y AAC se copian sin pérdida)
            vc = "copy" if probe_codec(src, "v") == "h264" else "libx264"
            ac = "copy" if probe_codec(src, "a") in ("aac", "") else "aac"
            cmd = ["ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-c:v", vc]
            if vc == "libx264":
                cmd += ["-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]
            cmd += ["-c:a", ac, "-movflags", "+faststart", dst]
            self.convert_proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            rc = self.convert_proc.wait()
            if self.share_stage != "converting":  # cancelado por el usuario
                raise OSError("cancelado")
            if rc != 0 or not os.path.exists(dst):
                raise OSError("ffmpeg falló")
            self.convert_result = (dst, None)
        except (OSError, subprocess.SubprocessError) as e:
            try:
                os.remove(dst)
            except OSError:
                pass
            self.convert_result = (None, str(e))

    def poll_share(self):
        if self.share_item and self.share_stage == "converting" and self.convert_result:
            (dst, err), self.convert_result = self.convert_result, None
            if err:
                self.error_text = "No se pudo convertir a MP4: " + err
                self.error_until = time.time() + 5
                self.stop_share()
            else:
                self.open_share(dst, dst)

    def open_share(self, path, temp):
        try:
            self.share = ShareServer(path)
        except OSError as e:
            self.error_text = "No se pudo compartir: " + (e.strerror or str(e))
            self.error_until = time.time() + 5
            if temp:
                try:
                    os.remove(temp)
                except OSError:
                    pass
            self.share_item = None
            return
        self.share_temp = temp
        self.share_stage = "qr"
        self._qr = None

    def stop_share(self):
        stage = getattr(self, "share_stage", None)
        self.share_stage = None  # avisa al hilo de conversión de que se canceló
        if stage == "converting" and getattr(self, "convert_proc", None):
            try:
                self.convert_proc.kill()
            except OSError:
                pass
        if self.share:
            self.share.close()
        if getattr(self, "share_temp", None):
            try:
                os.remove(self.share_temp)
            except OSError:
                pass
        self.share = self.share_item = self.share_temp = None
        self._qr = None
    def draw_share_choose(self, box, y):
        pg, s = self.pg, self.s
        img = self.font(28).render("¿En qué formato quieres enviarlo?", True, TEXT)
        self.screen.blit(img, (box.centerx - img.get_width() // 2, y + int(20 * s)))
        self.share_rects = {}
        bw, bh = int(400 * s), int(130 * s)
        by = y + int(90 * s)
        for key, title, sub, x in ((False, "MKV", "Tal cual, sin convertir", box.centerx - bw - int(20 * s)),
                                   (True, "MP4", "Convertido (compatible con iPhone)", box.centerx + int(20 * s))):
            r = pg.Rect(x, by, bw, bh)
            self.share_rects[key] = r
            active = self.share_mp4 == key
            if active:
                pg.draw.rect(self.screen, ACCENT, r)
            pg.draw.rect(self.screen, ACCENT, r, width=int(3 * s))
            c = (0, 0, 0) if active else ACCENT
            t1 = self.font(44, True).render(title, True, c)
            self.screen.blit(t1, (r.centerx - t1.get_width() // 2, r.y + int(18 * s)))
            f = self.font(20)
            t2 = f.render(self.fit(f, sub, bw - int(20 * s)), True, c)
            self.screen.blit(t2, (r.centerx - t2.get_width() // 2, r.y + int(84 * s)))
        self.draw_hints([("leftright", "Elegir"), ("b", "Aceptar"), ("a", "Cancelar")],
                        box.x + int(30 * s), box.bottom - int(46 * s), self.font(21))

    def qr_matrix(self):
        if getattr(self, "_qr", None) is None and self.share and self.share.url:
            try:
                import segno
                self._qr = [list(r) for r in segno.make(self.share.url, error="m").matrix]
            except Exception:
                self._qr = []
        return self._qr or []

    def draw_share(self):
        pg, s = self.pg, self.s
        veil = pg.Surface((self.w, self.h), pg.SRCALPHA)
        veil.fill((0, 0, 0, 225))
        self.screen.blit(veil, (0, 0))
        it, sh = self.share_item, self.share
        stage = self.share_stage
        bw = min(self.w - int(80 * s), int(1100 * s))
        bh = min(self.h - int(60 * s), int(660 * s) if stage == "qr" else int(520 * s))
        box = pg.Rect(0, 0, bw, bh)
        box.center = (self.w // 2, self.h // 2)
        self.neon_rect(box, (8, 4, 26), ACCENT, 4)
        f1, f2, f3 = self.font(40, True), self.font(28), self.font(24)
        y = box.y + int(26 * s)
        for text, f, c in (("ENVIAR AL MÓVIL", f1, YELLOW), (it["title"] + "  ·  " + it["when"].strftime("%d/%m/%Y %H:%M"), f2, ACCENT)):
            img = f.render(self.fit(f, text, bw - int(60 * s)), True, c)
            self.screen.blit(img, (box.centerx - img.get_width() // 2, y))
            y += img.get_height() + int(8 * s)
        if stage == "choose":
            self.draw_share_choose(box, y)
            return
        if stage == "converting":
            dots = "." * (int(time.time() * 2) % 4)
            img = self.font(36, True).render("Convirtiendo a MP4" + dots, True, TEXT)
            self.screen.blit(img, (box.centerx - self.font(36, True).size("Convirtiendo a MP4...")[0] // 2, y + int(80 * s)))
            msg = "Espera un momento… (%d s)" % (time.time() - self.convert_started)
            img = f3.render(msg, True, MUTED)
            self.screen.blit(img, (box.centerx - img.get_width() // 2, y + int(150 * s)))
            self.draw_hints([("b", "Cancelar")], box.x + int(30 * s), box.bottom - int(46 * s), self.font(21))
            return

        m = self.qr_matrix()
        qr_area = min(box.bottom - y - int(190 * s), int(440 * s))
        if m:
            n = len(m) + 8  # 4 módulos de zona de silencio por lado
            cell = max(2, int(qr_area // n))
            side = cell * n
            qx, qy = box.centerx - side // 2, y + int(6 * s)
            pg.draw.rect(self.screen, (255, 255, 255), (qx, qy, side, side))
            for r, row in enumerate(m):
                for c, v in enumerate(row):
                    if v:
                        pg.draw.rect(self.screen, (0, 0, 0), (qx + (c + 4) * cell, qy + (r + 4) * cell, cell, cell))
            y = qy + side + int(14 * s)
        else:
            msg = "No se detecta la red local (¿sin Wi-Fi/Ethernet?)"
            img = f2.render(msg, True, (255, 120, 120))
            self.screen.blit(img, (box.centerx - img.get_width() // 2, y + int(80 * s)))
            y += int(200 * s)
        lines = ["Escanea el QR con la cámara del móvil (misma red Wi-Fi)",
                 "Descargas completadas: %d" % sh.downloads]
        if self.share_temp:
            lines.append("El MP4 es temporal: se borrará al cerrar este QR.")
        for text, c in zip(lines, (TEXT, MUTED, YELLOW)):
            img = f3.render(self.fit(f3, text, bw - int(40 * s)), True, c)
            self.screen.blit(img, (box.centerx - img.get_width() // 2, y))
            y += img.get_height() + int(6 * s)
        self.draw_hints([("b", "Cerrar")], box.x + int(30 * s), box.bottom - int(46 * s), self.font(21))

    # --- borrado ---
    def ask_delete(self, idx):
        if self.proc or not self.items:
            return
        if self.sel_mode:
            lote = [i for i in self.items if i["path"] in self.marked]
            if not lote:
                return
            self.confirm = lote
        elif 0 <= idx < len(self.items):
            self.confirm = [self.items[idx]]
        else:
            return
        self.confirm_yes = False  # por seguridad, la opción por defecto es cancelar

    def confirm_options(self):
        return [False, True] if (self.sel_mode or len(self.confirm) > 1) else [False, True, "multi"]

    def confirm_step(self, d):
        ops = self.confirm_options()
        i = ops.index(self.confirm_yes) if self.confirm_yes in ops else 0
        self.confirm_yes = ops[max(0, min(len(ops) - 1, i + d))]

    def toggle_mark(self, idx):
        if not (0 <= idx < len(self.items)):
            return
        path = self.items[idx]["path"]
        self.marked ^= {path}

    def exit_select(self):
        self.sel_mode = False
        self.marked.clear()

    def activate(self, idx):
        if self.sel_mode:
            self.toggle_mark(idx)
        else:
            self.play(idx)

    def answer_delete(self, key):
        lote, self.confirm = self.confirm, None
        if key == "multi":
            self.sel_mode = True
            self.marked = {lote[0]["path"]}
            return
        if not (key and lote):
            return
        borrados, fallos = [], 0
        for item in lote:
            try:
                os.remove(item["path"])
            except OSError as e:
                fallos += 1
                self.error_text = "No se pudo eliminar: " + (e.strerror or str(e))
                continue
            borrados.append(item)
            try:
                os.remove(thumb_path(item))
            except OSError:
                pass
        if fallos:
            self.error_until = time.time() + 5
        if self.sel_mode:
            self.exit_select()
        gone = {id(i) for i in borrados}
        self.set_items([i for i in self.items if id(i) not in gone], None)
        self.status = "%d grabaciones" % len(self.items)
        self.ensure_visible()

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
    def set_items(self, items, keep):
        """Agrupa los vídeos por juego (el juego con la grabación más reciente primero)."""
        order, by_rom = [], {}
        for it in items:
            g = by_rom.get(it["rom"])
            if g is None:
                g = by_rom[it["rom"]] = {"rom": it["rom"], "title": it["title"], "logo": it.get("logo", ""), "items": []}
                order.append(g)
            g["items"].append(it)
        flat = []
        for gi, g in enumerate(order):
            for ci, it in enumerate(g["items"]):
                it["gi"], it["ci"], it["idx"] = gi, ci, len(flat)
                flat.append(it)
        with self.data_lock:
            sel = next((it["idx"] for it in flat if it["path"] == keep), min(self.sel, max(0, len(flat) - 1)))
            self.groups, self.items, self.sel = order, flat, sel
        self.ensure_visible()

    def reload(self):
        """Escanea la carpeta y completa nombres, logos, duraciones e imágenes en segundo plano."""
        if self.loading:
            return
        self.loading = True
        items = scan_videos(self.tab)
        carpeta = TABS[self.tab][1]
        if not os.path.isdir(carpeta):
            self.status = "No existe " + carpeta
        else:
            self.status = "%d grabaciones" % len(items)
        keep = self.items[self.sel]["path"] if self.items else None
        self.thumbs.clear()
        self.set_items(items, keep)
        threading.Thread(target=self._worker, args=(items, self.gen, self.tab), daemon=True).start()

    def switch_tab(self, d):
        if self.proc or self.share_item or self.confirm:
            return
        self.exit_select()
        self.tab = (self.tab + d) % len(TABS)
        self.gen += 1
        self.loading = False
        self.sel, self.scroll = 0, 0.0
        self.hscroll = {}
        self.items, self.groups = [], []
        self.reload()

    def _worker(self, items, gen, tab):
        try:
            if tab == 1:
                logos = resolve_logos({it["rom"] for it in items})
                for it in items:
                    it["logo"] = logos.get(it["rom"], "")
            else:
                names = resolve_titles({it["rom"] for it in items})
                for it in items:
                    info = names.get(it["rom"])
                    if isinstance(info, dict):
                        it["title"], it["logo"] = info.get("name") or it["rom"], info.get("logo", "")
            if gen != self.gen:
                return
            alive = [i for i in items if i in self.items]
            keep = self.items[self.sel]["path"] if self.items else None
            self.set_items(alive, keep)
            for it in items:
                if gen != self.gen:
                    return
                it["dur"] = probe_duration(it["path"])
                make_thumb(it)
        finally:
            if gen == self.gen:
                self.loading = False

    # --- reproducción ---
    def play(self, idx):
        if self.proc or not (0 <= idx < len(self.items)):
            return
        it = self.items[idx]
        if not os.path.exists(it["path"]):
            self.error_text = "No se encuentra el fichero"
            self.error_until = time.time() + 4
            return
        self.playing_title = "%s · %s" % (it["title"], it["when"].strftime("%d/%m/%Y %H:%M"))
        os.makedirs(BASE_DIR, exist_ok=True)
        conf = os.path.join(BASE_DIR, "mpv-input.conf")
        with open(conf, "w", encoding="utf-8") as f:
            f.write(MPV_INPUT)
        try:
            os.remove(MPV_SOCK)
        except OSError:
            pass
        cmd = ["mpv", "--no-config", "--fs", "--input-conf=" + conf, "--osd-level=0",
               "--input-ipc-server=" + MPV_SOCK, "--force-media-title=" + self.playing_title, it["path"]]
        global LINK
        self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        LINK = MpvLink(MPV_SOCK, self.build_legend)

    def poll_play(self):
        global LINK
        if self.proc and self.quit_again and time.time() - self.quit_at > 0.15:
            self.quit_again = False
            mpv_cmd("quit")
        if self.proc and self.quit_at and time.time() - self.quit_at > 1.0 and self.proc.poll() is None:
            self.proc.kill()
        if self.proc and self.proc.poll() is not None:
            self.proc = None
            self.quit_at = 0.0
            self.quit_again = False
            if LINK:
                LINK.close()
                LINK = None
            try:  # al cerrar mpv el foco pasa a EmulationStation: se recupera
                subprocess.Popen("xdotool search --pid %d | xargs -r -n1 -I{} sh -c "
                                 "'xdotool windowmap {}; xdotool windowraise {}; xdotool windowactivate {}'" % os.getpid(),
                                 shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def quit_video(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.kill()
            except OSError:
                pass
        if not self.quit_at:
            self.quit_at = time.time()
            self.quit_again = True

    # --- navegación ---
    def move(self, dx, dy):
        """Izquierda/derecha: vídeos del mismo juego. Arriba/abajo: cambia de juego."""
        if not self.items:
            return
        cur = self.items[self.sel]
        gi, ci = cur["gi"], cur["ci"]
        if dx:
            ci = max(0, min(len(self.groups[gi]["items"]) - 1, ci + dx))
        if dy:
            gi = max(0, min(len(self.groups) - 1, gi + dy))
            ci = min(ci, len(self.groups[gi]["items"]) - 1)
        self.sel = self.groups[gi]["items"][ci]["idx"]
        self.ensure_visible()

    def geometry(self):
        s = self.s
        m, gap = int(48 * s), int(20 * s)
        top, bottom = int(120 * s), int(56 * s)
        cw = int(300 * s)
        th = cw * 9 // 16
        ch = th + self.font(20).get_linesize() * 2 + int(16 * s)
        logo_h = int(64 * s)
        head_h = logo_h + int(14 * s)
        block_h = head_h + ch + int(34 * s)
        return m, gap, top, bottom, cw, th, ch, logo_h, head_h, block_h

    def card_rect(self, it):
        m, gap, top, bottom, cw, th, ch, logo_h, head_h, block_h = self.geometry()
        x = m + it["ci"] * (cw + gap) - int(self.hscroll.get(it["gi"], 0))
        y = top + it["gi"] * block_h + head_h - int(self.scroll)
        return self.pg.Rect(x, y, cw, ch)

    def update_scroll_limits(self):
        m, gap, top, bottom, cw, th, ch, logo_h, head_h, block_h = self.geometry()
        total = len(self.groups) * block_h - int(34 * self.s)
        self.max_scroll = max(0.0, total - (self.h - top - bottom))
        self.scroll = max(0.0, min(self.max_scroll, self.scroll))

    def max_hscroll(self, gi):
        m, gap, top, bottom, cw, th, ch, logo_h, head_h, block_h = self.geometry()
        n = len(self.groups[gi]["items"])
        return max(0.0, n * (cw + gap) - gap - (self.w - 2 * m))

    def ensure_visible(self):
        if not self.items:
            return
        self.update_scroll_limits()
        m, gap, top, bottom, cw, th, ch, logo_h, head_h, block_h = self.geometry()
        it = self.items[self.sel]
        gi = it["gi"]
        block_top = top + gi * block_h - self.scroll
        block_bottom = block_top + head_h + ch
        if block_top < top:
            self.scroll += block_top - top
        elif block_bottom > self.h - bottom:
            self.scroll += block_bottom - (self.h - bottom)
        self.scroll = max(0.0, min(self.max_scroll, self.scroll))
        r = self.card_rect(it)
        hs = self.hscroll.get(gi, 0)
        if r.left < m:
            hs += r.left - m
        elif r.right > self.w - m:
            hs += r.right - (self.w - m)
        self.hscroll[gi] = max(0.0, min(self.max_hscroll(gi), hs))

    def scroll_by(self, px):
        self.update_scroll_limits()
        self.scroll = max(0.0, min(self.max_scroll, self.scroll + px))

    def scroll_h(self, pos, px):
        idx = self.hover_row(pos)
        if idx is not None:
            self.hscroll[idx] = max(0.0, min(self.max_hscroll(idx), self.hscroll.get(idx, 0) + px))

    def hover_row(self, pos):
        m, gap, top, bottom, cw, th, ch, logo_h, head_h, block_h = self.geometry()
        for gi in range(len(self.groups)):
            y = top + gi * block_h - int(self.scroll)
            if y <= pos[1] <= y + head_h + ch:
                return gi
        return None

    def hover(self, pos):
        m, gap, top, bottom, cw, th, ch, logo_h, head_h, block_h = self.geometry()
        if not (top <= pos[1] <= self.h - bottom and m <= pos[0] <= self.w - m):
            return None
        for it in self.items:
            if self.card_rect(it).collidepoint(pos):
                return it["idx"]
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

    def get_thumb(self, item, w, h):
        key = (item["path"], w, h)
        if key in self.thumbs:
            return self.thumbs[key]
        path = thumb_path(item)
        if not os.path.exists(path):
            return None
        try:
            img = self.pg.image.load(path)
            iw, ih = img.get_size()
            k = min(w / iw, h / ih)  # conserva la proporción original del vídeo
            img = self.pg.transform.smoothscale(img, (max(1, int(iw * k)), max(1, int(ih * k))))
        except Exception:
            img = None
        self.thumbs[key] = img
        return img

    def get_logo(self, g, h):
        path = g.get("logo")
        if not path:
            return None
        key = ("logo", path, h)
        if key in self.thumbs:
            return self.thumbs[key]
        try:
            img = self.pg.image.load(path)
            iw, ih = img.get_size()
            k = min(h / ih, h * 3.2 / iw)
            img = self.pg.transform.smoothscale(img, (max(1, int(iw * k)), max(1, int(ih * k))))
        except Exception:
            img = None
        self.thumbs[key] = img
        return img

    def fit(self, font, text, width):
        while text and font.size(text)[0] > width:
            text = text[:-2] + "…"
        return text

    def draw(self):
        with self.data_lock:
            self._draw()

    def _draw(self):
        pg, s = self.pg, self.s
        self.draw_background()
        self.update_scroll_limits()
        m, gap, top, bottom, cw, th, ch, logo_h, head_h, block_h = self.geometry()
        self.glow_text("★ ARCADES RETROAL · GRABACIONES ★", 44, YELLOW, MAGENTA, m, int(26 * s))
        f_tab = self.font(28, True)
        tw, tx = int(250 * s), self.w - m
        self.tab_rects = {}
        for ti in reversed(range(len(TABS))):
            tx -= tw
            r = pg.Rect(tx, int(28 * s), tw, int(56 * s))
            self.tab_rects[ti] = r
            on = ti == self.tab
            self.neon_rect(r, PANEL, ACCENT if on else PANEL_BORDER, 4 if on else 2)
            img = f_tab.render(TABS[ti][0], True, ACCENT if on else MUTED)
            self.screen.blit(img, img.get_rect(center=r.center))
            tx -= int(14 * s)
        area = pg.Rect(0, top - int(6 * s), self.w, self.h - top - bottom + int(6 * s))
        self.screen.set_clip(area)
        f_head, f_info = self.font(34, True), self.font(20)
        sel_gi = self.items[self.sel]["gi"] if self.items else -1
        for gi, g in enumerate(self.groups):
            by = top + gi * block_h - int(self.scroll)
            if by + head_h + ch < area.top or by > area.bottom:
                continue
            x = m
            logo = self.get_logo(g, logo_h)
            if logo:
                self.screen.blit(logo, (x, by + (logo_h - logo.get_height()) // 2))
                x += logo.get_width() + int(18 * s)
            name = f_head.render(g["title"], True, YELLOW if gi == sel_gi else TEXT)
            self.screen.blit(name, (x, by + (logo_h - name.get_height()) // 2))
            n = len(g["items"])
            cnt = f_info.render("%d vídeo%s" % (n, "" if n == 1 else "s"), True, MUTED)
            self.screen.blit(cnt, (x + name.get_width() + int(18 * s), by + (logo_h - cnt.get_height()) // 2))
            self.screen.set_clip(pg.Rect(m, by + head_h, self.w - 2 * m, ch).clip(area))
            for it in g["items"]:
                r = self.card_rect(it)
                if r.right < m or r.left > self.w - m:
                    continue
                selected = it["idx"] == self.sel
                col = ACCENT if selected else TEXT
                self.neon_rect(r, PANEL, ACCENT if selected else PANEL_BORDER, 4 if selected else 2)
                pad = int(5 * s)
                tr = pg.Rect(r.x + pad, r.y + pad, cw - 2 * pad, th - pad)
                pg.draw.rect(self.screen, (0, 0, 0), tr)
                img = self.get_thumb(it, tr.w, tr.h)
                if img:
                    self.screen.blit(img, img.get_rect(center=tr.center))
                cx, cy, rad = tr.centerx, tr.centery, int(24 * s)
                pg.draw.circle(self.screen, (0, 0, 0), (cx, cy), rad)
                pg.draw.circle(self.screen, col, (cx, cy), rad, int(3 * s))
                pg.draw.polygon(self.screen, col,
                                [(cx - rad // 3, cy - rad // 2), (cx - rad // 3, cy + rad // 2), (cx + rad // 2, cy)])
                if it["path"] in self.marked:
                    pg.draw.rect(self.screen, (255, 80, 80), r, width=int(6 * s))
                    mr = int(20 * s)
                    mx, my = r.right - mr - int(10 * s), r.y + mr + int(10 * s)
                    pg.draw.circle(self.screen, (255, 80, 80), (mx, my), mr)
                    pg.draw.lines(self.screen, (0, 0, 0), False,
                                  [(mx - mr // 2, my), (mx - mr // 6, my + mr // 2), (mx + mr // 2, my - mr // 2)], int(5 * s))
                ty = r.y + th + int(6 * s)
                self.screen.blit(f_info.render(it["when"].strftime("%d/%m/%Y  %H:%M"), True, col),
                                 (r.x + int(12 * s), ty))
                dur = MpvLink.fmt(it["dur"]) if it["dur"] else ""
                linea = (dur + "  " if dur and it.get("label") else dur) + it.get("label", "")
                self.screen.blit(f_info.render(self.fit(f_info, linea, cw - int(24 * s)), True, MUTED),
                                 (r.x + int(12 * s), ty + f_info.get_linesize()))
            self.screen.set_clip(area)
            hs = self.hscroll.get(gi, 0)
            ay, aw = by + head_h + th // 2, int(12 * s)
            if hs > 1:
                pg.draw.polygon(self.screen, ACCENT, [(m // 2 + aw // 2, ay - aw), (m // 2 + aw // 2, ay + aw), (m // 2 - aw // 2, ay)])
            if hs < self.max_hscroll(gi) - 1:
                ax = self.w - m // 2
                pg.draw.polygon(self.screen, ACCENT, [(ax - aw // 2, ay - aw), (ax - aw // 2, ay + aw), (ax + aw // 2, ay)])
        self.screen.set_clip(None)
        if not self.items:
            self.screen.blit(self.font(30).render(self.status, True, MUTED), (m, top + int(20 * s)))
        if self.max_scroll > 0:
            view = self.h - top - bottom
            bar_h = max(int(40 * s), int(view * view / (view + self.max_scroll)))
            bar_y = top + int((view - bar_h) * self.scroll / self.max_scroll)
            pg.draw.rect(self.screen, ACCENT, (self.w - int(14 * s), bar_y, int(6 * s), bar_h), border_radius=3)
        f_foot = self.font(21)
        if self.sel_mode:
            self.draw_hints([("updownleftright", "Mover"), ("b", "Marcar/desmarcar"), ("r", "Eliminar marcadas"),
                             ("a", "Salir de selección")], m, self.h - int(44 * s), f_foot)
            estado = "%d marcadas" % len(self.marked)
        else:
            self.draw_hints([("updownleftright", "Mover"), ("b", "Reproducir"), ("r", "Eliminar"),
                             ("y", "Enviar al móvil"), ("l", "Pestaña"), ("a", "Salir"), ("start", "Recargar")], m, self.h - int(44 * s), f_foot)
            estado = self.status
        st = f_foot.render(estado, True, MUTED)
        self.screen.blit(st, (self.w - m - st.get_width(), self.h - int(40 * s)))
        self.draw_scanlines()
        if self.proc or time.time() < self.error_until:
            self.draw_overlay()
        if self.confirm:
            self.draw_confirm()
        if self.share_item:
            self.draw_share()

    def draw_confirm(self):
        pg, s = self.pg, self.s
        veil = pg.Surface((self.w, self.h), pg.SRCALPHA)
        veil.fill((0, 0, 0, 215))
        self.screen.blit(veil, (0, 0))
        lote = self.confirm
        it = lote[0]
        bw, bh = min(self.w - int(80 * s), int(1000 * s)), int(380 * s)
        box = pg.Rect(0, 0, bw, bh)
        box.center = (self.w // 2, self.h // 2)
        self.neon_rect(box, (8, 4, 26), (255, 70, 90), 4)
        f1, f2, f3 = self.font(40, True), self.font(30), self.font(26)
        y = box.y + int(34 * s)
        if len(lote) == 1:
            lineas = (("¿Eliminar esta grabación?", f1, TEXT),
                      (it["title"], f2, ACCENT),
                      (it["when"].strftime("%d/%m/%Y  %H:%M") + "   ·   " + os.path.basename(it["path"]), f3, MUTED),
                      ("Esta acción no se puede deshacer.", f3, (255, 120, 120)))
        else:
            juegos = len({i["rom"] for i in lote})
            lineas = (("¿Eliminar %d grabaciones?" % len(lote), f1, TEXT),
                      ("de %d juego%s" % (juegos, "" if juegos == 1 else "s"), f2, ACCENT),
                      ("", f3, MUTED),
                      ("Esta acción no se puede deshacer.", f3, (255, 120, 120)))
        for text, f, c in lineas:
            img = f.render(self.fit(f, text, bw - int(60 * s)), True, c)
            self.screen.blit(img, (box.centerx - img.get_width() // 2, y))
            y += img.get_height() + int(14 * s)
        self.confirm_rects = {}
        ops = [(False, "Cancelar", ACCENT), (True, "Eliminar", (255, 80, 80)), ("multi", "Elegir varias", YELLOW)]
        ops = [o for o in ops if o[0] in self.confirm_options()]
        btn_w, btn_h, sep = int(260 * s), int(70 * s), int(20 * s)
        by = box.bottom - btn_h - int(30 * s)
        x0 = box.centerx - (len(ops) * btn_w + (len(ops) - 1) * sep) // 2
        for n, (key, label, color) in enumerate(ops):
            r = pg.Rect(x0 + n * (btn_w + sep), by, btn_w, btn_h)
            self.confirm_rects[key] = r
            active = self.confirm_yes == key
            if active:
                pg.draw.rect(self.screen, color, r)
            pg.draw.rect(self.screen, color, r, width=int(3 * s))
            img = self.font(32, True).render(label, True, (0, 0, 0) if active else color)
            self.screen.blit(img, img.get_rect(center=r.center))

    def draw_overlay(self):
        pg, s = self.pg, self.s
        veil = pg.Surface((self.w, self.h), pg.SRCALPHA)
        veil.fill((0, 0, 0, 200))
        self.screen.blit(veil, (0, 0))
        lines = ["Reproduciendo…", self.playing_title] if self.proc else [self.error_text]
        y = self.h // 2 - int(40 * s)
        for i, text in enumerate(lines):
            f = self.font(44 if i == 0 else 30, i == 0)
            img = f.render(self.fit(f, text, self.w - int(120 * s)), True, TEXT if i == 0 else MUTED)
            self.screen.blit(img, ((self.w - img.get_width()) // 2, y))
            y += img.get_height() + int(14 * s)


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
        pygame.display.set_caption("Retroal Grabaciones")

    pads = []
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        pads.append(j)

    app = App(pygame, screen)
    if "--tab" in args:
        app.tab = int(args[args.index("--tab") + 1])
    app.reload()

    if shot:
        deadline = time.time() + 60
        while time.time() < deadline and app.loading:
            time.sleep(0.2)
        app.draw()
        pygame.image.save(screen, shot)
        return

    clock = pygame.time.Clock()
    last_axis_nav = last_seek = last_vol = 0.0
    running = True
    while running:
        clock.tick(30)
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
                continue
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
                        app.quit_video()
                continue  # mpv tiene el control mientras reproduce
            if app.share_item:
                if app.share_stage == "choose":
                    if e.type == pygame.KEYDOWN:
                        if e.key in (pygame.K_LEFT, pygame.K_RIGHT):
                            app.share_mp4 = e.key == pygame.K_RIGHT
                        elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                            app.accept_share_choice()
                        elif e.key in (pygame.K_ESCAPE, pygame.K_q):
                            app.stop_share()
                    elif e.type == pygame.JOYHATMOTION:
                        if e.value[0]:
                            app.share_mp4 = e.value[0] > 0
                    elif e.type == pygame.JOYAXISMOTION:
                        if e.axis == 0 and abs(e.value) > 0.7:
                            app.share_mp4 = e.value > 0
                    elif e.type == pygame.JOYBUTTONDOWN:
                        if e.button == 0:
                            app.accept_share_choice()
                        elif e.button in (1, 3):
                            app.stop_share()
                    elif e.type == pygame.MOUSEMOTION:
                        for key, r in app.share_rects.items():
                            if r.collidepoint(e.pos):
                                app.share_mp4 = key
                    elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                        for key, r in app.share_rects.items():
                            if r.collidepoint(e.pos):
                                app.share_mp4 = key
                                app.accept_share_choice()
                elif (e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_q, pygame.K_RETURN, pygame.K_SPACE, pygame.K_m)) \
                        or (e.type == pygame.JOYBUTTONDOWN and e.button in (0, 1, 3)) \
                        or (e.type == pygame.MOUSEBUTTONDOWN and e.button == 1):
                    app.stop_share()
                continue
            if app.confirm:
                if e.type == pygame.KEYDOWN:
                    if e.key in (pygame.K_LEFT, pygame.K_RIGHT):
                        app.confirm_step(1 if e.key == pygame.K_RIGHT else -1)
                    elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                        app.answer_delete(app.confirm_yes)
                    elif e.key in (pygame.K_ESCAPE, pygame.K_q):
                        app.answer_delete(False)
                elif e.type == pygame.JOYHATMOTION:
                    if e.value[0]:
                        app.confirm_step(1 if e.value[0] > 0 else -1)
                elif e.type == pygame.JOYAXISMOTION:
                    if e.axis == 0 and abs(e.value) > 0.7 and time.time() - last_axis_nav > 0.25:
                        last_axis_nav = time.time()
                        app.confirm_step(1 if e.value > 0 else -1)
                elif e.type == pygame.JOYBUTTONDOWN:
                    if e.button == 0:
                        app.answer_delete(app.confirm_yes)
                    elif e.button == 1:
                        app.answer_delete(False)
                elif e.type == pygame.MOUSEMOTION:
                    for key, r in app.confirm_rects.items():
                        if r.collidepoint(e.pos):
                            app.confirm_yes = key
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    for key, r in app.confirm_rects.items():
                        if r.collidepoint(e.pos):
                            app.answer_delete(key)
                continue
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_q):
                    if app.sel_mode:
                        app.exit_select()
                    else:
                        running = False
                elif e.key == pygame.K_TAB:
                    app.switch_tab(-1 if e.mod & pygame.KMOD_SHIFT else 1)
                elif e.key == pygame.K_DELETE:
                    app.ask_delete(app.sel)
                elif e.key == pygame.K_m:
                    if not app.sel_mode:
                        app.start_share(app.sel)
                elif e.key == pygame.K_LEFT:
                    app.move(-1, 0)
                elif e.key == pygame.K_RIGHT:
                    app.move(1, 0)
                elif e.key == pygame.K_UP:
                    app.move(0, -1)
                elif e.key == pygame.K_DOWN:
                    app.move(0, 1)
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    app.activate(app.sel)
                elif e.key == pygame.K_F5:
                    app.reload()
            elif e.type == pygame.JOYHATMOTION:
                if e.value != (0, 0):
                    app.move(e.value[0], -e.value[1])
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button == 1:
                    if app.sel_mode:
                        app.exit_select()
                    else:
                        running = False
                elif e.button == 0:
                    app.activate(app.sel)
                elif e.button == 2:
                    app.ask_delete(app.sel)
                elif e.button == 3:
                    if not app.sel_mode:
                        app.start_share(app.sel)
                elif e.button in (4, 9):
                    app.switch_tab(-1)
                elif e.button in (5, 10):
                    app.switch_tab(1)
                elif e.button in (6, 7):
                    app.reload()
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
                ti = next((k for k, r in app.tab_rects.items() if r.collidepoint(e.pos)), None)
                if ti is not None:
                    if ti != app.tab:
                        app.switch_tab(ti - app.tab)
                    continue
                i = app.hover(e.pos)
                if i is not None:
                    app.sel = i
                    app.activate(i)
            elif e.type == pygame.MOUSEWHEEL:
                if e.x:
                    app.scroll_h(pygame.mouse.get_pos(), e.x * 120 * app.s)
                if e.y:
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

        app.poll_share()
        app.poll_play()
        if not app.proc:
            app.draw()
            pygame.display.flip()

    app.stop_share()
    if app.proc:
        app.proc.terminate()
    pygame.quit()


if __name__ == "__main__":
    main()

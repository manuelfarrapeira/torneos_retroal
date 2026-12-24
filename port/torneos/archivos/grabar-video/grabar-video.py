#!/usr/bin/env python3
"""Grabar Video: graba la pantalla de Batocera con ffmpeg (sin servicios en segundo plano).

Primera vez: se elige nombre del vídeo, juego, calidad y audio y se pulsa
"Iniciar grabación"; ffmpeg queda grabando desacoplado y el port se cierra para poder jugar.
Al abrir de nuevo el port con la grabación en marcha, se muestra el tiempo grabado y se puede
finalizar (ffmpeg cierra el fichero correctamente) o volver sin parar.
El juego se elige de una lista con los juegos de la colección Torneos (o se escribe a mano).
Los vídeos se guardan en /userdata/videos_ffmpeg (carpeta "videos_ffmpeg" de share)."""
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET

APP_DIR = os.path.dirname(os.path.abspath(__file__))
VIDEOS = os.environ.get("RETROAL_VIDEOS", "/userdata/videos_ffmpeg")
ESTADO = os.environ.get("RETROAL_ESTADO", os.path.join(APP_DIR, "estado.json"))
LOG = os.environ.get("RETROAL_LOG", os.path.join(APP_DIR, "ffmpeg.log"))
AJUSTES = os.path.join(APP_DIR, "ajustes.json")
ROMS = os.environ.get("RETROAL_ROMS", "/userdata/roms")
COLECCIONES = os.environ.get("RETROAL_COLECCIONES", "/userdata/system/configs/emulationstation/collections")

BG = (6, 2, 20)
PANEL = (20, 8, 48)
PANEL_BORDER = (110, 50, 190)
MAGENTA = (255, 40, 200)
YELLOW = (255, 230, 0)
GREEN = (80, 255, 140)
RED = (255, 90, 110)
TEXT = (240, 240, 255)
MUTED = (160, 150, 210)
FONT_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf"]
FONT_BOLD_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf", "C:/Windows/Fonts/consolab.ttf"]

FORMATOS = ["MP4"]
# nombre, fps, crf/calidad, preset de libx264
CALIDADES = [("Ligera", 25, 35, "ultrafast"), ("Normal", 30, 28, "veryfast"), ("Alta", 60, 23, "fast")]
AUDIOS = ["Sonido del juego", "Sin audio"]
LANZAR = ["Sí", "No"]
PARAR = ["Sí", "No"]
RUTAS = {}  # nombre del juego -> ruta de su ROM, para poder lanzarlo
FILAS = ["nombre", "juego", "lanzar", "parar", "calidad", "audio", "iniciar"]
TECLAS = ["1234567890", "QWERTYUIOP", "ASDFGHJKLÑ", "ZXCVBNM-_."]
ESPECIALES = [("MAYÚS", "mayus"), ("ESPACIO", "espacio"), ("BORRAR", "borrar"), ("CANCELAR", "cancelar"), ("ACEPTAR", "aceptar")]


# ---------------------------------------------------------------- juegos de la colección
def normalizar(texto):
    sin_acentos = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_acentos if unicodedata.category(c) != "Mn")


def juegos_coleccion_es():
    """Juegos de la colección según EmulationStation ahora mismo (incluye los recién añadidos, que aún no están en el .cfg).
    No se usa /reloadgames: reescribiría el .cfg con lo que ES tiene en memoria y perdería ediciones manuales."""
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:1234/systems/Torneos/games", timeout=4) as r:
            datos = json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return {}
    res = {}
    for g in datos if isinstance(datos, list) else []:
        if not isinstance(g, dict) or str(g.get("systemName", "")).lower() == "scripts":
            continue
        ruta, nombre = g.get("path") or "", (g.get("name") or "").strip()
        if ruta and nombre:
            res[nombre] = ruta
    return res


def juegos_coleccion():
    """Nombres (del gamelist.xml) de los juegos de la colección Torneos, sin los ports de Scripts."""
    RUTAS.clear()
    en_vivo = juegos_coleccion_es()
    cfg = next((c for c in glob.glob(os.path.join(COLECCIONES, "custom-*.cfg"))
                if os.path.basename(c).lower() == "custom-torneos.cfg"), None)
    if not cfg:
        RUTAS.update(en_vivo)
        return sorted(RUTAS, key=str.lower)
    try:
        with open(cfg, encoding="utf-8", errors="replace") as f:
            lineas = [l.strip() for l in f.read().replace("\r", "").split("\n") if l.strip()]
    except OSError:
        return []
    nombres_gl = {}
    nombres = set()
    for linea in lineas:
        ruta = linea.replace("\\", "/")
        pos = ruta.lower().find("roms/")
        partes = (ruta[pos + 5:] if pos >= 0 else ruta).split("/")
        if len(partes) < 2 or partes[0].lower() == "scripts":
            continue
        sistema, rel = partes[0], "/".join(partes[1:])  # rel puede incluir subcarpetas (p. ej. vpinball)
        if sistema not in nombres_gl:
            mapa = {}
            try:
                for g in ET.parse(os.path.join(ROMS, sistema, "gamelist.xml")).getroot().findall("game"):
                    rg, nombre = (g.findtext("path") or "").replace("\\", "/"), (g.findtext("name") or "").strip()
                    if rg and nombre:
                        mapa[rg[2:].lower() if rg.startswith("./") else rg.lower()] = nombre
            except (OSError, ET.ParseError):
                pass
            nombres_gl[sistema] = mapa
        nombre = nombres_gl[sistema].get(rel.lower()) or os.path.splitext(partes[-1])[0]
        nombres.add(nombre)
        RUTAS[nombre] = os.path.join(ROMS, sistema, *rel.split("/"))
    for nombre, ruta in en_vivo.items():
        nombres.add(nombre)
        RUTAS.setdefault(nombre, ruta)
    return sorted(nombres, key=str.lower)


_LOGOS_SISTEMA = {}


def logo_juego(nombre):
    """Ruta del logo (<marquee>) del juego según el gamelist.xml de su sistema, o ''."""
    ruta = (RUTAS.get(nombre) or "").replace("\\", "/")
    base = ROMS.replace("\\", "/").rstrip("/") + "/"
    if not ruta.startswith(base):
        return ""
    sistema, _, rel = ruta[len(base):].partition("/")
    if sistema not in _LOGOS_SISTEMA:
        mapa, carpeta = {}, os.path.join(ROMS, sistema)
        try:
            for g in ET.parse(os.path.join(carpeta, "gamelist.xml")).getroot().findall("game"):
                rg = (g.findtext("path") or "").replace("\\", "/")
                rg = rg[2:] if rg.startswith("./") else rg
                for tag in ("marquee", "wheel", "logo"):
                    img = (g.findtext(tag) or "").strip()
                    cand = os.path.normpath(os.path.join(carpeta, img)) if img else ""
                    if rg and cand and os.path.exists(cand):
                        mapa[rg.lower()] = cand
                        break
        except (OSError, ET.ParseError):
            pass
        _LOGOS_SISTEMA[sistema] = mapa
    return _LOGOS_SISTEMA[sistema].get(rel.lower(), "")


# ---------------------------------------------------------------- ffmpeg
def pantalla_x():
    """DISPLAY del servidor X: el del entorno o, si falta, el primer socket de /tmp/.X11-unix (Batocera 40 usa :1)."""
    d = os.environ.get("DISPLAY")
    if d:
        return d
    socks = sorted(glob.glob("/tmp/.X11-unix/X*"))
    return ":" + os.path.basename(socks[0])[1:] if socks else ":0"


def ejecutar(cmd, timeout=10):
    try:
        env = dict(os.environ, DISPLAY=pantalla_x(), XDG_RUNTIME_DIR="/var/run", LC_ALL="C")
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env).stdout or ""
    except Exception:
        return ""


def lanzar_juego(ruta, parar):
    """Lanza un proceso desacoplado que arranca el juego (tras cerrarse este port) y, si se pide, para la grabación al cerrarlo."""
    try:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "--vigilar", ruta, "1" if parar else "0"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError:
        pass


def es_api(ruta, datos=None):
    import urllib.request
    try:
        req = urllib.request.Request("http://127.0.0.1:1234" + ruta, data=datos, method="POST" if datos else "GET")
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except Exception:
        return 0, ""


def vigilar(ruta, parar):
    time.sleep(2)  # deja que el port se cierre y EmulationStation recupere el control
    es_api("/launch", ruta.encode("utf-8"))
    if not parar:
        return
    fin = time.time() + 40
    while time.time() < fin:  # espera a que el juego esté en marcha
        if '"path"' in es_api("/runningGame")[1]:
            break
        time.sleep(1)
    else:
        return
    libres = 0
    while libres < 3:  # el juego ha terminado cuando deja de estar en marcha varias consultas seguidas
        time.sleep(1)
        libres = 0 if '"path"' in es_api("/runningGame")[1] else libres + 1
    est = leer_estado()
    if not est:
        return
    detener_grabacion(est)


def limpiar_nombre(texto):
    texto = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", texto).strip(" .")
    return re.sub(r"\s+", " ", texto)


def nombre_fichero(nombre, juego, formato):
    partes = [limpiar_nombre(nombre) or "video"]
    if limpiar_nombre(juego):
        partes.append("(%s)" % limpiar_nombre(juego))
    partes.append(time.strftime("%Y%m%d-%H%M%S"))
    return " ".join(partes) + "." + formato.lower()


def detectar_encoders():
    """Candidatos por orden (como batocera-record): VAAPI > NVENC > libx264. libx264 siempre queda de último."""
    candidatos = []
    if shutil.which("vainfo"):
        for dev in sorted(glob.glob("/dev/dri/renderD*")):
            salida = ejecutar(["vainfo", "--display", "drm", "--device", dev]) or ejecutar(["vainfo", dev])
            if re.search(r"VAProfileH264\w*\s*:\s*VAEntrypointEncSlice", salida):
                candidatos.append(("h264_vaapi", dev))
                break
    if re.search(r"\b10de\b|\b12d2\b", ejecutar(["lspci", "-mn"])):
        candidatos.append(("h264_nvenc", None))
    return candidatos + [("libx264", None)]


def geometria():
    res = ejecutar(["batocera-resolution", "currentResolution"]).strip().split()
    tam = res[0] if res and re.match(r"^\d+x\d+$", res[0]) else ""
    if not tam:
        m = re.search(r"(\d+x\d+)", ejecutar(["xwininfo", "-root"]))
        tam = m.group(1) if m else "1920x1080"
    m = re.search(r" connected primary .*?\d+x\d+\+(\d+)\+(\d+)", ejecutar(["xrandr"]))
    return tam, ("%s,%s" % (m.group(1), m.group(2)) if m else "0,0")


def probar_audio(formato, entrada):
    """True si ffmpeg puede abrir esa entrada de audio (captura de prueba de 0,3 s)."""
    env = dict(os.environ, XDG_RUNTIME_DIR="/var/run", LC_ALL="C")
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", formato, "-i", entrada,
                            "-t", "0.3", "-f", "null", "-"], capture_output=True, timeout=10, env=env)
        return r.returncode == 0
    except Exception:
        return False


def fuente_audio():
    """Entrada de audio ('pulse'/'alsa', fuente) del sonido del juego, o None si ninguna funciona.
    Primero PulseAudio (monitor de la salida por defecto) y, si este ffmpeg no lo soporta o falla, ALSA."""
    formatos = ejecutar(["ffmpeg", "-hide_banner", "-formats"])
    if re.search(r"^\s*D\S*\s+pulse\b", formatos, re.M):
        m = re.search(r"^Default Sink: (\S+)", ejecutar(["pactl", "info"]), re.M)
        if m and probar_audio("pulse", m.group(1) + ".monitor"):
            return "pulse", m.group(1) + ".monitor"
    if re.search(r"^\s*D\S*\s+alsa\b", formatos, re.M) and probar_audio("alsa", "default"):
        return "alsa", "default"
    return None


def construir_comando(salida, nombre, juego, formato, calidad, audio, encoder, dev):
    _, fps, crf, preset = CALIDADES[calidad]
    tam, offset = geometria()
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning", "-probesize", "20M", "-video_size", tam,
           "-framerate", str(fps), "-thread_queue_size", "1024", "-f", "x11grab", "-i", (pantalla_x() if "." in pantalla_x() else pantalla_x() + ".0") + "+" + offset]
    if audio:
        cmd += ["-thread_queue_size", "1024", "-f", audio[0], "-ac", "2", "-channel_layout", "stereo", "-i", audio[1]]
    if encoder == "h264_vaapi":
        cmd += ["-vaapi_device", dev, "-vf", "format=nv12,hwupload", "-c:v", encoder, "-global_quality", str(crf)]
    elif encoder == "h264_nvenc":
        cmd += ["-vf", "format=nv12", "-c:v", encoder, "-rc", "vbr", "-cq", str(crf), "-preset", "slow"]
    else:
        cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-c:a", "aac", "-af", "aresample=async=1"]
    if formato == "MP4":
        # MP4 fragmentado: el fichero queda reproducible aunque la grabación se corte de golpe
        cmd += ["-movflags", "+frag_keyframe+empty_moov"]
    cmd += ["-metadata", "title=" + (nombre or "Grabación")]
    if juego:
        cmd += ["-metadata", "comment=Juego: " + juego]
    return cmd + [salida], encoder


def iniciar_grabacion(nombre, juego, formato, calidad, con_audio):
    """Lanza ffmpeg desacoplado y guarda el estado. Devuelve (estado, error)."""
    os.makedirs(VIDEOS, exist_ok=True)
    try:
        os.chmod(VIDEOS, 0o777)  # visible y borrable desde la red (share)
    except OSError:
        pass
    salida = os.path.join(VIDEOS, nombre_fichero(nombre, juego, formato))
    env = dict(os.environ, DISPLAY=pantalla_x(), XDG_RUNTIME_DIR="/var/run")
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    error = ""
    audio = fuente_audio() if con_audio else None
    aviso = "" if audio or not con_audio else "No hay entrada de audio utilizable (ni pulse ni alsa): se graba SIN audio."
    with open(LOG, "w") as log:
        for encoder, dev in detectar_encoders():
            cmd, _ = construir_comando(salida, nombre, juego, formato, calidad, audio, encoder, dev)
            log.write(" ".join(cmd) + "\n")
            log.flush()
            try:
                proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=env,
                                        start_new_session=True)
            except OSError as e:
                return None, "No se pudo ejecutar ffmpeg: %s" % e
            time.sleep(2)
            if proc.poll() is None:
                estado = {"pid": proc.pid, "ruta": salida, "nombre": nombre, "juego": juego, "formato": formato,
                          "inicio": time.time(), "encoder": encoder, "audio": audio[0] if audio else ""}
                with open(ESTADO, "w", encoding="utf-8") as f:
                    json.dump(estado, f)
                return estado, aviso or None
            error = "ffmpeg (%s) no pudo empezar a grabar; se prueba con otro encoder." % encoder
            log.write(error + "\n")
    try:
        os.remove(salida)
    except OSError:
        pass
    try:
        with open(LOG, encoding="utf-8", errors="replace") as f:
            cola = [l.strip() for l in f.read().splitlines() if l.strip() and not l.startswith("ffmpeg ")][-2:]
    except OSError:
        cola = []
    return None, "ffmpeg no pudo empezar a grabar. " + " ".join(cola)


def leer_estado():
    """Estado de la grabación en curso o None (limpia el estado si ffmpeg ya no existe)."""
    try:
        with open(ESTADO, encoding="utf-8") as f:
            est = json.load(f)
        with open("/proc/%d/cmdline" % est["pid"], "rb") as f:
            if b"ffmpeg" in f.read():
                return est
    except (OSError, ValueError, KeyError):
        pass
    if os.path.exists(ESTADO):
        try:
            os.remove(ESTADO)
        except OSError:
            pass
    return None


def detener_grabacion(est):
    """Cierra ffmpeg con SIGINT (finaliza bien el fichero) y espera. Devuelve (ruta, bytes)."""
    pid = est["pid"]
    try:
        os.kill(pid, signal.SIGINT)
    except OSError:
        pass
    fin = time.time() + 15
    while time.time() < fin and os.path.exists("/proc/%d" % pid) and _vivo(pid):
        time.sleep(0.2)
    if _vivo(pid):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
        time.sleep(1)
    try:
        os.remove(ESTADO)
    except OSError:
        pass
    try:
        os.chmod(est["ruta"], 0o666)
        return est["ruta"], os.path.getsize(est["ruta"])
    except OSError:
        return est["ruta"], 0


def _vivo(pid):
    # los procesos zombi (hijos ya terminados) cuentan como parados
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def cargar_ajustes():
    base = {"nombre": "Partida", "juego": "", "formato": 0, "calidad": 1, "audio": 0, "lanzar": 0, "parar": 0}
    try:
        with open(AJUSTES, encoding="utf-8") as f:
            base.update(json.load(f))
    except (OSError, ValueError):
        pass
    base["juego"] = ""  # obligatorio: siempre arranca en blanco
    for clave, n in (("formato", len(FORMATOS)), ("calidad", len(CALIDADES)), ("audio", len(AUDIOS)), ("lanzar", len(LANZAR)), ("parar", len(PARAR))):
        if not isinstance(base.get(clave), int) or not 0 <= base[clave] < n:
            base[clave] = 0 if clave != "calidad" else 1
    return base


def guardar_ajustes(a):
    try:
        with open(AJUSTES, "w", encoding="utf-8") as f:
            json.dump(a, f)
    except OSError:
        pass


def tam_humano(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return "%.1f %s" % (n, u) if u != "B" else "%d B" % n
        n /= 1024.0


def segundos_txt(s):
    s = int(s)
    return "%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


# ---------------------------------------------------------------- interfaz
class App:
    def __init__(self, pygame, screen):
        self.pg = pygame
        self.screen = screen
        self.w, self.h = screen.get_size()
        self.s = self.h / 1080.0
        self.fonts = {}
        self.ajustes = cargar_ajustes()
        self.est = leer_estado()
        self.modo = "grabando" if self.est else "form"
        self.resultado = None
        self.fila = 0
        self.mensaje = ""
        self.mensaje_color = RED
        self.ocupado = ""  # texto mientras un hilo trabaja (iniciando / finalizando)
        self.salir = False
        self.tras_aviso = None  # acción pendiente hasta que se cierre un aviso
        self.edit = None  # nombre del campo en edición
        self.buf = ""
        self.mayus = True
        self.kfila, self.kcol = 0, 0
        self.tick = 0
        self.juegos = juegos_coleccion()
        self.opciones = []
        self.lsel = 0
        self.filtro = ""

    # --- recursos
    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            paths = FONT_BOLD_PATHS if bold else FONT_PATHS
            path = next((p for p in paths if os.path.exists(p)), None)
            self.fonts[key] = self.pg.font.Font(path, max(10, int(size * self.s)))
        return self.fonts[key]

    def icon(self, name, size):
        cache = self.__dict__.setdefault("_icons", {})
        key = (name, size)
        if key not in cache:
            try:
                img = self.pg.image.load(os.path.join(APP_DIR, "iconos", name + ".png"))
                cache[key] = self.pg.transform.smoothscale(img, (size, size))
            except Exception:
                cache[key] = None
        return cache[key]

    def logo(self, nombre, maxw, maxh):
        cache = self.__dict__.setdefault("_logos", {})
        key = (nombre, maxw, maxh)
        if key not in cache:
            img = None
            ruta = logo_juego(nombre)
            if ruta:
                try:
                    img = self.pg.image.load(ruta).convert_alpha()
                    k = min(maxw / img.get_width(), maxh / img.get_height())
                    img = self.pg.transform.smoothscale(img, (max(1, int(img.get_width() * k)), max(1, int(img.get_height() * k))))
                except Exception:
                    img = None
            cache[key] = img
        return cache[key]

    def fit(self, font, text, maxw):
        if font.size(text)[0] <= maxw:
            return text
        while text and font.size("…" + text)[0] > maxw:
            text = text[1:]
        return "…" + text

    def wrap(self, font, text, maxw):
        lines, cur = [], ""
        for word in text.split():
            test = (cur + " " + word).strip()
            if font.size(test)[0] <= maxw or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = word
        return lines + ([cur] if cur else [])

    # --- dibujo
    def neon_rect(self, r, color, width=2):
        pg, s = self.pg, self.s
        r = pg.Rect(r)
        pg.draw.rect(self.screen, PANEL, r)
        pg.draw.rect(self.screen, color, r, width=max(2, int(width * s)))
        inner = r.inflate(-int(12 * s), -int(12 * s))
        pg.draw.rect(self.screen, tuple(c // 3 for c in color), inner, width=1)

    def background(self):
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
            for y in range(0, self.h, 4):
                pg.draw.line(bg, (0, 0, 0), (0, y), (self.w, y))
            self._bg = bg
        self.screen.blit(self._bg, (0, 0))

    def glow_text(self, text, size, color, shadow, y):
        f = self.font(size, True)
        d = max(2, int(size * 0.07 * self.s))
        img, sh = f.render(text, True, color), f.render(text, True, shadow)
        x = (self.w - img.get_width()) // 2
        self.screen.blit(sh, (x + d, y + d))
        self.screen.blit(sh, (x + d * 2, y + d * 2))
        self.screen.blit(img, (x, y))

    def centrado(self, text, size, color, y, bold=False):
        img = self.font(size, bold).render(text, True, color)
        self.screen.blit(img, ((self.w - img.get_width()) // 2, y))
        return img.get_height()

    def hints(self, items):
        font = self.font(26)
        size = int(38 * self.s)
        gap = int(34 * self.s)
        y = self.h - int(80 * self.s)
        parts = [(self.icon(name, size), font.render(label, True, MUTED)) for name, label in items]
        total = sum((size + int(8 * self.s) if img else 0) + t.get_width() for img, t in parts) + gap * (len(parts) - 1)
        x = (self.w - total) // 2
        for img, txt in parts:
            if img:
                self.screen.blit(img, (x, y))
                x += size + int(8 * self.s)
            self.screen.blit(txt, (x, y + (size - txt.get_height()) // 2))
            x += txt.get_width() + gap

    def valor_fila(self, clave):
        a = self.ajustes
        if clave == "nombre":
            return a["nombre"] or "(sin nombre)"
        if clave == "juego":
            return a["juego"] or "(obligatorio)"
        if clave == "formato":
            return "< %s >" % FORMATOS[a["formato"]]
        if clave == "calidad":
            n, fps, _, _ = CALIDADES[a["calidad"]]
            return "< %s (%d fps) >" % (n, fps)
        if clave == "audio":
            return "< %s >" % AUDIOS[a["audio"]]
        if clave == "lanzar":
            if a["juego"] not in RUTAS:
                return "(solo con juegos de la lista)"
            return "< %s >" % LANZAR[a["lanzar"]]
        if clave == "parar":
            if a["juego"] not in RUTAS or a["lanzar"] != 0:
                return "(solo si se lanza el juego)"
            return "< %s >" % PARAR[a["parar"]]
        return ""

    def draw_form(self):
        s = self.s
        self.glow_text("GRABAR VIDEO", 64, YELLOW, MAGENTA, int(30 * s))
        self.centrado("Graba la pantalla con ffmpeg. Pulsa INICIAR, juega y vuelve a abrir este port para finalizar.",
                      26, MUTED, int(125 * s))
        etiquetas = {"nombre": "NOMBRE DEL VÍDEO", "juego": "JUEGO", "lanzar": "LANZAR EL JUEGO", "parar": "PARAR AL CERRAR EL JUEGO", "formato": "FORMATO", "calidad": "CALIDAD",
                     "audio": "AUDIO"}
        pw = int(1300 * s)
        x = (self.w - pw) // 2
        y = int(190 * s)
        rh = int(88 * s)
        for i, clave in enumerate(FILAS):
            r = self.pg.Rect(x, y + i * (rh + int(12 * s)), pw, rh)
            sel = i == self.fila
            if clave == "iniciar":
                self.neon_rect(r, GREEN if sel else PANEL_BORDER, 4 if sel else 2)
                img = self.font(44, True).render("● INICIAR GRABACIÓN", True, GREEN if sel else MUTED)
                self.screen.blit(img, (r.centerx - img.get_width() // 2, r.centery - img.get_height() // 2))
                continue
            self.neon_rect(r, YELLOW if sel else PANEL_BORDER, 4 if sel else 2)
            lab = self.font(28, True).render(etiquetas[clave], True, YELLOW if sel else MUTED)
            self.screen.blit(lab, (r.x + int(28 * s), r.centery - lab.get_height() // 2))
            f = self.font(38)
            val = self.fit(f, self.valor_fila(clave), pw - int(440 * s))
            img = f.render(val, True, TEXT)
            self.screen.blit(img, (r.right - int(28 * s) - img.get_width(), r.centery - img.get_height() // 2))
        libre = shutil.disk_usage(VIDEOS if os.path.isdir(VIDEOS) else "/").free if os.path.isdir(
            VIDEOS if os.path.isdir(VIDEOS) else "/") else 0
        self.centrado("Carpeta: %s   ·   Espacio libre: %s" % (VIDEOS, tam_humano(libre)), 24, MUTED,
                      self.h - int(135 * s))
        self.hints([("updown", "Mover"), ("leftright", "Cambiar"), ("b", "Elegir / Escribir"), ("a", "Salir")])

    def draw_teclado(self):
        s = self.s
        titulo = {"nombre": "NOMBRE DEL VÍDEO", "juego": "NOMBRE DEL JUEGO", "filtro": "FILTRAR JUEGOS"}[self.edit]
        self.glow_text(titulo, 54, YELLOW, MAGENTA, int(30 * s))
        r = self.pg.Rect((self.w - int(1300 * s)) // 2, int(140 * s), int(1300 * s), int(90 * s))
        self.neon_rect(r, GREEN, 3)
        f = self.font(42)
        cursor = "▌" if self.tick // 15 % 2 == 0 else " "
        self.screen.blit(f.render(self.fit(f, self.buf, r.w - int(70 * s)) + cursor, True, TEXT),
                         (r.x + int(28 * s), r.centery - f.get_linesize() // 2))
        kw, kh, gap = int(104 * s), int(96 * s), int(10 * s)
        top = int(270 * s)
        for fi, fila in enumerate(TECLAS):
            x0 = (self.w - (len(fila) * kw + (len(fila) - 1) * gap)) // 2
            for ci, ch in enumerate(fila):
                ch2 = ch if self.mayus else ch.lower()
                self.tecla(self.pg.Rect(x0 + ci * (kw + gap), top + fi * (kh + gap), kw, kh), ch2,
                           fi == self.kfila and ci == self.kcol)
        ew, fi = int(230 * s), len(TECLAS)
        x0 = (self.w - (len(ESPECIALES) * ew + (len(ESPECIALES) - 1) * gap)) // 2
        for ci, (txt, _) in enumerate(ESPECIALES):
            self.tecla(self.pg.Rect(x0 + ci * (ew + gap), top + fi * (kh + gap), ew, kh), txt,
                       fi == self.kfila and ci == self.kcol, 26)
        self.hints([("updown", "Mover"), ("b", "Pulsar tecla"), ("a", "Borrar"), ("start", "Aceptar")])

    def draw_lista(self):
        s = self.s
        self.glow_text("JUEGO A GRABAR", 54, YELLOW, MAGENTA, int(30 * s))
        coincid = len(self.opciones) - 2
        if self.filtro:
            texto, color = "Filtro: %s   (%d de %d juegos)" % (self.filtro, coincid, len(self.juegos)), GREEN
        else:
            texto, color = "Juegos de la colección Torneos (%d) · escribe para filtrar" % len(self.juegos), MUTED
        self.centrado(texto, 26, color, int(115 * s))
        pw, rh, visibles = int(1100 * s), int(78 * s), 9
        x = (self.w - pw) // 2
        ini = max(0, min(self.lsel - visibles // 2, len(self.opciones) - visibles))
        f = self.font(36)
        for k, (etiqueta, _) in enumerate(self.opciones[ini:ini + visibles]):
            i = ini + k
            r = self.pg.Rect(x, int(170 * s) + k * (rh + int(8 * s)), pw, rh)
            sel = i == self.lsel
            self.neon_rect(r, YELLOW if sel else PANEL_BORDER, 4 if sel else 2)
            lw = int(220 * s)
            logo = self.logo(etiqueta, lw, rh - int(12 * s)) if etiqueta in RUTAS else None
            if logo:
                self.screen.blit(logo, (r.x + int(20 * s) + (lw - logo.get_width()) // 2, r.centery - logo.get_height() // 2))
            tx = r.x + int(20 * s) + lw + int(20 * s)
            img = f.render(self.fit(f, etiqueta, r.right - tx - int(20 * s)), True, YELLOW if sel else TEXT)
            self.screen.blit(img, (tx, r.centery - img.get_height() // 2))
        self.centrado("%d / %d" % (self.lsel + 1, len(self.opciones)), 24, MUTED, self.h - int(135 * s))
        self.hints([("updown", "Mover"), ("b", "Elegir"), ("y", "Filtrar"),
                    ("a", "Quitar filtro" if self.filtro else "Cancelar")])

    def tecla(self, r, txt, sel, size=40):
        self.neon_rect(r, YELLOW if sel else PANEL_BORDER, 4 if sel else 2)
        img = self.font(size, True).render(txt, True, YELLOW if sel else TEXT)
        self.screen.blit(img, (r.centerx - img.get_width() // 2, r.centery - img.get_height() // 2))

    def draw_grabando(self):
        s = self.s
        self.glow_text("● GRABANDO", 76, RED, (90, 0, 20), int(60 * s))
        est = self.est
        r = self.pg.Rect((self.w - int(1300 * s)) // 2, int(220 * s), int(1300 * s), int(520 * s))
        self.neon_rect(r, RED, 3)
        transcurrido = time.time() - est["inicio"]
        try:
            tam = os.path.getsize(est["ruta"])
        except OSError:
            tam = 0
        f = self.font(34)
        lineas = [("VÍDEO", est["nombre"] or "-"), ("JUEGO", est["juego"] or "-"),
                  ("FORMATO", "%s  (%s)" % (est["formato"], est.get("encoder", ""))),
                  ("TIEMPO", segundos_txt(transcurrido)), ("TAMAÑO", tam_humano(tam))]
        y = r.y + int(40 * s)
        for lab, val in lineas:
            self.screen.blit(self.font(28, True).render(lab, True, YELLOW), (r.x + int(40 * s), y + int(4 * s)))
            self.screen.blit(f.render(self.fit(f, val, r.w - int(380 * s)), True, TEXT), (r.x + int(300 * s), y))
            y += int(72 * s)
        self.centrado(self.fit(self.font(24), est["ruta"], r.w), 24, MUTED, r.bottom + int(24 * s))
        self.hints([("b", "Finalizar grabación"), ("a", "Salir (sigue grabando)")])

    def draw_resultado(self):
        s = self.s
        ruta, tam = self.resultado
        self.glow_text("GRABACIÓN GUARDADA", 64, GREEN, (0, 80, 40), int(80 * s))
        r = self.pg.Rect((self.w - int(1400 * s)) // 2, int(280 * s), int(1400 * s), int(360 * s))
        self.neon_rect(r, GREEN, 3)
        f = self.font(34)
        y = r.y + int(40 * s)
        for k, line in enumerate(self.wrap(f, os.path.basename(ruta), r.w - int(80 * s))[:3]):
            self.screen.blit(f.render(line, True, TEXT), (r.x + int(40 * s), y + k * f.get_linesize()))
        y = r.y + int(190 * s)
        self.screen.blit(self.font(28).render("Tamaño: %s" % tam_humano(tam), True, YELLOW), (r.x + int(40 * s), y))
        self.screen.blit(self.font(28).render("Carpeta: %s  (\\\\BATOCERA\\share\\videos_ffmpeg)" % VIDEOS, True, MUTED),
                         (r.x + int(40 * s), y + int(60 * s)))
        self.hints([("b", "Aceptar"), ("a", "Salir")])

    def draw(self):
        self.tick += 1
        self.background()
        if self.modo == "form":
            self.draw_form()
        elif self.modo == "teclado":
            self.draw_teclado()
        elif self.modo == "lista":
            self.draw_lista()
        elif self.modo == "grabando":
            self.draw_grabando()
        elif self.modo == "resultado":
            self.draw_resultado()
        if self.mensaje:
            r = self.pg.Rect(int(80 * self.s), int(self.h * 0.42), self.w - int(160 * self.s), int(180 * self.s))
            self.neon_rect(r, self.mensaje_color, 4)
            f = self.font(32)
            for k, line in enumerate(self.wrap(f, self.mensaje, r.w - int(60 * self.s))[:3]):
                self.centrado(line, 32, TEXT, r.y + int(24 * self.s) + k * f.get_linesize())
            self.centrado("Pulsa A para cerrar", 24, MUTED, r.bottom - int(44 * self.s))
        if self.ocupado:
            r = self.pg.Rect(int(200 * self.s), int(self.h * 0.42), self.w - int(400 * self.s), int(160 * self.s))
            self.neon_rect(r, YELLOW, 4)
            self.centrado(self.ocupado + "." * (self.tick // 8 % 4), 42, YELLOW, r.centery - int(26 * self.s), True)

    # --- acciones
    def accion_arrancar(self):
        a = self.ajustes
        if not a["juego"].strip():
            self.mensaje, self.mensaje_color = "Elige o escribe el juego antes de empezar a grabar", RED
            self.fila = FILAS.index("juego")
            return
        guardar_ajustes(a)
        self.ocupado = "Iniciando grabación"

        def trabajo():
            est, err = iniciar_grabacion(a["nombre"], a["juego"], FORMATOS[a["formato"]], a["calidad"],
                                         a["audio"] == 0)
            self.ocupado = ""
            if err and not est:
                self.mensaje, self.mensaje_color = err, RED
                return
            self.est = est

            def seguir():
                if a["lanzar"] == 0 and a["juego"] in RUTAS:
                    lanzar_juego(RUTAS[a["juego"]], a["parar"] == 0)
                self.salir = True  # a jugar: ffmpeg sigue grabando solo
            if err:  # aviso (p. ej. sin audio): se muestra antes de seguir
                self.mensaje, self.mensaje_color, self.tras_aviso = err, YELLOW, seguir
            else:
                seguir()
        threading.Thread(target=trabajo, daemon=True).start()

    def accion_parar(self):
        self.ocupado = "Finalizando grabación"

        def trabajo():
            self.resultado = detener_grabacion(self.est)
            self.est = None
            self.ocupado = ""
            self.modo = "resultado"
        threading.Thread(target=trabajo, daemon=True).start()

    def rehacer_opciones(self):
        filtro = normalizar(self.filtro)
        self.opciones = [("Escribir otro nombre...", "__escribir__")] + \
                        [(j, j) for j in self.juegos if filtro in normalizar(j)]
        self.lsel = min(self.lsel, len(self.opciones) - 1)

    def abrir_lista(self):
        self.filtro = ""
        self.lsel = 0
        self.rehacer_opciones()
        actual = self.ajustes["juego"]
        self.lsel = next((i for i, (_, v) in enumerate(self.opciones) if i > 0 and v == actual), 0)
        self.modo = "lista"

    def cambiar_filtro(self, texto):
        self.filtro = texto[:40]
        self.lsel = 1 if self.filtro and len(self.opciones) > 1 else 0
        self.rehacer_opciones()
        self.lsel = 1 if self.filtro and len(self.opciones) > 1 else 0

    def elegir_juego(self):
        valor = self.opciones[self.lsel][1]
        if valor == "__escribir__":
            self.abrir_teclado("juego")
        else:
            self.ajustes["juego"] = valor
            self.modo = "form"

    def abrir_teclado(self, campo):
        self.edit = campo
        self.buf = self.filtro if campo == "filtro" else self.ajustes[campo]
        self.mayus = True
        self.kfila, self.kcol = 0, 0
        self.modo = "teclado"

    def cerrar_teclado(self, aceptar):
        if self.edit == "filtro":
            if aceptar:
                self.cambiar_filtro(self.buf.strip())
            self.modo = "lista"
            return
        if aceptar:
            self.ajustes[self.edit] = self.buf.strip()
        self.modo = "form"

    def filas_teclado(self, fi):
        return len(ESPECIALES) if fi == len(TECLAS) else len(TECLAS[fi])

    def mover_teclado(self, dx, dy):
        if dy:
            self.kfila = (self.kfila + dy) % (len(TECLAS) + 1)
        self.kcol = min(self.kcol, self.filas_teclado(self.kfila) - 1)
        if dx:
            self.kcol = (self.kcol + dx) % self.filas_teclado(self.kfila)

    def pulsar_tecla(self):
        if self.kfila < len(TECLAS):
            ch = TECLAS[self.kfila][self.kcol]
            if len(self.buf) < 80:
                self.buf += ch if self.mayus else ch.lower()
            return
        accion = ESPECIALES[self.kcol][1]
        if accion == "mayus":
            self.mayus = not self.mayus
        elif accion == "espacio" and len(self.buf) < 80:
            self.buf += " "
        elif accion == "borrar":
            self.buf = self.buf[:-1]
        elif accion == "cancelar":
            self.cerrar_teclado(False)
        elif accion == "aceptar":
            self.cerrar_teclado(True)

    def cambiar(self, dx):
        clave = FILAS[self.fila]
        if clave == "formato":
            self.ajustes["formato"] = (self.ajustes["formato"] + dx) % len(FORMATOS)
        elif clave == "calidad":
            self.ajustes["calidad"] = (self.ajustes["calidad"] + dx) % len(CALIDADES)
        elif clave == "audio":
            self.ajustes["audio"] = (self.ajustes["audio"] + dx) % len(AUDIOS)
        elif clave == "lanzar":
            self.ajustes["lanzar"] = (self.ajustes["lanzar"] + dx) % len(LANZAR)
        elif clave == "parar":
            self.ajustes["parar"] = (self.ajustes["parar"] + dx) % len(PARAR)

    def aceptar(self):
        clave = FILAS[self.fila]
        if clave == "nombre":
            self.abrir_teclado(clave)
        elif clave == "juego":
            self.abrir_lista()
        elif clave == "iniciar":
            self.accion_arrancar()
        else:
            self.cambiar(1)

    # --- entrada
    def mover(self, dx, dy):
        if self.mensaje or self.ocupado:
            return
        if self.modo == "form":
            if dy:
                self.fila = (self.fila + dy) % len(FILAS)
            if dx:
                self.cambiar(dx)
        elif self.modo == "teclado":
            self.mover_teclado(dx, dy)
        elif self.modo == "lista":
            if dy:
                self.lsel = (self.lsel + dy) % len(self.opciones)
            if dx:
                self.lsel = max(0, min(len(self.opciones) - 1, self.lsel + dx * 9))

    def cerrar_mensaje(self):
        self.mensaje = ""
        seguir, self.tras_aviso = self.tras_aviso, None
        if seguir:
            seguir()

    def boton_a(self):
        if self.ocupado:
            return
        if self.mensaje:
            self.cerrar_mensaje()
        elif self.modo == "form":
            self.aceptar()
        elif self.modo == "teclado":
            self.pulsar_tecla()
        elif self.modo == "lista":
            self.elegir_juego()
        elif self.modo == "grabando":
            self.accion_parar()
        elif self.modo == "resultado":
            self.salir = True

    def boton_b(self):
        if self.ocupado:
            return
        if self.mensaje:
            self.cerrar_mensaje()
        elif self.modo == "lista":
            if self.filtro:
                self.cambiar_filtro("")
            else:
                self.modo = "form"
        elif self.modo == "teclado":
            if self.buf:
                self.buf = self.buf[:-1]
            else:
                self.cerrar_teclado(False)
        else:
            self.salir = True

    def tecla_fisica(self, e):
        pg = self.pg
        if self.modo == "teclado":
            if e.key == pg.K_RETURN or e.key == pg.K_KP_ENTER:
                self.cerrar_teclado(True)
            elif e.key == pg.K_ESCAPE:
                self.cerrar_teclado(False)
            elif e.key == pg.K_BACKSPACE:
                self.buf = self.buf[:-1]
            elif e.unicode and e.unicode.isprintable() and len(self.buf) < 80:
                self.buf += e.unicode
            return True
        if self.modo == "lista" and not self.mensaje:
            if e.key == pg.K_BACKSPACE:
                self.cambiar_filtro(self.filtro[:-1])
                return True
            if e.unicode and e.unicode.isprintable():
                self.cambiar_filtro(self.filtro + e.unicode)
                return True
        return False


def main():
    args = sys.argv[1:]
    if args[:1] == ["--vigilar"]:
        vigilar(args[1], args[2] == "1")
        return
    shot = args[args.index("--shot") + 1] if "--shot" in args else None
    modo_shot = args[args.index("--modo") + 1] if "--modo" in args else None
    os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
    import pygame

    pygame.init()
    pygame.font.init()
    pygame.joystick.init()
    if shot:
        screen = pygame.Surface((1920, 1080))
    else:
        pygame.mouse.set_visible(False)
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.display.set_caption("Retroal Grabar Video")
    pads = []
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        pads.append(j)

    app = App(pygame, screen)
    if shot:
        if modo_shot == "lista":
            app.juegos = ["1942", "Metal Slug", "Pac-Man", "Street Fighter II", "Tetris"]
            app.abrir_lista()
            app.cambiar_filtro("s")
        elif modo_shot == "teclado":
            app.abrir_teclado("nombre")
        elif modo_shot == "resultado":
            app.resultado, app.modo = ("/userdata/videos_ffmpeg/Partida (Metal Slug) 20261223-120000.mp4", 734003200), "resultado"
        elif modo_shot == "grabando":
            app.est = {"pid": 1, "ruta": "/userdata/videos_ffmpeg/Partida (Metal Slug) 20261223-120000.mp4",
                       "nombre": "Partida", "juego": "Metal Slug", "formato": "MP4", "inicio": time.time() - 754,
                       "encoder": "h264_vaapi"}
            app.modo = "grabando"
        app.draw()
        pygame.image.save(screen, shot)
        return

    clock = pygame.time.Clock()
    hat, ejes = (0, 0), [0.0, 0.0]
    mantenido, desde, ultimo = (0, 0), 0.0, 0.0
    while not app.salir:
        clock.tick(30)
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                app.salir = True
            elif e.type == pygame.KEYDOWN:
                if app.tecla_fisica(e):
                    continue
                if e.key in (pygame.K_ESCAPE, pygame.K_q):
                    app.boton_b()
                elif e.key == pygame.K_LEFT:
                    app.mover(-1, 0)
                elif e.key == pygame.K_RIGHT:
                    app.mover(1, 0)
                elif e.key == pygame.K_UP:
                    app.mover(0, -1)
                elif e.key == pygame.K_DOWN:
                    app.mover(0, 1)
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    app.boton_a()
            elif e.type == pygame.JOYHATMOTION:
                hat = (e.value[0], -e.value[1])
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button == 0:
                    app.boton_a()
                elif e.button == 1:
                    app.boton_b()
                elif e.button in (2, 3) and app.modo == "lista" and not app.mensaje and not app.ocupado:
                    app.abrir_teclado("filtro")
                elif e.button in (6, 7, 9) and app.modo == "teclado":
                    app.cerrar_teclado(True)
            elif e.type == pygame.JOYAXISMOTION and e.axis in (0, 1):
                ejes[e.axis] = e.value
        # Dirección mantenida (cruceta o palanca): mueve al pulsar y, si se sigue manteniendo, repite rápido
        dx = hat[0] or (1 if ejes[0] > 0.7 else -1 if ejes[0] < -0.7 else 0)
        dy = hat[1] or (1 if ejes[1] > 0.7 else -1 if ejes[1] < -0.7 else 0)
        now = time.time()
        if (dx, dy) != mantenido:
            mantenido, desde, ultimo = (dx, dy), now, now
            if mantenido != (0, 0):
                app.mover(dx, dy)
        elif mantenido != (0, 0) and now - desde > 0.35 and now - ultimo > 0.06:
            ultimo = now
            # en horizontal solo repite en el teclado en pantalla (no cambia formato/calidad sin parar)
            if dy or app.modo == "teclado":
                app.mover(dx, dy)
        app.draw()
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()

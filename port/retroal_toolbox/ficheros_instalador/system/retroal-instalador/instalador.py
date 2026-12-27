#!/usr/bin/env python3
"""Instalador de Arcades Retroal para Batocera.

Muestra una única lista agrupada en ports, scripts y servicios, que se rellena consultando
https://toolbox.retroal.com/api/info_<tipo>.php.
- Ports y servicios: descarga el .rar, lo descomprime y ejecuta el instalar.sh
  que lleva dentro (si falta, muestra un error).
- Scripts: descarga el .rar, lo descomprime y copia su contenido a roms/scripts.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urlparse

API_BASE = os.environ.get("RETROAL_API_BASE", "https://toolbox.retroal.com/api/")
ALLOWED_HOST = urlparse(API_BASE).hostname
# (clave interna, nombre, API, texto cuando no hay elementos); en pantalla se muestran todos en una sola lista
TABS = [
    ("ports", "PORTS", "info_ports.php", "No hay ports disponibles"),
    ("scripts", "SCRIPTS", "info_scripts.php", "No hay scripts disponibles"),
    ("servicios", "SERVICIOS", "info_servicios.php", "No hay servicios disponibles"),
]
SCRIPTS_DIR = os.environ.get("RETROAL_SCRIPTS_DIR", "/userdata/roms/scripts")
BASE_DIR = os.environ.get("RETROAL_INST_DIR", "/userdata/system/retroal-instalador")
TMP_DIR = os.path.join(BASE_DIR, "tmp")
REGISTRY = os.path.join(BASE_DIR, "instalados.json")
VERSION_FILE = os.path.join(BASE_DIR, "version.txt")  # versión de la ToolBox instalada (V1, V2...)
UPDATE_API = "info_toolbox.php"
INACTIVOS_API = "info_inactivos.php"
ES_INPUT_CFG = os.environ.get("RETROAL_ES_INPUT", "/userdata/system/configs/emulationstation/es_input.cfg")
BOTON_HOTKEY = 8  # botón Guía/Hotkey del mando (en el teclado, H)
# Teclado en pantalla para la contraseña; la última fila son acciones
TECLADO = ["ABCDEFGHIJKLM", "NOPQRSTUVWXYZ", "abcdefghijklm", "nopqrstuvwxyz", "0123456789"]
TECLADO_ACCIONES = [("BORRAR", "del"), ("ACEPTAR", "ok"), ("CANCELAR", "cancel")]
INACTIVO = (255, 150, 30)  # color de los elementos inactivos
UPDATE_SCRIPT = "instalador_retroal_toolbox.sh"
LOCK_SECONDS = 300  # pasado este tiempo instalando, se permite salir por si el script se cuelga
# Los instalar.sh dejan aquí un script por colección a activar; se aplican al salir reiniciando ES
RELEVO_DIR = "/tmp/retroal-relevo.d"

# Paleta de recreativa de los 90: fondo casi negro azulado y neones saturados
BG = (6, 2, 20)
PANEL = (20, 8, 48)
PANEL_BORDER = (110, 50, 190)
ACCENT = (0, 240, 255)
MAGENTA = (255, 40, 200)
YELLOW = (255, 230, 0)
TEXT = (240, 240, 255)
MUTED = (160, 150, 210)
OK = (60, 255, 130)
ERR = (255, 70, 90)
WARN = (255, 190, 30)

FONT_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf"]
FONT_BOLD_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf", "C:/Windows/Fonts/consolab.ttf"]


COLORES_CSS = {
    "red": (255, 70, 90), "green": (60, 255, 130), "lime": (60, 255, 130), "blue": (90, 140, 255),
    "yellow": (255, 230, 0), "orange": (255, 160, 30), "cyan": (0, 240, 255), "aqua": (0, 240, 255),
    "magenta": (255, 40, 200), "fuchsia": (255, 40, 200), "pink": (255, 130, 200), "purple": (190, 110, 255),
    "white": (255, 255, 255), "gray": (160, 150, 210), "grey": (160, 150, 210), "silver": (200, 200, 220),
    "gold": (255, 200, 30), "teal": (0, 200, 190), "black": (0, 0, 0),
}


def color_css(valor):
    """Color CSS (#rgb, #rrggbb, rgb(r,g,b) o nombre) -> (r, g, b) o None."""
    v = (valor or "").strip().lower()
    if v in COLORES_CSS:
        return COLORES_CSS[v]
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", v)
    if m:
        return tuple(min(255, int(g)) for g in m.groups())
    return None


class _ParserHtml(HTMLParser):
    """Convierte el HTML sencillo de las descripciones en bloques: {tipo, nivel, etiqueta, trozos}.
    Cada trozo es (texto, negrita, cursiva, subrayado, color) o "\\n" para un salto de línea."""
    BLOQUES = {"p", "div", "h1", "h2", "h3", "h4", "li"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.bloques, self.actual, self.estilos, self.listas = [], None, [(False, False, False, None)], []

    def _nuevo(self, tipo, etiqueta=""):
        self._cerrar()
        self.actual = {"tipo": tipo, "nivel": max(0, len(self.listas) - (1 if tipo == "li" else 0)),
                       "etiqueta": etiqueta, "trozos": []}

    def _cerrar(self):
        a, self.actual = self.actual, None
        if a and (a["trozos"] or a["tipo"] == "li"):
            self.bloques.append(a)

    def _trozos(self):
        if self.actual is None:
            self._nuevo("p")
        return self.actual["trozos"]

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("ul", "ol"):
            self._cerrar()
            self.listas.append([tag, 0])
        elif tag == "li":
            etiqueta = "•"
            if self.listas:
                self.listas[-1][1] += 1
                if self.listas[-1][0] == "ol":
                    etiqueta = "%d." % self.listas[-1][1]
            self._nuevo("li", etiqueta)
        elif tag in self.BLOQUES:
            self._nuevo(tag)
        elif tag == "br":
            self._trozos().append("\n")
        elif tag == "hr":
            self._cerrar()
            self.bloques.append({"tipo": "hr", "nivel": 0, "etiqueta": "", "trozos": []})
        elif tag in ("b", "strong", "i", "em", "u", "span", "font"):
            n, i, u, c = self.estilos[-1]
            if tag in ("b", "strong"):
                n = True
            elif tag in ("i", "em"):
                i = True
            elif tag == "u":
                u = True
            elif tag in ("span", "font"):
                css = a.get("style") or ""
                m = re.search(r"(?:^|;)\s*color\s*:\s*([^;]+)", css, re.I)
                cc = color_css(m.group(1)) if m else color_css(a.get("color"))
                c = cc or c
            self.estilos.append((n, i, u, c))

    def handle_endtag(self, tag):
        if tag in ("b", "strong", "i", "em", "u", "span", "font"):
            if len(self.estilos) > 1:
                self.estilos.pop()
        elif tag in ("ul", "ol"):
            self._cerrar()
            if self.listas:
                self.listas.pop()
        elif tag in self.BLOQUES:
            self._cerrar()

    def handle_data(self, data):
        t = re.sub(r"\s+", " ", data)
        if t.strip() or (t and self.actual and self.actual["trozos"]):
            n, i, u, c = self.estilos[-1]
            self._trozos().append((t, n, i, u, c))


def bloques_html(texto):
    """Bloques de una descripción: HTML sencillo o, si no tiene etiquetas, texto plano (una línea = un párrafo)."""
    texto = (texto or "").strip()
    if not re.search(r"<\s*/?\s*[a-zA-Z][^>]*>", texto):
        out = []
        for ln in texto.replace("\r", "").split("\n"):
            out.append({"tipo": "p", "nivel": 0, "etiqueta": "", "trozos": [(ln, False, False, False, None)] if ln.strip() else []})
        return out
    p = _ParserHtml()
    p.feed(texto)
    p.close()
    p._cerrar()
    return p.bloques


# Estilo de cada tipo de bloque: (tamaño, negrita, color, espacio antes, espacio después) en unidades de pantalla de 1080p
ESTILO_BLOQUE = {
    "h1": (31, True, YELLOW, 12, 6), "h2": (26, True, ACCENT, 10, 5), "h3": (23, True, MAGENTA, 8, 4),
    "h4": (21, True, MAGENTA, 6, 3), "p": (21, False, TEXT, 0, 6), "div": (21, False, TEXT, 0, 6),
    "li": (21, False, TEXT, 0, 3), "hr": (21, False, TEXT, 6, 8),
}


def maquetar_html(bloques, ancho, fuente, s):
    """Coloca los bloques en líneas. `fuente(tamaño, negrita, cursiva, subrayado)` devuelve una pygame Font.
    Devuelve (operaciones, alto): ("t", x, y, texto, fuente, color) y ("hr", y, x1, x2) relativos a la esquina superior."""
    ops, y, primero = [], 0, True
    for b in bloques:
        tam, negrita_b, color_b, antes, despues = ESTILO_BLOQUE.get(b["tipo"], ESTILO_BLOQUE["p"])
        if b["tipo"] == "hr":
            y += 0 if primero else int(antes * s)
            ops.append(("hr", y + int(2 * s), 0, ancho))
            y += int((despues + 4) * s)
            primero = False
            continue
        sangria = int(b["nivel"] * 34 * s) + (int(46 * s) if b["tipo"] == "li" else 0)
        fb = fuente(tam, negrita_b, False, False)
        if not b["trozos"] and b["tipo"] != "li":
            y += fb.get_linesize() // 2  # línea vacía del texto plano
            continue
        if not primero:
            y += int(antes * s)
        primero = False
        if b["tipo"] == "li":
            etq = fuente(tam, True, False, False)
            ops.append(("t", sangria - int(46 * s), y, b["etiqueta"], etq, ACCENT))
        limite = max(40, ancho - sangria)
        x, linea, alto = 0, [], fb.get_linesize()
        pendiente = False

        def volcar():
            nonlocal y, x, linea, alto
            for (px, texto, f, c) in linea:
                ops.append(("t", sangria + px, y, texto, f, c))
            y += alto
            x, linea, alto = 0, [], fb.get_linesize()

        for tr in b["trozos"]:
            if tr == "\n":
                volcar()
                pendiente = False
                continue
            texto, neg, cur, sub, col = tr
            f = fuente(tam, negrita_b or neg, cur, sub)
            c = col or color_b
            for tok in re.findall(r"\s+|\S+", texto):
                if tok.isspace():
                    pendiente = bool(linea)
                    continue
                esp = f.size(" ")[0] if (pendiente and linea) else 0
                w = f.size(tok)[0]
                if linea and x + esp + w > limite:
                    volcar()
                    esp = 0
                x += esp
                while w > limite:  # palabra más larga que la línea
                    n = len(tok)
                    while n > 1 and f.size(tok[:n])[0] > limite:
                        n -= 1
                    linea.append((x, tok[:n], f, c))
                    alto = max(alto, f.get_linesize())
                    volcar()
                    tok = tok[n:]
                    w = f.size(tok)[0]
                linea.append((x, tok, f, c))
                alto = max(alto, f.get_linesize())
                x += w
                pendiente = False
        if linea or b["tipo"] == "li":
            volcar()
        y += int(despues * s)
    return ops, max(0, y)


class InstallError(Exception):
    pass


def batocera_version():
    """Versión mayor de Batocera (p. ej. 43) o None si no se puede determinar."""
    txt = os.environ.get("RETROAL_BATOCERA_VERSION", "")
    if not txt:
        try:
            with open("/usr/share/batocera/batocera.version", encoding="utf-8") as f:
                txt = f.read()
        except OSError:
            return None
    m = re.match(r"\s*(\d+)", txt)
    return int(m.group(1)) if m else None


def batocera_etiqueta():
    """Texto de la cabecera: "43.1 - GOLD 8TB" si la versión de la máquina incluye el modelo; si no, solo "43.1"."""
    txt = os.environ.get("RETROAL_BATOCERA_VERSION", "")
    if not txt:
        try:
            with open("/usr/share/batocera/batocera.version", encoding="utf-8") as f:
                txt = f.read()
        except OSError:
            return None
    m = re.match(r"\s*(\d+(?:\.\d+)*)(.*)", txt.strip(), re.S)
    if not m:
        return None
    partes = [p.strip() for p in m.group(2).split(" - ")]
    # "43.1   604 - GOLD 8TB - ARCADES RETROAL ...": tras el número de compilación viene el modelo
    if len(partes) > 1 and re.match(r"\d+$", partes[0]) and partes[1]:
        return "%s - %s" % (m.group(1), partes[1])
    return m.group(1)


def _num(v):
    m = re.match(r"\s*(\d+)", str(v or ""))
    return int(m.group(1)) if m else None


def rango_batocera(p):
    d, h = _num(p.get("batocera_desde")), _num(p.get("batocera_hasta"))
    if d is None and h is None:
        return ""
    if d is not None and h is not None:
        return "Batocera %d-%d" % (d, h) if d != h else "Batocera %d" % d
    return "Batocera desde %d" % d if d is not None else "Batocera hasta %d" % h


def compatible(p, ver):
    """True si la versión de Batocera entra en el rango desde/hasta del elemento (sin límite si va vacío)."""
    if ver is None:
        return True
    d, h = _num(p.get("batocera_desde")), _num(p.get("batocera_hasta"))
    return (d is None or ver >= d) and (h is None or ver <= h)


def fetch_ports(api):
    req = urllib.request.Request(API_BASE + api, headers={"User-Agent": "retroal-instalador"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    if not isinstance(data, list):
        raise InstallError("Respuesta no válida del servidor")
    return [p for p in data if isinstance(p, dict) and p.get("titulo") and p.get("enlace")]


def fetch_inactivos(clave):
    """Pide al servidor los elementos inactivos (requiere contraseña; el servidor solo guarda su hash)."""
    body = json.dumps({"clave": clave}).encode("utf-8")
    req = urllib.request.Request(API_BASE + INACTIVOS_API, data=body, headers={
        "User-Agent": "retroal-instalador", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read().decode("utf-8"))
        except ValueError:
            raise InstallError("Error del servidor (%s)" % e.code)
    if isinstance(data, dict) and data.get("error"):
        raise InstallError("Contraseña incorrecta" if data.get("status") == 403 else str(data["error"]))
    if not isinstance(data, list):
        raise InstallError("Respuesta no válida del servidor")
    return [p for p in data if isinstance(p, dict) and p.get("titulo") and p.get("enlace") and p.get("seccion") in
            [t[0] for t in TABS]]


def _vnum(v):
    m = re.match(r"\s*V(\d+)\s*$", str(v or ""), re.I)
    return int(m.group(1)) if m else None


def installed_version():
    """Versión de la ToolBox instalada (V1, V2...); V0 si no hay registro (instalación anterior al control de versiones)."""
    try:
        with open(VERSION_FILE, encoding="utf-8") as f:
            v = f.read().strip().upper()
        return v if _vnum(v) is not None else "V0"
    except OSError:
        return "V0"


def fetch_update():
    """Consulta la API y devuelve {version, enlace} si hay una versión superior a la instalada, si no None."""
    req = urllib.request.Request(API_BASE + UPDATE_API, headers={"User-Agent": "retroal-instalador"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read().decode("utf-8"))
    if not isinstance(data, dict) or not data.get("enlace"):
        return None
    remote, local = _vnum(data.get("version")), _vnum(installed_version())
    if remote is None or local is None or remote <= local:
        return None
    return {"version": str(data["version"]).strip().upper(), "enlace": data["enlace"]}


def reg_key(kind, titulo):
    return kind + "|" + titulo.strip().lower()


def load_registry():
    try:
        with open(REGISTRY, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_registry(kind, titulo, version):
    reg = load_registry()
    reg[reg_key(kind, titulo)] = {"version": version, "fecha": time.strftime("%Y-%m-%d %H:%M")}
    os.makedirs(BASE_DIR, exist_ok=True)
    with open(REGISTRY, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=1)


def install_status(kind, p, reg):
    """None = no instalado, "ok" = actualizado, "update" = hay otra versión disponible."""
    r = reg.get(reg_key(kind, p["titulo"]))
    if not r:
        return None, ""
    have, want = (r.get("version") or "").strip(), (p.get("version") or "").strip()
    if want and have.lower() != want.lower():
        return "update", have
    return "ok", have


def check_url(url):
    u = urlparse(url)
    if u.scheme != "https" or u.hostname != ALLOWED_HOST:
        raise InstallError("Enlace no permitido: " + url)


def extract(rar, dest):
    os.makedirs(dest, exist_ok=True)
    cmds = [
        ["unrar", "x", "-y", "-idq", rar, dest + os.sep],
        ["7z", "x", "-y", "-o" + dest, rar],
        ["bsdtar", "-xf", rar, "-C", dest],
    ]
    for cmd in cmds:
        if shutil.which(cmd[0]):
            r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if r.returncode == 0:
                return
    raise InstallError("No se pudo descomprimir el .rar (falta unrar/7z/bsdtar)")


def fix_line_endings(root):
    """Los .rar creados en Windows pueden traer CRLF, que rompe los scripts de bash."""
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith((".sh", ".py", ".keys", ".conf")):
                path = os.path.join(dirpath, name)
                with open(path, "rb") as f:
                    data = f.read()
                if b"\r\n" in data:
                    with open(path, "wb") as f:
                        f.write(data.replace(b"\r\n", b"\n"))


def find_installer(root, name="instalar.sh"):
    best = None
    for dirpath, _dirs, files in os.walk(root):
        if name in files:
            depth = dirpath[len(root):].count(os.sep)
            if best is None or depth < best[0]:
                best = (depth, dirpath)
    return best[1] if best else None


def reload_games():
    """Pide a EmulationStation que recargue las listas de juegos."""
    try:
        urllib.request.urlopen("http://127.0.0.1:1234/reloadgames", timeout=10).read()
        return True
    except Exception:
        return False


def content_root(root):
    """Si el rar solo trae una carpeta, el contenido real está dentro de ella."""
    entries = os.listdir(root)
    if len(entries) == 1 and os.path.isdir(os.path.join(root, entries[0])):
        return os.path.join(root, entries[0])
    return root


def copy_scripts(root, dest):
    """Copia el contenido de root a dest (sobrescribiendo) y devuelve los nombres copiados."""
    os.makedirs(dest, exist_ok=True)
    names = []
    for name in sorted(os.listdir(root)):
        src, dst = os.path.join(root, name), os.path.join(dest, name)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)
        names.append(name)
    for dirpath, _dirs, files in os.walk(dest):
        for name in files:
            if name.endswith(".sh"):
                os.chmod(os.path.join(dirpath, name), 0o755)
    return names


class App:
    def __init__(self, pg, screen):
        self.pg = pg
        self.screen = screen
        self.w, self.h = screen.get_size()
        self.s = self.h / 1080.0
        self.fonts = {}
        self.main = {"items": [], "sel": 0, "scroll": 0.0, "status": "Consultando…"}  # lista única con ports, scripts y servicios
        self.sections = [None] * len(TABS)  # (items, error) de cada tipo, o None mientras se consulta
        self.mode = "list"  # list | install
        self.log = []
        self.progress = None  # 0..1 o None
        self.state = ""  # "", "ok", "error"
        self.busy = False
        self.started = 0.0
        self.lock = threading.Lock()
        self.checked = set()  # índices marcados en la lista
        self.desc_scroll = 0  # píxeles desplazados en la descripción del elemento elegido
        self._desc_cache = {}
        self._desc_id = None
        self.bat_ver = batocera_version()
        self.bat_txt = batocera_etiqueta()
        self.avisos = []
        self.log_off = 0  # líneas desplazadas hacia arriba en el log final
        self.install_btn = None
        self.version = installed_version()
        self.update = None  # {version, enlace} cuando hay una versión nueva de la ToolBox
        self.confirm = False  # diálogo «¿Actualizar?» abierto
        self.confirm_ok = False
        self.confirm_axis = 0.0
        self.confirm_rects = []
        self.restart = False  # tras actualizarse, al volver se relanza la ToolBox
        self.rects = []
        self.clave = ""  # contraseña validada; con valor = modo inactivos activado
        self.inactivos = []  # elementos inactivos descargados del servidor
        self.pw_open = False  # diálogo de contraseña abierto
        self.pw_text = ""
        self.pw_cur = [0, 0]  # fila, columna del teclado en pantalla
        self.pw_msg = ""
        self.pw_busy = False
        self.pw_axis = 0.0
        self.pw_keys = []  # (rect, fila, columna) para el ratón

    @property
    def ports(self):
        return self.main["items"]

    @property
    def sel(self):
        return self.main["sel"]

    @sel.setter
    def sel(self, v):
        self.main["sel"] = v

    @property
    def scroll(self):
        return self.main["scroll"]

    @scroll.setter
    def scroll(self, v):
        self.main["scroll"] = v

    @property
    def status(self):
        return self.main["status"]

    def rebuild(self):
        """Une los tres tipos (ports, scripts, servicios) en una sola lista; cada elemento recuerda su tipo."""
        items, errors = [], []
        for idx, sec in enumerate(self.sections):
            if sec is None:
                continue
            its, err = sec
            if err:
                errors.append(err)
            items.extend(dict(p, _kind=TABS[idx][0]) for p in its)
            items.extend(dict(p, _kind=TABS[idx][0], _inactivo=True) for p in self.inactivos if p["seccion"] == TABS[idx][0])
        loading = any(s is None for s in self.sections)
        if items:
            status = ""
        elif loading:
            status = "Consultando…"
        elif errors:
            status = "No se pudo consultar el servidor: %s" % errors[0]
        else:
            status = "No hay nada disponible"
        self.main["items"] = items
        self.main["status"] = status
        self.main["sel"] = min(self.main["sel"], max(0, len(items) - 1))
        self.checked = set()

    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            paths = FONT_BOLD_PATHS if bold else FONT_PATHS
            path = next((p for p in paths if os.path.exists(p)), None)
            self.fonts[key] = self.pg.font.Font(path, max(8, int(size * self.s)))
        return self.fonts[key]

    def font_estilo(self, size, bold=False, italic=False, underline=False):
        if not (italic or underline):
            return self.font(size, bold)
        key = (size, bold, italic, underline)
        if key not in self.fonts:
            paths = FONT_BOLD_PATHS if bold else FONT_PATHS
            path = next((p for p in paths if os.path.exists(p)), None)
            f = self.pg.font.Font(path, max(8, int(size * self.s)))
            f.set_italic(italic)
            f.set_underline(underline)
            self.fonts[key] = f
        return self.fonts[key]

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

    def draw_hints(self, items, x, y, font):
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

    def neon_rect(self, r, fill, color, width=2):
        """Marco de recreativa: esquinas rectas, borde de neón y un segundo borde tenue por dentro."""
        pg, s, scr = self.pg, self.s, self.screen
        pg.draw.rect(scr, fill, r)
        pg.draw.rect(scr, color, r, width=max(2, int(width * s)))
        inner = r.inflate(-int(12 * s), -int(12 * s))
        if inner.width > 0 and inner.height > 0:
            dim = tuple(c // 3 for c in color)
            pg.draw.rect(scr, dim, inner, width=1)

    def draw_background(self):
        """Rejilla en perspectiva estilo synthwave con degradado de horizonte."""
        pg, s, scr = self.pg, self.s, self.screen
        scr.fill(BG)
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
            # Scanlines CRT
            for y in range(0, self.h, 4):
                pg.draw.line(bg, (0, 0, 0), (0, y), (self.w, y))
            bg.set_alpha(None)
            self._bg = bg
        scr.blit(self._bg, (0, 0))

    def draw_scanlines(self):
        if "_scan" not in self.__dict__:
            sc = self.pg.Surface((self.w, self.h), self.pg.SRCALPHA)
            for y in range(0, self.h, 3):
                self.pg.draw.line(sc, (0, 0, 0, 55), (0, y), (self.w, y))
            self._scan = sc
        self.screen.blit(self._scan, (0, 0))

    def glow_text(self, text, size, color, shadow, x, y, center=False):
        f = self.font(size, True)
        d = max(2, int(size * 0.07 * self.s))
        img = f.render(text, True, color)
        if center:
            x = (self.w - img.get_width()) // 2
        self.screen.blit(f.render(text, True, shadow), (x + d, y + d))
        self.screen.blit(f.render(text, True, shadow), (x + d * 2, y + d * 2))
        self.screen.blit(img, (x, y))

    def wrap(self, font, text, width):
        lines, cur = [], ""
        for word in text.split():
            test = (cur + " " + word).strip()
            if font.size(test)[0] <= width:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        return lines

    # --- datos ---
    def load(self):
        def work(idx):
            try:
                res = (fetch_ports(TABS[idx][2]), None)
            except Exception as e:
                res = ([], str(e))
            with self.lock:
                self.sections[idx] = res
                self.rebuild()
        with self.lock:
            self.sections = [None] * len(TABS)
            self.rebuild()
        for i in range(len(TABS)):
            threading.Thread(target=work, args=(i,), daemon=True).start()

        if self.clave:
            def work_inactivos():
                try:
                    its = fetch_inactivos(self.clave)
                except Exception:
                    return
                with self.lock:
                    self.inactivos = its
                    self.rebuild()
            threading.Thread(target=work_inactivos, daemon=True).start()

        def check():
            try:
                upd = fetch_update()
            except Exception:
                return  # sin internet o API caída: la ToolBox sigue funcionando sin aviso
            with self.lock:
                self.update = upd
        threading.Thread(target=check, daemon=True).start()

    # --- modo ports inactivos (Hotkey) ---
    def hotkey(self):
        """Hotkey: con el modo activo lo desactiva; si no, pide la contraseña."""
        if self.busy or self.mode != "list" or self.confirm or self.pw_open:
            return
        if self.clave:
            self.clave, self.inactivos = "", []
            with self.lock:
                self.rebuild()
        else:
            self.pw_open, self.pw_text, self.pw_msg, self.pw_cur = True, "", "", [0, 0]

    def pw_rows(self):
        return TECLADO + [[a[0] for a in TECLADO_ACCIONES]]

    def pw_press(self, accion):
        if accion == "del":
            self.pw_text = self.pw_text[:-1]
        elif accion == "cancel":
            self.pw_open = False
        elif accion == "ok":
            self.pw_submit()
        elif len(self.pw_text) < 40:
            self.pw_text += accion

    def pw_submit(self):
        if self.pw_busy or not self.pw_text:
            return
        self.pw_busy, self.pw_msg = True, "Comprobando…"
        clave = self.pw_text

        def work():
            try:
                its = fetch_inactivos(clave)
            except Exception as e:
                self.pw_msg, self.pw_text = str(e), ""
            else:
                with self.lock:
                    self.clave, self.inactivos, self.pw_open = clave, its, False
                    self.rebuild()
            self.pw_busy = False
        threading.Thread(target=work, daemon=True).start()

    def pw_move(self, dr, dc):
        rows = self.pw_rows()
        r, c = self.pw_cur
        r = (r + dr) % len(rows)
        c = min(c, len(rows[r]) - 1)
        c = (c + dc) % len(rows[r])
        self.pw_cur = [r, c]

    def pw_accion_en(self, r, c):
        if r == len(TECLADO):
            return TECLADO_ACCIONES[c][1]
        return TECLADO[r][c]

    def pw_event(self, e):
        pg = self.pg
        if self.pw_busy:
            return
        if e.type == pg.KEYDOWN:
            if e.key == pg.K_ESCAPE:
                self.pw_open = False
            elif e.key in (pg.K_RETURN, pg.K_KP_ENTER):
                self.pw_submit()
            elif e.key == pg.K_BACKSPACE:
                self.pw_press("del")
            elif e.unicode and e.unicode.isprintable() and e.key != pg.K_TAB:
                self.pw_press(e.unicode)
            elif e.key == pg.K_UP:
                self.pw_move(-1, 0)
            elif e.key == pg.K_DOWN:
                self.pw_move(1, 0)
            elif e.key == pg.K_LEFT:
                self.pw_move(0, -1)
            elif e.key == pg.K_RIGHT:
                self.pw_move(0, 1)
        elif e.type == pg.JOYHATMOTION:
            self.pw_move(-e.value[1], e.value[0])
        elif e.type == pg.JOYAXISMOTION and e.axis in (0, 1) and abs(e.value) > 0.7 and time.time() - self.pw_axis > 0.22:
            self.pw_axis = time.time()
            d = 1 if e.value > 0 else -1
            self.pw_move(d, 0) if e.axis == 1 else self.pw_move(0, d)
        elif e.type == pg.JOYBUTTONDOWN:
            if e.button == 0:
                self.pw_press(self.pw_accion_en(*self.pw_cur))
            elif e.button == 1 or e.button == BOTON_HOTKEY:
                self.pw_open = False
            elif e.button == 2:
                self.pw_press("del")
            elif e.button == 7:
                self.pw_submit()
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
            for r, i, j in self.pw_keys:
                if r.collidepoint(e.pos):
                    self.pw_cur = [i, j]
                    self.pw_press(self.pw_accion_en(i, j))

    def draw_pw(self):
        pg, s, scr = self.pg, self.s, self.screen
        veil = pg.Surface((self.w, self.h), pg.SRCALPHA)
        veil.fill((0, 0, 0, 200))
        scr.blit(veil, (0, 0))
        box = pg.Rect(0, 0, int(1200 * s), int(760 * s))
        box.center = (self.w // 2, self.h // 2)
        self.neon_rect(box, (8, 4, 26), INACTIVO, 5)
        t1 = self.font(38, True).render("PORTS INACTIVOS · CONTRASEÑA", True, INACTIVO)
        scr.blit(t1, (box.centerx - t1.get_width() // 2, box.y + int(24 * s)))
        field = pg.Rect(box.x + int(100 * s), box.y + int(90 * s), box.width - int(200 * s), int(64 * s))
        self.neon_rect(field, BG, ACCENT)
        txt = self.font(36, True).render("*" * len(self.pw_text) + ("_" if int(time.time() * 2) % 2 == 0 else ""), True, TEXT)
        scr.blit(txt, (field.x + int(20 * s), field.centery - txt.get_height() // 2))
        if self.pw_msg:
            m = self.font(26).render(self.pw_msg, True, OK if self.pw_busy else ERR)
            scr.blit(m, (box.centerx - m.get_width() // 2, field.bottom + int(8 * s)))
        self.pw_keys = []
        kw, kh, kg = int(70 * s), int(62 * s), int(8 * s)
        y = field.bottom + int(56 * s)
        for i, fila in enumerate(self.pw_rows()):
            acciones = i == len(TECLADO)
            w = int(240 * s) if acciones else kw
            total = len(fila) * w + (len(fila) - 1) * kg
            x = box.centerx - total // 2
            for j, ch in enumerate(fila):
                r = pg.Rect(x + j * (w + kg), y, w, kh)
                act = self.pw_cur == [i, j]
                self.neon_rect(r, MAGENTA if act else PANEL, YELLOW if act else PANEL_BORDER)
                img = self.font(28, True).render(ch, True, TEXT if act else MUTED)
                scr.blit(img, (r.centerx - img.get_width() // 2, r.centery - img.get_height() // 2))
                self.pw_keys.append((r, i, j))
            y += kh + kg
        self.draw_hints([("updown", "Mover"), ("b", "Elegir"), ("x", "Borrar"), ("start", "Aceptar"), ("a", "Cancelar")],
                        box.x + int(40 * s), box.bottom - int(60 * s), self.font(24))

    def start_update(self):
        if self.busy or not self.update or self.mode != "list":
            return
        upd = self.update
        self.busy = True
        self.started = time.time()
        self.mode = "install"
        self.log, self.state, self.progress = [], "", None
        self.log_off = 0
        threading.Thread(target=self.update_self, args=(upd,), daemon=True).start()

    def update_self(self, upd):
        """Descarga el .rar de la ToolBox, ejecuta su instalador_retroal_toolbox.sh (que se borra a sí mismo y a
        ficheros_instalador al acabar bien) y elimina la carpeta temporal."""
        work = os.path.join(TMP_DIR, "toolbox_update")
        try:
            self.say("=== Actualizando Retroal ToolBox %s → %s ===" % (self.version, upd["version"]))
            check_url(upd["enlace"])
            shutil.rmtree(work, ignore_errors=True)
            os.makedirs(work)
            rar = os.path.join(work, "retroal_toolbox.rar")
            self.say("Descargando Retroal ToolBox…")
            self.download(upd["enlace"], rar)
            self.say("Descomprimiendo…")
            dest = os.path.join(work, "contenido")
            extract(rar, dest)
            fix_line_endings(dest)
            folder = find_installer(dest, UPDATE_SCRIPT)
            if not folder or not os.path.isdir(os.path.join(folder, "ficheros_instalador")):
                raise InstallError("El paquete no trae %s y la carpeta ficheros_instalador" % UPDATE_SCRIPT)
            self.say("Ejecutando %s…" % UPDATE_SCRIPT)
            p = subprocess.Popen(["bash", os.path.join(folder, UPDATE_SCRIPT)], cwd=folder, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            for line in p.stdout:
                line = line.rstrip()
                if line:
                    self.say(line)
            if p.wait() != 0:
                raise InstallError("%s terminó con error (código %d)" % (UPDATE_SCRIPT, p.returncode))
            self.version = installed_version()
            if _vnum(self.version) != _vnum(upd["version"]):
                raise InstallError("La versión instalada es %s, se esperaba %s" % (self.version, upd["version"]))
            with self.lock:
                self.update = None
            self.restart = True
            self.say("✔ Retroal ToolBox actualizada a %s" % self.version)
            self.say("Pulsa B para reiniciar la ToolBox con la nueva versión")
            self.state = "ok"
        except Exception as e:
            self.say("✘ ERROR: %s" % e)
            self.state = "error"
        finally:
            shutil.rmtree(work, ignore_errors=True)
            self.progress = None
            self.busy = False

    def download(self, url, rar):
        req = urllib.request.Request(url, headers={"User-Agent": "retroal-instalador"})
        with urllib.request.urlopen(req, timeout=30) as r, open(rar, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            if "json" in (r.headers.get("Content-Type") or ""):
                raise InstallError("El servidor no ofrece el fichero")
            done = 0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                self.progress = done / total if total else None
        self.progress = None
        self.say("Descarga completada (%.1f MB)" % (os.path.getsize(rar) / 1048576.0))

    def say(self, text):
        with self.lock:
            self.log.append(text)
            self.log = self.log[-1000:]

    def scroll_log(self, d):
        if not self.busy:
            self.log_off = max(0, self.log_off + d)

    def ok_ver(self, i):
        return 0 <= i < len(self.ports) and compatible(self.ports[i], self.bat_ver)

    def toggle(self, i=None):
        i = self.sel if i is None else i
        if i < 0 or not self.ports or self.busy or not self.ok_ver(i):
            return
        marks = self.checked
        marks.symmetric_difference_update({i})

    def toggle_all(self):
        if not self.ports or self.busy:
            return
        marks = self.checked
        validos = {i for i in range(len(self.ports)) if self.ok_ver(i)}
        if validos and marks >= validos:
            marks.clear()
        else:
            marks.update(validos)

    def start_install(self):
        if self.sel < 0:  # fila «Actualizar ToolBox»: primero pide confirmación
            self.ask_update()
            return
        if self.busy or not self.ports:
            return
        marks = sorted(i for i in self.checked if self.ok_ver(i))
        if not marks and self.ok_ver(self.sel):  # sin marcar nada se instala el elegido
            marks = [self.sel]
        if not marks:
            return
        queue = [(self.ports[i], self.ports[i]["_kind"]) for i in marks]
        self.checked.clear()
        self.busy = True
        self.started = time.time()
        self.mode = "install"
        self.log, self.state, self.progress = [], "", None
        self.log_off = 0
        threading.Thread(target=self.install_all, args=(queue,), daemon=True).start()

    def install_all(self, queue):
        """Instala en serie todo lo marcado con un único log y al final muestra un resumen."""
        shutil.rmtree(RELEVO_DIR, ignore_errors=True)
        results = []  # (titulo, error o None, avisos)
        try:
            for n, (port, kind) in enumerate(queue, 1):
                self.say("=== [%d/%d] %s ===" % (n, len(queue), port["titulo"]))
                self.avisos = []
                try:
                    self.install(port, kind)
                    self.say("✔ Instalado: " + port["titulo"])
                    results.append((port["titulo"], None, self.avisos))
                except Exception as e:
                    self.say("✘ ERROR en %s: %s" % (port["titulo"], e))
                    results.append((port["titulo"], str(e), self.avisos))
            self.say("")
            self.say("=== RESUMEN ===")
            for titulo, err, avisos in results:
                self.say(("✔ " + titulo) if not err else ("✘ %s: %s" % (titulo, err)))
                for a in avisos:
                    self.say("   " + a)
            fallos = sum(1 for r in results if r[1])
            self.say("%d instalado(s), %d con error" % (len(results) - fallos, fallos))
            self.state = "error" if fallos == len(results) else ("warn" if fallos else "ok")
        finally:
            self.progress = None
            self.busy = False

    def install(self, port, kind):
        work = os.path.join(TMP_DIR, str(port.get("id") or "port"))
        try:
            check_url(port["enlace"])
            shutil.rmtree(work, ignore_errors=True)
            os.makedirs(work)
            rar = os.path.join(work, "paquete.rar")
            self.say("Descargando %s…" % port["titulo"])
            self.download(port["enlace"], rar)
            self.say("Descomprimiendo…")
            dest = os.path.join(work, "contenido")
            extract(rar, dest)
            fix_line_endings(dest)
            if kind == "scripts":
                root = content_root(dest)
                if not os.listdir(root):
                    raise InstallError("El paquete '%s' está vacío" % port["titulo"])
                self.say("Copiando a %s…" % SCRIPTS_DIR)
                for name in copy_scripts(root, SCRIPTS_DIR):
                    self.say("  " + name)
                self.mark_installed(kind, port)
                return
            folder = find_installer(dest)
            if not folder:
                raise InstallError("Falta el instalar.sh en el paquete '%s'" % port["titulo"])
            self.say("Ejecutando instalar.sh…")
            # El instalar.sh no recarga ES: se recarga una sola vez al salir de la ToolBox (al_salir)
            env = dict(os.environ, RETROAL_SIN_RECARGA="1")
            p = subprocess.Popen(["bash", os.path.join(folder, "instalar.sh")], cwd=folder, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", env=env)
            for line in p.stdout:
                line = line.rstrip()
                if line:
                    self.say(line)
                    if line.startswith("!!"):
                        self.avisos.append(line)
            if p.wait() != 0:
                raise InstallError("instalar.sh terminó con error (código %d)" % p.returncode)
            self.mark_installed(kind, port)
        finally:
            shutil.rmtree(work, ignore_errors=True)
            self.progress = None

    def mark_installed(self, kind, port):
        try:
            save_registry(kind, port["titulo"], str(port.get("version") or ""))
        except OSError:
            self.say("Aviso: no se pudo guardar el registro de versiones")

    def locked(self):
        return self.busy and time.time() - self.started < LOCK_SECONDS

    # --- navegación ---
    def move(self, d):
        """Mueve el foco; con una versión nueva de la ToolBox la fila de actualizar (sel = -1) va la primera."""
        lo = -1 if self.update else 0
        if len(self.ports) - lo == 0:
            return
        n = self.sel + d
        if n > len(self.ports) - 1:
            n = lo
        elif n < lo:
            n = len(self.ports) - 1
        self.sel = n

    def draw(self):
        scr, s = self.screen, self.s
        self.draw_background()
        self.glow_text("★ RETROAL TOOLBOX ★", 50, YELLOW, MAGENTA, 0, int(16 * s), center=True)
        vt = self.font(26, True).render(
            "TOOLBOX %s · BATOCERA %s" % (self.version, self.bat_txt or (self.bat_ver if self.bat_ver is not None else "?")), True, ACCENT)
        scr.blit(vt, (self.w - vt.get_width() - int(40 * s), int(30 * s)))
        if self.mode == "install":
            self.draw_install()
        else:
            self.draw_list()
            if self.confirm:
                self.draw_confirm()
            if self.pw_open:
                self.draw_pw()
        if self.clave:
            mt = self.font(26, True).render("MODO PORTS INACTIVOS · Hotkey: salir", True, INACTIVO)
            scr.blit(mt, (int(40 * s), int(30 * s)))
        if not self.pw_open and int(time.time() * 2) % 2 == 0:
            ic = self.font(24, True).render("INSERT COIN", True, MAGENTA)
            scr.blit(ic, ((self.w - ic.get_width()) // 2, self.h - int(50 * s)))
        self.draw_scanlines()

    def ask_update(self):
        if self.update and not self.busy:
            self.confirm, self.confirm_ok = True, False

    def answer_update(self, ok):
        self.confirm = False
        if ok:
            self.start_update()

    def confirm_event(self, e):
        pg = self.pg
        if e.type == pg.KEYDOWN:
            if e.key in (pg.K_LEFT, pg.K_RIGHT, pg.K_TAB):
                self.confirm_ok = not self.confirm_ok
            elif e.key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                self.answer_update(self.confirm_ok)
            elif e.key in (pg.K_ESCAPE, pg.K_q):
                self.answer_update(False)
        elif e.type == pg.JOYHATMOTION and e.value[0]:
            self.confirm_ok = not self.confirm_ok
        elif e.type == pg.JOYAXISMOTION and e.axis == 0 and abs(e.value) > 0.7 and time.time() - self.confirm_axis > 0.35:
            self.confirm_axis = time.time()
            self.confirm_ok = not self.confirm_ok
        elif e.type == pg.JOYBUTTONDOWN:
            if e.button == 0:
                self.answer_update(self.confirm_ok)
            elif e.button == 1:
                self.answer_update(False)
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
            for r, ok in self.confirm_rects:
                if r.collidepoint(e.pos):
                    self.answer_update(ok)

    def draw_confirm(self):
        pg, s, scr = self.pg, self.s, self.screen
        veil = pg.Surface((self.w, self.h), pg.SRCALPHA)
        veil.fill((0, 0, 0, 170))
        scr.blit(veil, (0, 0))
        with self.lock:
            upd = self.update
        box = pg.Rect(0, 0, int(1000 * s), int(330 * s))
        box.center = (self.w // 2, self.h // 2)
        self.neon_rect(box, (8, 4, 26), YELLOW, 5)
        t1 = self.font(38, True).render("¿Actualizar Retroal ToolBox a %s?" % (upd["version"] if upd else "?"), True, YELLOW)
        t2 = self.font(26).render("Se descargará e instalará la nueva versión y se reiniciará la app.", True, TEXT)
        scr.blit(t1, (box.centerx - t1.get_width() // 2, box.y + int(35 * s)))
        scr.blit(t2, (box.centerx - t2.get_width() // 2, box.y + int(110 * s)))
        self.confirm_rects = []
        for k, (label, ok) in enumerate((("ACEPTAR", True), ("CANCELAR", False))):
            r = pg.Rect(0, 0, int(300 * s), int(64 * s))
            r.center = (box.centerx + (-1 if k == 0 else 1) * int(190 * s), box.bottom - int(75 * s))
            act = self.confirm_ok == ok
            self.neon_rect(r, MAGENTA if act else PANEL, YELLOW if act else PANEL_BORDER)
            img = self.font(32, True).render(label, True, TEXT if act else MUTED)
            scr.blit(img, (r.centerx - img.get_width() // 2, r.centery - img.get_height() // 2))
            self.confirm_rects.append((r, ok))

    def status_label(self, p, reg):
        """Texto y color del estado de un elemento (no compatible, instalado, actualizable o su versión)."""
        if not compatible(p, self.bat_ver):
            return "✘ NO COMPATIBLE · " + rango_batocera(p), ERR
        st, have = install_status(p["_kind"], p, reg)
        ver = (p.get("version") or "").strip()
        pre = "⚠ INACTIVO · " if p.get("_inactivo") else ""
        if st == "ok":
            return pre + "✔ INSTALADO" + (" " + have if have else ""), OK
        if st:
            return pre + "⬆ ACTUALIZAR %s → %s" % (have or "?", ver), WARN
        return (pre + ver, INACTIVO) if p.get("_inactivo") else (ver, MUTED)

    def draw_list(self):
        pg, s, scr = self.pg, self.s, self.screen
        top, bottom = int(100 * s), self.h - int(90 * s)
        margin = int(120 * s)
        width = self.w - 2 * margin
        self.rects = []
        with self.lock:
            ports, status, upd = list(self.ports), self.status, self.update
        ofs = 1 if upd else 0  # la fila de actualizar ocupa el primer hueco
        reg = load_registry()
        if not ports:
            txt = self.font(34).render(status, True, ERR if "No se pudo" in status else MUTED)
            scr.blit(txt, ((self.w - txt.get_width()) // 2, self.h // 2))
        tf, bf = self.font(32, True), self.font(26)
        sf = self.font(26, True)
        box = int(36 * s)
        gap = int(24 * s)
        left_w = int(width * 0.40)  # columna de títulos; a su derecha, la descripción del elegido
        row_h, row_gap = int(66 * s), int(10 * s)
        title_w = left_w - int(30 * s) - box - int(20 * s) - int(16 * s)
        view = bottom - top
        self.sel = max(-ofs, min(self.sel, len(ports) - 1))
        if ports or upd:
            cy = (self.sel + ofs) * (row_h + row_gap)
            if cy < self.scroll:
                self.scroll = cy
            elif cy + row_h > self.scroll + view:
                self.scroll = cy + row_h - view
        scr.set_clip(pg.Rect(0, top, self.w, bottom - top))
        for i in range(-ofs, len(ports)):
            r = pg.Rect(margin, top + (i + ofs) * (row_h + row_gap) - int(self.scroll), left_w, row_h)
            if r.bottom < top or r.top > bottom:
                continue
            sel = i == self.sel
            if i < 0:
                blink = int(time.time() * 2) % 2 == 0
                self.neon_rect(r, (150, 20, 120) if blink else MAGENTA, YELLOW if sel else ACCENT, 5 if sel else 2)
                ut = tf.render("⬆ ACTUALIZAR TOOLBOX", True, YELLOW if sel else TEXT)
                scr.blit(ut, (r.x + int(30 * s), r.centery - ut.get_height() // 2))
                self.rects.append((r, i))
                continue
            p = ports[i]
            incomp = not compatible(p, self.bat_ver)
            inact = bool(p.get("_inactivo"))
            self.neon_rect(r, (60, 10, 28) if incomp else ((52, 28, 4) if inact else PANEL),
                           ERR if incomp else (YELLOW if sel and inact else (INACTIVO if inact else (ACCENT if sel else PANEL_BORDER))),
                           5 if sel else 2)
            cb = pg.Rect(r.x + int(30 * s), r.centery - box // 2, box, box)
            marcado = i in self.checked
            pg.draw.rect(scr, BG, cb)
            pg.draw.rect(scr, ERR if incomp else (OK if marcado else PANEL_BORDER), cb, width=max(2, int(3 * s)))
            if incomp:
                pg.draw.line(scr, ERR, (cb.x + box * 0.25, cb.y + box * 0.25), (cb.x + box * 0.75, cb.y + box * 0.75), max(3, int(5 * s)))
                pg.draw.line(scr, ERR, (cb.x + box * 0.75, cb.y + box * 0.25), (cb.x + box * 0.25, cb.y + box * 0.75), max(3, int(5 * s)))
            elif marcado:
                pg.draw.lines(scr, OK, False, [(cb.x + box * 0.2, cb.y + box * 0.55), (cb.x + box * 0.42, cb.y + box * 0.78),
                                              (cb.x + box * 0.82, cb.y + box * 0.25)], max(3, int(5 * s)))
            title = ("⚠ " if inact else "") + p["titulo"]
            while len(title) > 1 and tf.size(title)[0] > title_w:
                title = title[:-2].rstrip() + "…"
            tt = tf.render(title, True, ERR if incomp else (YELLOW if sel else (INACTIVO if inact else TEXT)))
            scr.blit(tt, (cb.right + int(20 * s), r.centery - tt.get_height() // 2))
            self.rects.append((r, i))
        scr.set_clip(None)
        if ports or upd:
            p = ports[self.sel] if self.sel >= 0 else None
            d = pg.Rect(margin + left_w + gap, top, width - left_w - gap, view)
            self.neon_rect(d, PANEL, ACCENT)
            x, yy = d.x + int(30 * s), d.y + int(24 * s)
            inner = d.width - int(60 * s)
            if p is None:
                p = {"titulo": "¡NUEVA VERSIÓN DISPONIBLE!",
                     "resumen": "Descarga la última versión de Retroal ToolBox y la instala. Al pulsar INSTALAR se pedirá confirmación y la app se reiniciará."}
                slabel, scol = "Instalada: %s    Disponible: %s" % (self.version, upd["version"]), WARN
            else:
                slabel, scol = self.status_label(p, reg)
            for ln in self.wrap(self.font(38, True), p["titulo"], inner):
                scr.blit(self.font(38, True).render(ln, True, YELLOW), (x, yy))
                yy += self.font(38, True).get_linesize()
            if slabel:
                scr.blit(sf.render(slabel, True, scol), (x, yy + int(6 * s)))
                yy += sf.get_linesize() + int(6 * s)
            yy += int(20 * s)
            self.draw_descripcion(d, x, yy, inner, p, bf)
        n = len([i for i in self.checked if i < len(ports)])
        if ports or upd:
            label = "ACTUALIZAR" if self.sel < 0 else ("INSTALAR (%d)" % n if n else "INSTALAR")
            n = n or int(self.sel < 0)
            bt = self.font(30, True).render(label, True, TEXT)
            br = pg.Rect(0, 0, bt.get_width() + int(60 * s), int(54 * s))
            br.bottomright = (self.w - margin, self.h - int(24 * s))
            self.neon_rect(br, MAGENTA if n else (0, 110, 50), YELLOW if n else OK)
            scr.blit(bt, (br.centerx - bt.get_width() // 2, br.centery - bt.get_height() // 2))
            self.install_btn = br
        else:
            self.install_btn = None
        hints = [("updown", "Elegir"), ("leftright", "Leer"), ("b", "Marcar"), ("y", "Todos"), ("start", "Instalar"),
                 ("select", "Ocultar inactivos" if self.clave else "Inactivos"), ("a", "Salir")]
        self.draw_hints(hints, margin, self.h - int(70 * s), self.font(26))

    @staticmethod
    def wrap_line(f, texto, ancho):
        """Parte una línea en trozos que caben en `ancho` píxeles (corta en espacios o, si no hay, en cualquier punto)."""
        texto = texto.replace("\t", "    ")
        if f.size(texto)[0] <= ancho:
            return [texto]
        sangria = "    "
        partes, actual = [], ""
        for palabra in texto.split(" "):
            prueba = palabra if not actual else actual + " " + palabra
            if f.size(prueba)[0] <= ancho:
                actual = prueba
                continue
            if actual:
                partes.append(actual)
                actual = sangria + palabra
            else:
                actual = palabra
            while f.size(actual)[0] > ancho:
                n = len(actual)
                while n > 1 and f.size(actual[:n])[0] > ancho:
                    n -= 1
                partes.append(actual[:n])
                actual = sangria + actual[n:]
        if actual:
            partes.append(actual)
        return partes

    def scroll_desc(self, d):
        """Desplaza la descripción del elemento elegido (d > 0 baja)."""
        self.desc_scroll = max(0, self.desc_scroll + d * int(90 * self.s))

    def draw_descripcion(self, d, x, y, ancho, p, bf):
        """Pinta la descripción (HTML sencillo o texto plano) en el hueco que queda del panel, con scroll."""
        pg, s, scr = self.pg, self.s, self.screen
        texto = p.get("resumen_html") or p.get("resumen") or ""
        clave = (texto, ancho)
        if self._desc_cache.get("clave") != clave:
            ops, alto = maquetar_html(bloques_html(texto), ancho, self.font_estilo, s)
            self._desc_cache = {"clave": clave, "ops": ops, "alto": alto}
        ops, alto = self._desc_cache["ops"], self._desc_cache["alto"]
        area = pg.Rect(x, y, ancho, max(0, d.bottom - int(14 * s) - y))
        if self._desc_id != (p.get("titulo"), texto):
            self._desc_id, self.desc_scroll = (p.get("titulo"), texto), 0
        self.desc_scroll = max(0, min(self.desc_scroll, max(0, alto - area.height)))
        scr.set_clip(area)
        for op in ops:
            if op[0] == "t":
                _, ox, oy, t, f, c = op
                py = area.y + oy - self.desc_scroll
                if py + f.get_linesize() >= area.y and py <= area.bottom:
                    scr.blit(f.render(t, True, c), (area.x + ox, py))
            else:
                _, oy, x1, x2 = op
                py = area.y + oy - self.desc_scroll
                pg.draw.line(scr, PANEL_BORDER, (area.x + x1, py), (area.x + x2, py), max(2, int(2 * s)))
        scr.set_clip(None)
        if alto > area.height:
            # Barra de posición a la derecha del panel
            pista = pg.Rect(d.right - int(14 * s), area.y, max(4, int(6 * s)), area.height)
            pg.draw.rect(scr, PANEL_BORDER, pista)
            h = max(int(30 * s), int(area.height * area.height / alto))
            top = pista.y + int((area.height - h) * self.desc_scroll / max(1, alto - area.height))
            pg.draw.rect(scr, ACCENT, (pista.x, top, pista.width, h))

    def draw_install(self):
        pg, s, scr = self.pg, self.s, self.screen
        margin = int(120 * s)
        box = pg.Rect(margin, int(130 * s), self.w - 2 * margin, self.h - int(260 * s))
        self.neon_rect(box, (8, 4, 26), MAGENTA)
        f = self.font(26)
        with self.lock:
            log = list(self.log)
        lh = f.get_linesize()
        maxl = max(1, (box.height - int(120 * s)) // lh)
        # Las líneas largas se parten en varias (con sangría en las continuaciones) para verlas enteras
        ancho = box.width - int(48 * s)
        cache = self.__dict__.setdefault("_wrap_cache", {})
        if cache.get("_w") != ancho:
            cache.clear(); cache["_w"] = ancho
        visual = []
        for ln in log:
            partes = cache.get(ln)
            if partes is None:
                partes = self.wrap_line(f, ln, ancho)
                if len(cache) > 3000:
                    cache.clear(); cache["_w"] = ancho
                cache[ln] = partes
            visual.extend((p, ln) for p in partes)
        log = visual
        self.log_off = max(0, min(self.log_off, len(log) - maxl)) if not self.busy else 0
        end = len(log) - self.log_off
        y = box.y + int(20 * s)
        for txt, ln in log[max(0, end - maxl):end]:
            col = ERR if ln.startswith(("ERROR", "!!", "✘")) else (
                OK if ln.startswith(("✔", "Instalación completada")) else (
                    YELLOW if ln.startswith("===") else TEXT))
            scr.blit(f.render(txt, True, col), (box.x + int(24 * s), y))
            y += lh
        if self.progress is not None:
            bar = pg.Rect(box.x + int(24 * s), box.bottom - int(80 * s), box.width - int(48 * s), int(30 * s))
            pg.draw.rect(scr, PANEL_BORDER, bar, width=max(2, int(2 * s)))
            # Barra de energía por bloques que pasa de verde a amarillo y a rojo
            seg, gap = int(18 * s), int(4 * s)
            n = int((bar.width - 8) // (seg + gap) * self.progress)
            for k in range(n):
                f_ = k / max(1, (bar.width - 8) // (seg + gap))
                col = OK if f_ < 0.5 else (YELLOW if f_ < 0.8 else MAGENTA)
                pg.draw.rect(scr, col, pg.Rect(bar.x + 4 + k * (seg + gap), bar.y + 4, seg, bar.height - 8))
        elif self.busy:
            dots = "." * (int(time.time() * 2) % 4)
            scr.blit(f.render("CARGANDO" + dots, True, YELLOW), (box.x + int(24 * s), box.bottom - int(70 * s)))
        elif self.state:
            msg = {"ok": "¡NIVEL COMPLETADO!", "warn": "Completada con errores"}.get(self.state, "La instalación ha fallado")
            colr = {"ok": OK, "warn": WARN}.get(self.state, ERR)
            scr.blit(self.font(34, True).render(msg, True, colr),
                     (box.x + int(24 * s), box.bottom - int(75 * s)))
            if self.log_off:
                ind = f.render("▲ %d líneas más abajo" % self.log_off, True, MUTED)
                scr.blit(ind, (box.right - ind.get_width() - int(24 * s), box.bottom - int(70 * s)))
        if self.locked():
            msg = self.font(26).render("Instalando… no salgas hasta que termine", True, MUTED)
            scr.blit(msg, (margin, self.h - int(70 * s)))
        elif self.busy:
            self.draw_hints([("a", "Salir (la instalación tarda demasiado)")], margin, self.h - int(70 * s), self.font(26))
        else:
            self.draw_hints([("updown", "Desplazar log"), ("b", "Reiniciar" if self.restart else "Volver"), ("a", "Salir")], margin,
                            self.h - int(70 * s), self.font(26))


def load_pad_map():
    """Botones hotkey/start/select de cada mando según es_input.cfg de EmulationStation: {nombre: {función: id}}."""
    import xml.etree.ElementTree as ET
    res = {}
    try:
        root = ET.parse(ES_INPUT_CFG).getroot()
    except (OSError, ET.ParseError):
        return res
    for ic in root.iter("inputConfig"):
        if ic.get("type") != "joystick":
            continue
        m = {}
        for inp in ic.iter("input"):
            if inp.get("type") == "button" and inp.get("name") in ("hotkey", "start", "select") and str(inp.get("id")).isdigit():
                m[inp.get("name")] = int(inp.get("id"))
        res[ic.get("deviceName")] = m
    return res


def main():
    os.makedirs(TMP_DIR, exist_ok=True)
    os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
    import pygame

    args = sys.argv[1:]
    shot = args[args.index("--shot") + 1] if "--shot" in args else None
    pygame.init()
    pygame.font.init()
    pygame.joystick.init()
    if shot:
        screen = pygame.Surface((1920, 1080))
    else:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.display.set_caption("Retroal Instalador")
    pads = []
    padmap = load_pad_map()
    padfun = {}  # instance_id -> {id de botón físico: botón lógico}
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        pads.append(j)
        m = padmap.get(j.get_name())
        if m:
            fun = {}
            for nombre, logico in (("select", 6), ("start", 7), ("hotkey", BOTON_HOTKEY)):  # hotkey al final: manda sobre select
                if nombre in m:
                    fun[m[nombre]] = logico
            padfun[j.get_instance_id()] = fun

    app = App(pygame, screen)
    app.load()
    if shot:
        time.sleep(5)
        app.draw()
        pygame.image.save(screen, shot)
        return

    clock = pygame.time.Clock()
    last_axis = 0.0
    running = True
    while running:
        clock.tick(30)
        for e in pygame.event.get():
            if e.type == pygame.JOYBUTTONDOWN and getattr(e, "instance_id", None) in padfun:
                fun = padfun[e.instance_id]
                if e.button in fun:
                    e.button = fun[e.button]
                elif e.button in (6, 7, BOTON_HOTKEY):
                    e.button = -1  # botón físico que en ese mando no es start/select/hotkey
            if e.type == pygame.QUIT:
                running = False
            elif app.pw_open:
                app.pw_event(e)
            elif app.confirm:
                app.confirm_event(e)
            elif app.mode == "install":
                if app.locked():
                    continue
                if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif e.type == pygame.KEYDOWN and e.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEUP, pygame.K_PAGEDOWN):
                    app.scroll_log({pygame.K_UP: 1, pygame.K_DOWN: -1, pygame.K_PAGEUP: 10, pygame.K_PAGEDOWN: -10}[e.key])
                elif e.type == pygame.JOYHATMOTION and e.value[1]:
                    app.scroll_log(e.value[1])
                elif e.type == pygame.JOYAXISMOTION and e.axis == 1 and abs(e.value) > 0.7 and time.time() - last_axis > 0.08:
                    last_axis = time.time()
                    app.scroll_log(-1 if e.value > 0 else 1)
                elif e.type == pygame.MOUSEWHEEL:
                    app.scroll_log(e.y * 3)
                elif e.type == pygame.JOYBUTTONDOWN and e.button in (4, 5):
                    app.scroll_log(10 if e.button == 4 else -10)
                elif not app.busy and ((e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_SPACE)) or
                                  (e.type == pygame.JOYBUTTONDOWN and e.button == 0)):
                    if app.restart:
                        running = False
                    else:
                        app.mode = "list"
                elif e.type == pygame.JOYBUTTONDOWN and e.button == 1:
                    running = False
            elif e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif e.key == pygame.K_UP:
                    app.move(-1)
                elif e.key == pygame.K_DOWN:
                    app.move(1)
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    app.start_install()
                elif e.key == pygame.K_SPACE:
                    app.toggle()
                elif e.key == pygame.K_a:
                    app.toggle_all()
                elif e.key in (pygame.K_RIGHT, pygame.K_PAGEDOWN):
                    app.scroll_desc(1)
                elif e.key in (pygame.K_LEFT, pygame.K_PAGEUP):
                    app.scroll_desc(-1)
                elif e.key == pygame.K_F5:
                    app.load()
                elif e.key == pygame.K_h:
                    app.hotkey()
            elif e.type == pygame.JOYHATMOTION:
                if e.value[1]:
                    app.move(-e.value[1])
                elif e.value[0]:
                    app.scroll_desc(e.value[0])
            elif e.type == pygame.MOUSEWHEEL:
                app.scroll_desc(-e.y)
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button == 1:
                    running = False
                elif e.button == 0:
                    app.toggle()
                elif e.button == 3:
                    app.toggle_all()
                elif e.button == 7:
                    app.start_install()
                elif e.button == 6:
                    app.load()
                elif e.button == BOTON_HOTKEY:
                    app.hotkey()
            elif e.type == pygame.JOYAXISMOTION:
                now = time.time()
                if e.axis == 1 and abs(e.value) > 0.7 and now - last_axis > 0.25:
                    last_axis = now
                    app.move(1 if e.value > 0 else -1)
                elif e.axis == 0 and abs(e.value) > 0.7 and now - last_axis > 0.12:
                    last_axis = now
                    app.scroll_desc(1 if e.value > 0 else -1)
            elif e.type == pygame.MOUSEMOTION:
                for r, i in app.rects:
                    if r.collidepoint(e.pos):
                        app.sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for r, i in app.rects:
                    if r.collidepoint(e.pos):
                        app.sel = i
                        app.toggle(i) if i >= 0 else app.ask_update()
                if app.install_btn and app.install_btn.collidepoint(e.pos):
                    app.start_install()
        app.draw()
        pygame.display.flip()
    pygame.quit()
    al_salir()
    if app.restart:
        os.execv(sys.executable, [sys.executable] + sys.argv)


RELEVO_ES = (
    "sleep 0.5; killall emulationstation >/dev/null 2>&1; "
    "for i in $(seq 1 200); do pidof emulationstation >/dev/null || break; sleep 0.1; done; "
    "for f in %s/*.sh; do bash \"$f\"; done; rm -rf %s" % (RELEVO_DIR, RELEVO_DIR))


def al_salir():
    """Al salir: si algún instalar.sh dejó colecciones por activar, reinicia ES (desacoplado) aplicándolas;
    si no, recarga las listas de juegos."""
    if os.path.isdir(RELEVO_DIR) and any(n.endswith(".sh") for n in os.listdir(RELEVO_DIR)):
        subprocess.Popen(["bash", "-c", RELEVO_ES], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        reload_games()


if __name__ == "__main__":
    main()

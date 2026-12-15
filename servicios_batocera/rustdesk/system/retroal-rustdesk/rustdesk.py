#!/usr/bin/env python3
"""Port "- CONTROL REMOTO -" (RustDesk) de Arcades Retroal: instala RustDesk (control remoto) en Batocera y permite ver el
ID y la contraseña y regenerarlos desde la propia consola, con mando y sin terminal ni SSH."""
import glob
import os
import re
import secrets
import subprocess
import sys
import threading
import time

APP = "com.rustdesk.RustDesk"
SERVICIO = "/userdata/system/services/rustdesk"
TXT = "/userdata/system/rustdesk-id.txt"
CFG_GLOB = "/userdata/saves/flatpak/data/.var/app/%s/**/RustDesk.toml" % APP
LOG_FILE = "/tmp/rustdesk-port.log"
ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnopqrstuvwxyz23456789"

BG = (6, 2, 20)
PANEL = (20, 8, 48)
PANEL_BORDER = (110, 50, 190)
ACCENT = (0, 240, 255)
MAGENTA = (255, 40, 200)
YELLOW = (255, 230, 0)
GREEN = (60, 255, 120)
RED = (255, 80, 80)
TEXT = (240, 240, 255)
MUTED = (160, 150, 210)
FONT_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf"]
FONT_BOLD_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf", "C:/Windows/Fonts/consolab.ttf"]

SERVICIO_SH = """#!/bin/bash
# Servicio de Batocera: arranca RustDesk en segundo plano para poder conectarse en remoto.
case "$1" in
  start)
    export DISPLAY=:0
    # setsid: desvincula RustDesk de la terminal/sesión que lo arranca
    setsid nohup bash -c 'sleep 20; pgrep -f "[r]ustdesk --server" >/dev/null || flatpak run com.rustdesk.RustDesk --server >/tmp/rustdesk.log 2>&1' </dev/null >/dev/null 2>&1 &
    ;;
  stop)
    flatpak kill com.rustdesk.RustDesk 2>/dev/null
    pkill -x rustdesk 2>/dev/null
    ;;
esac
"""


def dbg(msg):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("%.3f %s\n" % (time.time(), msg))
    except OSError:
        pass


# ---------------------------------------------------------------- lógica de RustDesk
def run(cmd, timeout=60):
    """Ejecuta un comando y devuelve (código, salida). Nunca lanza excepciones."""
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                           universal_newlines=True, errors="replace")
        return p.returncode, p.stdout.strip()
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def instalado():
    return run(["flatpak", "info", "--system", APP], 20)[0] == 0


def servidor_activo():
    return run(["pgrep", "-f", "[r]ustdesk --server"], 10)[0] == 0


def find_cfg():
    rutas = glob.glob(CFG_GLOB, recursive=True)
    return rutas[0] if rutas else None


def leer_txt():
    datos = {"id": "", "pass": ""}
    try:
        with open(TXT, encoding="utf-8") as f:
            for linea in f:
                if linea.startswith("ID: "):
                    datos["id"] = linea[4:].strip()
                elif linea.startswith("Contraseña: "):
                    datos["pass"] = linea[len("Contraseña: "):].strip()
    except OSError:
        pass
    return datos


def guardar_txt(id_, pass_):
    with open(TXT, "w", encoding="utf-8") as f:
        f.write("ID: %s\nContraseña: %s\n" % (id_, pass_ or "no disponible"))


def obtener_id():
    code, out = run(["flatpak", "run", APP, "--get-id"], 30)
    ultimo = out.splitlines()[-1].strip() if out else ""
    return ultimo if code == 0 and ultimo.isdigit() else ""


def esperar_id(log, intentos=40):
    for _ in range(intentos):
        id_ = obtener_id()
        if id_:
            return id_
        time.sleep(2)
    log("AVISO: no se pudo leer el ID todavía")
    return ""


def parar(log):
    run(["batocera-services", "stop", "rustdesk"], 20)
    for _ in range(3):
        run(["flatpak", "kill", APP], 10)
        run(["pkill", "-x", "rustdesk"], 10)
        time.sleep(2)
        if run(["pgrep", "-x", "rustdesk"], 10)[0] != 0:
            return
        run(["pkill", "-9", "-x", "rustdesk"], 10)


def esperar_servidor(intentos):
    for _ in range(intentos):
        if servidor_activo():
            return True
        time.sleep(2)
    return False


def arrancar(log):
    log("Levantando el servicio de RustDesk…")
    # Se reescribe el servicio por si hay una versión antigua que podría duplicar el servidor
    escribir_servicio(log)
    run(["batocera-services", "start", "rustdesk"], 30)
    # El servicio espera 20 s antes de lanzar RustDesk: solo se usa el respaldo si pasa un buen rato sin servidor
    if not esperar_servidor(30):
        log("Reintentando el arranque…")
        run(["bash", SERVICIO, "start"], 30)
        if not esperar_servidor(20):
            log("AVISO: RustDesk no ha arrancado; reinicia Batocera")
            return False
    log("Servicio de RustDesk activo")
    return True

def escribir_servicio(log):
    os.makedirs(os.path.dirname(SERVICIO), exist_ok=True)
    with open(SERVICIO, "w", encoding="utf-8", newline="\n") as f:
        f.write(SERVICIO_SH)
    os.chmod(SERVICIO, 0o755)
    if run(["batocera-services", "enable", "rustdesk"], 20)[0] != 0:
        log("AVISO: actívalo en Menú > Ajustes del sistema > Servicios > rustdesk")


def clave_nueva():
    return "".join(secrets.choice(ALFABETO) for _ in range(10))


def id_nuevo():
    return str(100000000 + secrets.randbelow(900000000))


def editar_cfg(cfg, nuevo_id=None, nueva_pass=None):
    """Edita RustDesk.toml (con RustDesk parado). RustDesk re-cifra después id y contraseña."""
    with open(cfg, encoding="utf-8") as f:
        lineas = f.read().split("\n")
    with open(cfg + ".bak", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lineas))
    if nuevo_id:
        # RustDesk deriva su ID de la MAC y recalcularía siempre el mismo: se escribe uno aleatorio y
        # se descartan el par de claves y el ID cifrado anteriores
        salida, saltar = [], False
        for l in lineas:
            if saltar:
                if l.strip() == "]":
                    saltar = False
                continue
            if re.match(r"(enc_id|id|key_confirmed) = ", l):
                continue
            if l.startswith("key_pair = ["):
                saltar = True
                continue
            salida.append(l)
        lineas = ["id = '%s'" % nuevo_id] + salida
    if nueva_pass:
        if any(l.startswith("password = ") for l in lineas):
            lineas = ["password = '%s'" % nueva_pass if l.startswith("password = ") else l for l in lineas]
        else:
            lineas.insert(0, "password = '%s'" % nueva_pass)
    with open(cfg, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lineas))


def aplicar(log, nuevo_id=None, nueva_pass=None):
    """Para RustDesk, cambia ID y/o contraseña, lo levanta de nuevo y anota los datos."""
    cfg = find_cfg()
    if not cfg:
        log("RustDesk aún no está configurado: instálalo primero")
        return False
    log("Parando RustDesk…")
    parar(log)
    editar_cfg(cfg, nuevo_id, nueva_pass)
    arrancar(log)
    datos = leer_txt()
    id_ = datos["id"]
    if nuevo_id:
        log("Leyendo el nuevo ID…")
        id_ = esperar_id(log) or nuevo_id
    guardar_txt(id_, nueva_pass or datos["pass"])
    return True


def accion_instalar(log):
    if not run(["which", "flatpak"], 5)[0] == 0:
        log("ERROR: este Batocera no tiene flatpak")
        return False
    log("Comprobando el repositorio Flathub…")
    if "flathub" not in run(["flatpak", "remotes"], 20)[1].lower():
        run(["flatpak", "remote-add", "--system", "--if-not-exists", "flathub",
             "https://dl.flathub.org/repo/flathub.flatpakrepo"], 60)
    if instalado():
        log("RustDesk ya está instalado")
    else:
        log("Instalando RustDesk (puede tardar unos minutos)…")
        p = subprocess.Popen(["flatpak", "install", "-y", "--noninteractive", "--system", "flathub", APP],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, errors="replace")
        ultimo = ""
        buf = ""
        while True:
            c = p.stdout.read(1)
            if not c:
                break
            if c in "\r\n":
                t = buf.strip()
                if t and t != ultimo and not t.startswith("["):
                    log(t[:110])
                    ultimo = t
                buf = ""
            else:
                buf += c
        p.wait()
        if p.returncode != 0 or not instalado():
            log("ERROR: no se pudo instalar RustDesk (¿hay internet?)")
            return False
    log("Creando el servicio para que arranque con Batocera…")
    escribir_servicio(log)
    parar(log)
    arrancar(log)
    log("Leyendo el ID…")
    id_ = esperar_id(log)
    cfg = find_cfg()
    datos = leer_txt()
    clave = ""
    if cfg:
        actual = ""
        try:
            with open(cfg, encoding="utf-8") as f:
                m = re.search(r"^password = '(.*)'", f.read(), re.M)
                actual = m.group(1) if m else ""
        except OSError:
            pass
        cifrada = actual.startswith("00")
        if actual and not cifrada:
            clave = actual
        elif cifrada and datos["pass"] and not datos["pass"].startswith("no disponible"):
            clave = datos["pass"]  # RustDesk la guarda cifrada: se conserva la que ya estaba anotada
        else:
            log("Fijando una contraseña permanente…")
            clave = clave_nueva()
            parar(log)
            editar_cfg(cfg, None, clave)
            arrancar(log)
    else:
        log("AVISO: no se encontró la configuración de RustDesk")
    guardar_txt(id_, clave)
    log("Instalación completada")
    return True


def accion_regenerar_clave(log):
    return aplicar(log, None, clave_nueva())


def accion_regenerar_id(log):
    return aplicar(log, id_nuevo(), None)


def accion_parar(log):
    log("Parando el servicio de RustDesk…")
    parar(log)
    run(["batocera-services", "disable", "rustdesk"], 20)
    log("Servicio parado y desactivado: no arrancará al reiniciar Batocera")
    return True


def accion_reiniciar(log):
    parar(log)
    return arrancar(log)


# ---------------------------------------------------------------- interfaz
MENU = [
    ("instalar", "Instalar RustDesk", "Lo instala, lo deja arrancando con Batocera y fija una contraseña.", False),
    ("clave", "Regenerar contraseña", "Crea una contraseña nueva y levanta de nuevo el servicio.", True),
    ("id", "Regenerar ID", "Crea un ID nuevo y levanta de nuevo el servicio.", True),
    ("reiniciar", "Reiniciar servicio", "Para y vuelve a arrancar RustDesk.", True),
    ("parar", "Parar servicio", "Para RustDesk y lo desactiva: no arrancará al reiniciar Batocera.", True),
]
ACCIONES = {"instalar": accion_instalar, "clave": accion_regenerar_clave,
            "id": accion_regenerar_id, "reiniciar": accion_reiniciar, "parar": accion_parar}


class App:
    def __init__(self, pg, screen):
        self.pg, self.screen = pg, screen
        self.w, self.h = screen.get_size()
        self.s = self.h / 1080.0
        self.fonts = {}
        self.sel = 0
        self.estado = {"instalado": False, "activo": False, "id": "", "pass": ""}
        self.vista = "menu"  # menu | datos | trabajo
        self.log_lineas = []
        self.hilo = None
        self.resultado = None
        self.titulo_trabajo = ""
        self.mensaje = ""
        self.refrescando = False
        self.lock = threading.Lock()

    # --- estado ---
    def refrescar(self):
        def tarea():
            inst = instalado()
            act = servidor_activo() if inst else False
            datos = leer_txt()
            with self.lock:
                self.estado = {"instalado": inst, "activo": act, "id": datos["id"], "pass": datos["pass"]}
                self.refrescando = False
        if not self.refrescando:
            self.refrescando = True
            threading.Thread(target=tarea, daemon=True).start()

    def log(self, msg):
        dbg(msg)
        with self.lock:
            self.log_lineas.append(msg)

    def lanzar(self, clave):
        titulo = next(m[1] for m in MENU if m[0] == clave)
        self.titulo_trabajo, self.log_lineas, self.resultado, self.vista = titulo, [], None, "trabajo"

        def tarea():
            try:
                ok = ACCIONES[clave](self.log)
            except Exception as e:  # noqa: BLE001
                self.log("ERROR: %s" % e)
                ok = False
            self.resultado = bool(ok)
            self.refrescar()
        self.hilo = threading.Thread(target=tarea, daemon=True)
        self.hilo.start()

    def elegir(self):
        clave, _, _, requiere = MENU[self.sel]
        if requiere and not self.estado["instalado"]:
            self.mensaje = "Primero hay que instalar RustDesk"
            self.mensaje_hasta = time.time() + 3
            return
        self.lanzar(clave)

    def mover(self, d):
        self.sel = (self.sel + d) % len(MENU)

    # --- dibujo ---
    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            paths = FONT_BOLD_PATHS if bold else FONT_PATHS
            path = next((p for p in paths if os.path.exists(p)), None)
            self.fonts[key] = self.pg.font.Font(path, max(8, int(size * self.s)))
        return self.fonts[key]

    def icon(self, name, size):
        cache = self.__dict__.setdefault("_icons", {})
        if (name, size) not in cache:
            try:
                ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iconos", name + ".png")
                cache[(name, size)] = self.pg.transform.smoothscale(self.pg.image.load(ruta), (size, size))
            except Exception:  # noqa: BLE001
                cache[(name, size)] = None
        return cache[(name, size)]

    def neon_rect(self, r, fill, color, width=2):
        pg, s = self.pg, self.s
        pg.draw.rect(self.screen, fill, r)
        pg.draw.rect(self.screen, color, r, width=max(2, int(width * s)))
        inner = r.inflate(-int(12 * s), -int(12 * s))
        if inner.width > 0 and inner.height > 0:
            pg.draw.rect(self.screen, tuple(c // 3 for c in color), inner, width=1)

    def draw_background(self):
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
        self.screen.blit(f.render(text, True, color), (x, y))

    def texto(self, txt, size, color, x, y, bold=False):
        img = self.font(size, bold).render(txt, True, color)
        self.screen.blit(img, (x, y))
        return img.get_width()

    def hints(self, items):
        s = self.s
        font = self.font(26)
        size = int(38 * s)
        x, y = int(60 * s), self.h - int(70 * s)
        for name, label in items:
            img = self.icon(name, size)
            if img:
                self.screen.blit(img, (x, y + font.get_linesize() // 2 - size // 2))
                x += size + int(8 * s)
            else:
                label = name.upper() + " " + label
            t = font.render(label, True, MUTED)
            self.screen.blit(t, (x, y))
            x += t.get_width() + int(34 * s)

    def marco(self):
        s = self.s
        self.draw_background()
        self.glow_text("CONTROL REMOTO", 64, ACCENT, MAGENTA, int(60 * s), int(36 * s))
        self.texto("Control remoto de esta Batocera", 26, MUTED, int(64 * s), int(118 * s))
        return pg_rect(self.pg, int(60 * s), int(170 * s), self.w - int(120 * s), self.h - int(270 * s))

    def draw(self):
        s = self.s
        area = self.marco()
        if self.vista == "menu":
            self.draw_menu(area)
            self.hints([("updown", "Mover"), ("a", "Aceptar"), ("b", "Salir")])
        elif self.vista == "datos":
            self.draw_datos(area)
            self.hints([("a", "Volver")])
        else:
            self.draw_trabajo(area)
            self.hints([("a", "Volver")] if self.resultado is not None else [])
        self.draw_scanlines()

    def punto(self, x, y, ok, texto):
        s = self.s
        col = GREEN if ok else RED
        self.pg.draw.circle(self.screen, col, (x + int(14 * s), y + int(16 * s)), int(11 * s))
        return int(34 * s) + self.texto(texto, 30, col, x + int(34 * s), y, True)

    def draw_menu(self, area):
        s, pg = self.s, self.pg
        izq = pg.Rect(area.x, area.y, int(area.w * 0.56), area.h)
        der = pg.Rect(izq.right + int(30 * s), area.y, area.w - izq.w - int(30 * s), area.h)
        self.neon_rect(izq, PANEL, PANEL_BORDER)
        item_h = int(112 * s)
        y = izq.y + int(24 * s)
        for i, (clave, nombre, desc, requiere) in enumerate(MENU):
            r = pg.Rect(izq.x + int(24 * s), y, izq.w - int(48 * s), item_h - int(14 * s))
            bloqueado = requiere and not self.estado["instalado"]
            if clave == "instalar" and self.estado["instalado"]:
                nombre = "Reinstalar / reparar RustDesk"
            if i == self.sel:
                self.neon_rect(r, (40, 14, 90), MAGENTA, 3)
            col = MUTED if bloqueado else (YELLOW if i == self.sel else TEXT)
            self.texto(nombre, 36, col, r.x + int(24 * s), r.y + int(16 * s), True)
            if i == self.sel:
                self.texto(desc, 20, MUTED, r.x + int(24 * s), r.y + int(64 * s))
            y += item_h
        self.neon_rect(der, PANEL, PANEL_BORDER)
        e = self.estado
        x, y = der.x + int(30 * s), der.y + int(30 * s)
        self.texto("ESTADO", 28, ACCENT, x, y, True)
        y += int(66 * s)
        self.punto(x, y, e["instalado"], "Instalado" if e["instalado"] else "No instalado")
        y += int(60 * s)
        if e["instalado"]:
            self.punto(x, y, e["activo"], "Servicio activo" if e["activo"] else "Servicio parado")
            y += int(80 * s)
            self.texto("ID", 22, MUTED, x, y)
            self.texto(e["id"] or "—", 40, TEXT, x, y + int(28 * s), True)
            y += int(104 * s)
            self.texto("Contraseña", 22, MUTED, x, y)
            self.texto(e["pass"] or "—", 40, TEXT, x, y + int(28 * s), True)
        if self.mensaje and time.time() < getattr(self, "mensaje_hasta", 0):
            self.texto(self.mensaje, 28, YELLOW, area.x, area.bottom + int(14 * s), True)

    def draw_datos(self, area):
        s = self.s
        self.neon_rect(area, PANEL, PANEL_BORDER)
        e = self.estado
        x, y = area.x + int(60 * s), area.y + int(50 * s)
        self.texto("PARA CONECTARTE DESDE OTRO EQUIPO", 30, ACCENT, x, y, True)
        y += int(90 * s)
        self.texto("ID", 28, MUTED, x, y)
        self.texto(e["id"] or "no disponible", 96, YELLOW, x, y + int(36 * s), True)
        y += int(200 * s)
        self.texto("CONTRASEÑA", 28, MUTED, x, y)
        self.texto(e["pass"] or "no disponible", 96, YELLOW, x, y + int(36 * s), True)
        y += int(220 * s)
        self.punto(x, y, e["activo"], "Servicio activo" if e["activo"] else "Servicio parado")

    def draw_trabajo(self, area):
        s = self.s
        self.neon_rect(area, PANEL, PANEL_BORDER)
        x, y = area.x + int(40 * s), area.y + int(30 * s)
        self.texto(self.titulo_trabajo.upper(), 36, ACCENT, x, y, True)
        y += int(76 * s)
        with self.lock:
            lineas = self.log_lineas[-14:]
        for l in lineas:
            col = RED if l.startswith("ERROR") else (YELLOW if l.startswith("AVISO") else TEXT)
            self.texto(l[:100], 26, col, x, y)
            y += int(36 * s)
        base = area.bottom - int(80 * s)
        if self.resultado is None:
            puntos = "." * (int(time.time() * 2) % 4)
            self.texto("Trabajando, espera%s" % puntos, 30, YELLOW, x, base, True)
        else:
            e = self.estado
            if self.resultado:
                self.texto("Hecho.  ID: %s   Contraseña: %s" % (e["id"] or "—", e["pass"] or "—"), 32, GREEN, x, base, True)
            else:
                self.texto("Ha ocurrido un error. Revisa los mensajes.", 32, RED, x, base, True)


def pg_rect(pg, x, y, w, h):
    return pg.Rect(x, y, w, h)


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
        pygame.display.set_caption("Retroal RustDesk")
        pygame.mouse.set_visible(False)
    pads = []
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        pads.append(j)

    app = App(pygame, screen)
    if "--demo" in args:
        app.estado = {"instalado": True, "activo": True, "id": "389932091", "pass": "N65pKFeRVk"}
        app.vista = args[args.index("--demo") + 1] if len(args) > args.index("--demo") + 1 else "menu"
        app.titulo_trabajo, app.resultado = "Regenerar ID", True
        app.log_lineas = ["Parando RustDesk…", "Levantando el servicio de RustDesk…", "Servicio de RustDesk activo",
                          "Leyendo el nuevo ID…"]
    else:
        app.refrescar()
    if shot:
        app.draw()
        pygame.image.save(screen, shot)
        return

    clock = pygame.time.Clock()
    last_axis = 0.0
    running = True
    while running:
        clock.tick(30)
        for e in pygame.event.get():
            aceptar = volver = False
            mov = 0
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    aceptar = True
                elif e.key in (pygame.K_ESCAPE, pygame.K_q, pygame.K_BACKSPACE):
                    volver = True
                elif e.key == pygame.K_UP:
                    mov = -1
                elif e.key == pygame.K_DOWN:
                    mov = 1
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button == 0:
                    aceptar = True
                elif e.button == 1:
                    volver = True
            elif e.type == pygame.JOYHATMOTION and e.value[1]:
                mov = -e.value[1]
            elif e.type == pygame.JOYAXISMOTION and e.axis == 1 and abs(e.value) > 0.7:
                if time.time() - last_axis > 0.25:
                    last_axis = time.time()
                    mov = 1 if e.value > 0 else -1
            trabajando = app.vista == "trabajo" and app.resultado is None
            if trabajando:
                continue
            if app.vista == "menu":
                if mov:
                    app.mover(mov)
                elif aceptar:
                    app.elegir()
                elif volver:
                    running = False
            elif aceptar or volver:
                app.vista = "menu"
                app.refrescar()
        app.draw()
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Instalador de Arcades Retroal para Batocera.

Tiene 3 pestañas (ports, scripts y servicios) que se rellenan consultando
https://codefm.synology.me/administrador_batocera/api/info_<pestaña>.php.
- Ports y servicios: descarga el .rar, lo descomprime y ejecuta el instalar.sh
  que lleva dentro (si falta, muestra un error).
- Scripts: descarga el .rar, lo descomprime y copia su contenido a roms/scripts.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from urllib.parse import urlparse

API_BASE = os.environ.get("RETROAL_API_BASE", "https://codefm.synology.me/administrador_batocera/api/")
ALLOWED_HOST = urlparse(API_BASE).hostname
# (clave, nombre en la pestaña, API, texto cuando no hay elementos)
TABS = [
    ("ports", "PORTS", "info_ports.php", "No hay ports disponibles"),
    ("scripts", "SCRIPTS", "info_scripts.php", "No hay scripts disponibles"),
    ("servicios", "SERVICIOS", "info_servicios.php", "No hay servicios disponibles"),
]
SCRIPTS_DIR = os.environ.get("RETROAL_SCRIPTS_DIR", "/userdata/roms/scripts")
BASE_DIR = os.environ.get("RETROAL_INST_DIR", "/userdata/system/retroal-instalador")
TMP_DIR = os.path.join(BASE_DIR, "tmp")
REGISTRY = os.path.join(BASE_DIR, "instalados.json")
LOCK_SECONDS = 300  # pasado este tiempo instalando, se permite salir por si el script se cuelga

BG = (10, 10, 28)
PANEL = (22, 22, 52)
PANEL_BORDER = (50, 50, 100)
ACCENT = (0, 220, 255)
TEXT = (235, 235, 245)
MUTED = (150, 150, 185)
OK = (80, 230, 120)
ERR = (255, 90, 90)
WARN = (255, 190, 60)

FONT_PATHS = ["/usr/share/fonts/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/segoeui.ttf"]
FONT_BOLD_PATHS = ["/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/segoeuib.ttf"]


class InstallError(Exception):
    pass


def fetch_ports(api):
    req = urllib.request.Request(API_BASE + api, headers={"User-Agent": "retroal-instalador"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    if not isinstance(data, list):
        raise InstallError("Respuesta no válida del servidor")
    return [p for p in data if isinstance(p, dict) and p.get("titulo") and p.get("enlace")]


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


def find_installer(root):
    best = None
    for dirpath, _dirs, files in os.walk(root):
        if "instalar.sh" in files:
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
        self.tab = 0
        self.lists = [{"items": [], "sel": 0, "scroll": 0.0, "status": "Consultando…"} for _ in TABS]
        self.mode = "list"  # list | install
        self.log = []
        self.progress = None  # 0..1 o None
        self.state = ""  # "", "ok", "error"
        self.busy = False
        self.started = 0.0
        self.lock = threading.Lock()
        self.rects = []
        self.tab_rects = []

    @property
    def ports(self):
        return self.lists[self.tab]["items"]

    @property
    def sel(self):
        return self.lists[self.tab]["sel"]

    @sel.setter
    def sel(self, v):
        self.lists[self.tab]["sel"] = v

    @property
    def scroll(self):
        return self.lists[self.tab]["scroll"]

    @scroll.setter
    def scroll(self, v):
        self.lists[self.tab]["scroll"] = v

    @property
    def status(self):
        return self.lists[self.tab]["status"]

    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            paths = FONT_BOLD_PATHS if bold else FONT_PATHS
            path = next((p for p in paths if os.path.exists(p)), None)
            self.fonts[key] = self.pg.font.Font(path, max(8, int(size * self.s)))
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
                items = fetch_ports(TABS[idx][2])
                with self.lock:
                    self.lists[idx] = {"items": items, "sel": 0, "scroll": 0.0,
                                       "status": "" if items else TABS[idx][3]}
            except Exception as e:
                with self.lock:
                    self.lists[idx] = {"items": [], "sel": 0, "scroll": 0.0,
                                       "status": "No se pudo consultar el servidor: %s" % e}
        for i in range(len(TABS)):
            threading.Thread(target=work, args=(i,), daemon=True).start()

    def change_tab(self, d):
        self.tab = (self.tab + d) % len(TABS)

    def say(self, text):
        with self.lock:
            self.log.append(text)
            self.log = self.log[-200:]

    def start_install(self):
        if self.busy or not self.ports:
            return
        port = self.ports[self.sel]
        self.busy = True
        self.started = time.time()
        self.mode = "install"
        self.log, self.state, self.progress = [], "", None
        threading.Thread(target=self.install, args=(port, TABS[self.tab][0]), daemon=True).start()

    def install(self, port, kind):
        work = os.path.join(TMP_DIR, str(port.get("id") or "port"))
        try:
            check_url(port["enlace"])
            shutil.rmtree(work, ignore_errors=True)
            os.makedirs(work)
            rar = os.path.join(work, "paquete.rar")
            self.say("Descargando %s…" % port["titulo"])
            req = urllib.request.Request(port["enlace"], headers={"User-Agent": "retroal-instalador"})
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
                self.say("Actualizando la lista de juegos…")
                self.say("Lista de juegos actualizada" if reload_games() else
                         "No se pudo actualizar la lista (Menú > Ajustes de juego > Actualizar listas)")
                self.say("Instalación completada: " + port["titulo"])
                self.mark_installed(kind, port)
                self.state = "ok"
                return
            folder = find_installer(dest)
            if not folder:
                raise InstallError("Falta el instalar.sh en el paquete '%s'" % port["titulo"])
            self.say("Ejecutando instalar.sh…")
            try:
                os.remove("/tmp/retroal-reiniciar-es.sh")
            except OSError:
                pass
            p = subprocess.Popen(["bash", os.path.join(folder, "instalar.sh")], cwd=folder,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            for line in p.stdout:
                line = line.rstrip()
                if line:
                    self.say(line)
            if p.wait() != 0:
                raise InstallError("instalar.sh terminó con error (código %d)" % p.returncode)
            self.say("Instalación completada: " + port["titulo"])
            self.mark_installed(kind, port)
            self.state = "ok"
        except Exception as e:
            self.say("ERROR: %s" % e)
            self.state = "error"
        finally:
            shutil.rmtree(work, ignore_errors=True)
            self.progress = None
            self.busy = False

    def mark_installed(self, kind, port):
        try:
            save_registry(kind, port["titulo"], str(port.get("version") or ""))
        except OSError:
            self.say("Aviso: no se pudo guardar el registro de versiones")

    def locked(self):
        return self.busy and time.time() - self.started < LOCK_SECONDS

    # --- navegación ---
    def move(self, d):
        if self.ports:
            self.sel = (self.sel + d) % len(self.ports)

    def draw(self):
        scr, s = self.screen, self.s
        scr.fill(BG)
        title = self.font(46, True).render("INSTALADOR RETROAL", True, ACCENT)
        scr.blit(title, ((self.w - title.get_width()) // 2, int(20 * s)))
        if self.mode == "install":
            self.draw_install()
        else:
            self.draw_tabs()
            self.draw_list()

    def draw_tabs(self):
        pg, s, scr = self.pg, self.s, self.screen
        f = self.font(30, True)
        margin = int(120 * s)
        gap = int(16 * s)
        tw = (self.w - 2 * margin - 2 * gap) // len(TABS)
        self.tab_rects = []
        for i, t in enumerate(TABS):
            r = pg.Rect(margin + i * (tw + gap), int(95 * s), tw, int(54 * s))
            act = i == self.tab
            pg.draw.rect(scr, ACCENT if act else PANEL, r, border_radius=int(10 * s))
            pg.draw.rect(scr, ACCENT if act else PANEL_BORDER, r, width=max(2, int(2 * s)), border_radius=int(10 * s))
            txt = f.render(t[1], True, BG if act else MUTED)
            scr.blit(txt, (r.centerx - txt.get_width() // 2, r.centery - txt.get_height() // 2))
            self.tab_rects.append((r, i))

    def draw_list(self):
        pg, s, scr = self.pg, self.s, self.screen
        top, bottom = int(175 * s), self.h - int(90 * s)
        margin = int(120 * s)
        width = self.w - 2 * margin
        self.rects = []
        with self.lock:
            ports, status = list(self.ports), self.status
        reg, kind = load_registry(), TABS[self.tab][0]
        if not ports:
            txt = self.font(34).render(status, True, ERR if "No se pudo" in status else MUTED)
            scr.blit(txt, ((self.w - txt.get_width()) // 2, self.h // 2))
        tf, bf = self.font(38, True), self.font(26)
        cards, y = [], 0
        for p in ports:
            lines = self.wrap(bf, p.get("resumen", ""), width - int(60 * s))
            hh = int(40 * s) + tf.get_linesize() + len(lines) * bf.get_linesize()
            cards.append((y, hh, lines))
            y += hh + int(20 * s)
        if ports:
            self.sel = min(self.sel, len(ports) - 1)
            cy, ch, _ = cards[self.sel]
            view = bottom - top
            if cy < self.scroll:
                self.scroll = cy
            elif cy + ch > self.scroll + view:
                self.scroll = cy + ch - view
        scr.set_clip(pg.Rect(0, top, self.w, bottom - top))
        for i, (cy, ch, lines) in enumerate(cards):
            r = pg.Rect(margin, top + cy - int(self.scroll), width, ch)
            sel = i == self.sel
            pg.draw.rect(scr, PANEL, r, border_radius=int(14 * s))
            pg.draw.rect(scr, ACCENT if sel else PANEL_BORDER, r, width=max(2, int((5 if sel else 2) * s)),
                         border_radius=int(14 * s))
            x, yy = r.x + int(30 * s), r.y + int(20 * s)
            scr.blit(tf.render(ports[i]["titulo"], True, ACCENT if sel else TEXT), (x, yy))
            st, have = install_status(kind, ports[i], reg)
            if st:
                ver = (ports[i].get("version") or "").strip()
                label = "✔ INSTALADO" + (" " + have if have else "") if st == "ok" else \
                        "⬆ ACTUALIZAR %s → %s" % (have or "?", ver)
                bt = self.font(26, True).render(label, True, OK if st == "ok" else WARN)
                scr.blit(bt, (r.right - bt.get_width() - int(30 * s), yy + int(6 * s)))
            elif (ports[i].get("version") or "").strip():
                bt = self.font(26).render(ports[i]["version"].strip(), True, MUTED)
                scr.blit(bt, (r.right - bt.get_width() - int(30 * s), yy + int(6 * s)))
            yy += tf.get_linesize()
            for ln in lines:
                scr.blit(bf.render(ln, True, TEXT), (x, yy))
                yy += bf.get_linesize()
            self.rects.append((r, i))
        scr.set_clip(None)
        self.draw_hints([("leftright", "Pestaña"), ("updown", "Elegir"), ("b", "Instalar"),
                         ("start", "Recargar"), ("a", "Salir")],
                        margin, self.h - int(70 * s), self.font(26))

    def draw_install(self):
        pg, s, scr = self.pg, self.s, self.screen
        margin = int(120 * s)
        box = pg.Rect(margin, int(130 * s), self.w - 2 * margin, self.h - int(260 * s))
        pg.draw.rect(scr, PANEL, box, border_radius=int(14 * s))
        pg.draw.rect(scr, PANEL_BORDER, box, width=max(2, int(2 * s)), border_radius=int(14 * s))
        f = self.font(26)
        with self.lock:
            log = list(self.log)
        lh = f.get_linesize()
        maxl = max(1, (box.height - int(120 * s)) // lh)
        y = box.y + int(20 * s)
        for ln in log[-maxl:]:
            col = ERR if ln.startswith(("ERROR", "!!")) else (OK if ln.startswith("Instalación completada") else TEXT)
            scr.blit(f.render(ln[:140], True, col), (box.x + int(24 * s), y))
            y += lh
        if self.progress is not None:
            bar = pg.Rect(box.x + int(24 * s), box.bottom - int(80 * s), box.width - int(48 * s), int(30 * s))
            pg.draw.rect(scr, PANEL_BORDER, bar, border_radius=int(8 * s))
            fill = bar.copy()
            fill.width = int(bar.width * self.progress)
            pg.draw.rect(scr, ACCENT, fill, border_radius=int(8 * s))
        elif self.busy:
            dots = "." * (int(time.time() * 2) % 4)
            scr.blit(f.render("Trabajando" + dots, True, MUTED), (box.x + int(24 * s), box.bottom - int(70 * s)))
        elif self.state:
            msg = "Instalación completada" if self.state == "ok" else "La instalación ha fallado"
            scr.blit(self.font(34, True).render(msg, True, OK if self.state == "ok" else ERR),
                     (box.x + int(24 * s), box.bottom - int(75 * s)))
        if self.locked():
            msg = self.font(26).render("Instalando… no salgas hasta que termine", True, MUTED)
            scr.blit(msg, (margin, self.h - int(70 * s)))
        elif self.busy:
            self.draw_hints([("a", "Salir (la instalación tarda demasiado)")], margin, self.h - int(70 * s), self.font(26))
        else:
            self.draw_hints([("b", "Volver"), ("a", "Salir")], margin, self.h - int(70 * s), self.font(26))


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
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        pads.append(j)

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
            if e.type == pygame.QUIT:
                running = False
            elif app.mode == "install":
                if app.locked():
                    continue
                if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif not app.busy and ((e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_SPACE)) or
                                  (e.type == pygame.JOYBUTTONDOWN and e.button == 0)):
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
                elif e.key in (pygame.K_LEFT, pygame.K_PAGEUP):
                    app.change_tab(-1)
                elif e.key in (pygame.K_RIGHT, pygame.K_PAGEDOWN, pygame.K_TAB):
                    app.change_tab(1)
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    app.start_install()
                elif e.key == pygame.K_F5:
                    app.load()
            elif e.type == pygame.JOYHATMOTION:
                if e.value[1]:
                    app.move(-e.value[1])
                elif e.value[0]:
                    app.change_tab(e.value[0])
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button == 1:
                    running = False
                elif e.button == 0:
                    app.start_install()
                elif e.button == 4:
                    app.change_tab(-1)
                elif e.button == 5:
                    app.change_tab(1)
                elif e.button in (6, 7):
                    app.load()
            elif e.type == pygame.JOYAXISMOTION:
                now = time.time()
                if e.axis == 1 and abs(e.value) > 0.7 and now - last_axis > 0.25:
                    last_axis = now
                    app.move(1 if e.value > 0 else -1)
                elif e.axis == 0 and abs(e.value) > 0.7 and now - last_axis > 0.35:
                    last_axis = now
                    app.change_tab(1 if e.value > 0 else -1)
            elif e.type == pygame.MOUSEMOTION:
                for r, i in app.rects:
                    if r.collidepoint(e.pos):
                        app.sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for r, i in app.tab_rects:
                    if r.collidepoint(e.pos):
                        app.tab = i
                for r, i in app.rects:
                    if r.collidepoint(e.pos):
                        app.sel = i
                        app.start_install()
        app.draw()
        pygame.display.flip()
    pygame.quit()
    al_salir()


RELEVO_ES = "/tmp/retroal-reiniciar-es.sh"


def al_salir():
    """Al salir: si un instalar.sh dejó pendiente reiniciar ES (para activar colecciones) lo hace
    desacoplado; si no, recarga las listas de juegos."""
    if os.path.exists(RELEVO_ES):
        subprocess.Popen(["bash", RELEVO_ES], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        reload_games()


if __name__ == "__main__":
    main()

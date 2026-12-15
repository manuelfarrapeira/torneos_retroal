#!/usr/bin/env python3
"""- CARGAR JUEGOS -: añade a la colección Torneos los juegos nuevos publicados en
https://torneos.retroal.com/api/juegos_parametros.php (los que tienen ROM en esta Batocera).

Pantalla con tres listas: juegos actuales de la colección, juegos nuevos añadidos y juegos con ROM en el
servicio que no están en esta Batocera. Si hay juegos nuevos, al salir se aplican parando EmulationStation
(ES reescribe el fichero de la colección al cerrarse) y se reinicia."""
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

API = "https://torneos.retroal.com/api/juegos_parametros.php"
COLECCIONES = os.environ.get("RETROAL_COLECCIONES", "/userdata/system/configs/emulationstation/collections")
ROMS = os.environ.get("RETROAL_ROMS", "/userdata/roms")
NUEVOS = "/tmp/retroal-cargar-juegos.nuevos"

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


def leer_cfg(ruta):
    with open(ruta, encoding="utf-8", errors="replace") as f:
        return [l.strip() for l in f.read().replace("\r", "").split("\n") if l.strip()]


def indice_roms():
    # nombre de fichero en minúsculas -> rutas "./roms/<sistema>/<fichero>"
    idx = {}
    for sistema in sorted(os.listdir(ROMS)) if os.path.isdir(ROMS) else []:
        d = os.path.join(ROMS, sistema)
        if os.path.isdir(d):
            for fich in os.listdir(d):
                if os.path.isfile(os.path.join(d, fich)):
                    idx.setdefault(fich.lower(), []).append("./roms/%s/%s" % (sistema, fich))
    return idx


def enlace_de(rom, idx):
    enlace = rom if rom.startswith("./") else "./" + rom.lstrip("/")
    if os.path.isfile(os.path.join(os.path.dirname(ROMS), enlace[2:])):
        return enlace
    alt = idx.get(os.path.basename(enlace).lower())
    return alt[0] if alt else None


def calcular():
    """Devuelve dict con actuales, nuevos, no_enlazados (listas de textos) o {'error': texto}."""
    cfgs = glob.glob(os.path.join(COLECCIONES, "custom-*.cfg"))
    cfg = next((c for c in cfgs if os.path.basename(c).lower() == "custom-torneos.cfg"), None)
    if not cfg:
        return {"error": "No existe la colección 'Torneos'. Instala primero el instalador de torneos."}
    try:
        with urllib.request.urlopen(API, timeout=60) as r:
            juegos = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return {"error": "No se pudo descargar la lista de juegos de torneos.retroal.com (%s). "
                         "Comprueba la conexión a internet." % e}
    if isinstance(juegos, dict):
        juegos = juegos.get("juegos") or juegos.get("data") or []

    idx = indice_roms()
    existentes = leer_cfg(cfg)
    nombres, nuevos, no_enlazados = {}, [], []
    for j in juegos:
        rom = (j.get("rom") or "").strip()
        nombre = (j.get("nombre") or "?").strip()
        if not rom:
            continue
        enlace = enlace_de(rom, idx)
        if not enlace:
            no_enlazados.append("%s  (%s)" % (nombre, rom))
            continue
        nombres[enlace] = nombre
        if enlace not in existentes and enlace not in [n[0] for n in nuevos]:
            nuevos.append((enlace, nombre))

    actuales = []
    for e in existentes:
        if e.lower().endswith(".sh"):
            continue
        nombre = nombres.get(e)
        if not nombre:
            base = os.path.splitext(os.path.basename(e))[0]
            nombre = re.sub(r"^-\s*|\s*-\s*$", "", base).strip() or base
        actuales.append(nombre)
    return {"cfg": cfg, "actuales": actuales, "nuevos": nuevos, "no_enlazados": no_enlazados}


def aplicar(cfg, nuevos):
    """Para ES, añade las líneas a la colección y lo arranca de nuevo; va desacoplado porque parar ES
    mata también esta aplicación."""
    with open(NUEVOS, "w", encoding="utf-8") as f:
        f.write("".join(e + "\n" for e, _ in nuevos))
    script = (
        "/etc/init.d/S31emulationstation stop >/dev/null 2>&1; sleep 2; "
        "[ -s '{c}' ] && [ -n \"$(tail -c1 '{c}')\" ] && echo >> '{c}'; "
        "while IFS= read -r l; do [ -z \"$l\" ] || grep -qxF \"$l\" '{c}' || echo \"$l\" >> '{c}'; done < '{n}'; "
        "rm -f '{n}'; /etc/init.d/S31emulationstation start >/dev/null 2>&1"
    ).format(c=cfg, n=NUEVOS)
    subprocess.Popen(["setsid", "nohup", "bash", "-c", script], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


class App:
    def __init__(self, pygame, screen):
        self.pg = pygame
        self.screen = screen
        self.w, self.h = screen.get_size()
        self.s = self.h / 1080.0
        self.fonts = {}
        self.data = None
        self.focus = 1
        self.scroll = [0.0, 0.0, 0.0]
        self.max_scroll = [0.0, 0.0, 0.0]
        self.tick = 0
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        d = calcular()
        if "error" not in d:
            self.focus = 1 if d["nuevos"] else 0
        self.data = d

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
                path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iconos", name + ".png")
                cache[key] = self.pg.transform.smoothscale(self.pg.image.load(path), (size, size))
            except Exception:
                cache[key] = None
        return cache[key]

    def fit(self, font, text, maxw):
        if font.size(text)[0] <= maxw:
            return text
        while text and font.size(text + "…")[0] > maxw:
            text = text[:-1]
        return text + "…"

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

    def draw_list(self, i, rect, titulo, items, color, vacio):
        pg, s = self.pg, self.s
        self.neon_rect(rect, color if self.focus == i else PANEL_BORDER, 3 if self.focus == i else 2)
        pad = int(24 * s)
        head = self.font(34, True).render("%s (%d)" % (titulo, len(items)), True, color)
        self.screen.blit(head, (rect.x + pad, rect.y + int(18 * s)))
        top = rect.y + int(78 * s)
        area = pg.Rect(rect.x + pad, top, rect.w - 2 * pad, rect.bottom - top - int(20 * s))
        f = self.font(30)
        lh = f.get_linesize() + int(6 * s)
        if not items:
            for k, line in enumerate(self.wrap(f, vacio, area.w)):
                self.screen.blit(f.render(line, True, MUTED), (area.x, area.y + k * lh))
            self.max_scroll[i] = 0
            return
        self.max_scroll[i] = max(0.0, len(items) * lh - area.h)
        self.scroll[i] = min(self.scroll[i], self.max_scroll[i])
        prev = self.screen.get_clip()
        self.screen.set_clip(area)
        y = area.y - self.scroll[i]
        for it in items:
            if y + lh >= area.y and y <= area.bottom:
                self.screen.blit(f.render(self.fit(f, it, area.w), True, TEXT), (area.x, y))
            y += lh
        self.screen.set_clip(prev)

    def draw(self):
        pg, s = self.pg, self.s
        self.tick += 1
        self.background()
        self.glow_text("★ CARGAR JUEGOS ★", 64, YELLOW, MAGENTA, int(30 * s))
        margin = int(60 * s)
        f = self.font(28)
        info = ("Busca en torneos.retroal.com los juegos nuevos y los añade a la colección Torneos "
                "(solo los que tienen su ROM en esta Batocera).")
        for k, line in enumerate(self.wrap(f, info, self.w - 2 * margin)):
            img = f.render(line, True, MUTED)
            self.screen.blit(img, ((self.w - img.get_width()) // 2, int(120 * s) + k * (f.get_linesize() + 2)))
        top = int(215 * s)
        bottom = self.h - int(110 * s)
        d = self.data
        if d is None:
            txt = "Consultando el servicio" + "." * (self.tick // 8 % 4)
            img = self.font(40, True).render(txt, True, TEXT)
            self.screen.blit(img, ((self.w - img.get_width()) // 2, self.h // 2 - img.get_height()))
            self.hints([("b", "Salir")])
            return
        if "error" in d:
            r = pg.Rect(margin, top, self.w - 2 * margin, int(260 * s))
            self.neon_rect(r, RED, 3)
            f2 = self.font(34)
            for k, line in enumerate(self.wrap(f2, d["error"], r.w - int(60 * s))):
                self.screen.blit(f2.render(line, True, TEXT),
                                 (r.x + int(30 * s), r.y + int(30 * s) + k * (f2.get_linesize() + 4)))
            self.hints([("b", "Salir")])
            return
        gap = int(30 * s)
        cw = (self.w - 2 * margin - 2 * gap) // 3
        rects = [pg.Rect(margin + k * (cw + gap), top, cw, bottom - top) for k in range(3)]
        self.draw_list(0, rects[0], "COLECCIÓN ACTUAL", d["actuales"], YELLOW, "La colección está vacía.")
        self.draw_list(1, rects[1], "NUEVOS AÑADIDOS", ["+ " + n for _, n in d["nuevos"]], GREEN,
                       "No hay juegos nuevos: la colección ya está al día.")
        self.draw_list(2, rects[2], "SIN ROM AQUÍ", d["no_enlazados"], RED,
                       "Todos los juegos con ROM del servicio están enlazados.")
        salir = "Aplicar y reiniciar EmulationStation" if d["nuevos"] else "Salir"
        self.hints([("leftright", "Lista"), ("updown", "Desplazar"), ("b", salir)])

    def move(self, dy):
        i = self.focus
        self.scroll[i] = max(0.0, min(self.max_scroll[i], self.scroll[i] + dy))


def main():
    args = sys.argv[1:]
    shot = args[args.index("--shot") + 1] if "--shot" in args else None
    import pygame

    pygame.init()
    pygame.font.init()
    pygame.joystick.init()
    if shot:
        screen = pygame.Surface((1920, 1080))
    else:
        pygame.mouse.set_visible(False)
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.display.set_caption("Retroal Cargar juegos")
    pads = []
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        pads.append(j)

    app = App(pygame, screen)
    if shot:
        t0 = time.time()
        while app.data is None and time.time() - t0 < 60:
            time.sleep(0.2)
        app.draw()
        pygame.image.save(screen, shot)
        return

    clock = pygame.time.Clock()
    running, last_axis = True, 0.0
    while running:
        dt = clock.tick(30) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_q, pygame.K_RETURN):
                    running = False
                elif e.key == pygame.K_LEFT:
                    app.focus = (app.focus - 1) % 3
                elif e.key in (pygame.K_RIGHT, pygame.K_TAB):
                    app.focus = (app.focus + 1) % 3
            elif e.type == pygame.JOYHATMOTION:
                if e.value[0]:
                    app.focus = (app.focus + e.value[0]) % 3
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button in (0, 1):
                    running = False
                elif e.button in (4, 9):
                    app.focus = (app.focus - 1) % 3
                elif e.button in (5, 10):
                    app.focus = (app.focus + 1) % 3
        keys = pygame.key.get_pressed()
        vy = (keys[pygame.K_DOWN] - keys[pygame.K_UP]) + (keys[pygame.K_PAGEDOWN] - keys[pygame.K_PAGEUP]) * 3
        for j in pads:
            if j.get_numhats():
                vy -= j.get_hat(0)[1]
            if j.get_numaxes() >= 2:
                ay = j.get_axis(1)
                if abs(ay) > 0.3:
                    vy += ay * 1.5
                ax = j.get_axis(0)
                now = time.time()
                if abs(ax) > 0.7 and now - last_axis > 0.35:
                    app.focus = (app.focus + (1 if ax > 0 else -1)) % 3
                    last_axis = now
        if vy:
            app.move(vy * 900 * app.s * dt)
        app.draw()
        pygame.display.flip()

    d = app.data
    if d and "error" not in d and d["nuevos"]:
        aplicar(d["cfg"], d["nuevos"])
    pygame.quit()


if __name__ == "__main__":
    main()

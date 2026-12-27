#!/usr/bin/env python3
"""Port "Documentación" de Arcades Retroal para Batocera (pygame, manejable con mando).

Lista los PDF que publica https://toolbox.retroal.com/api/documentacion.php y, al abrir uno, lo descarga SIEMPRE a
un directorio temporal (así se ve la versión publicada más reciente) y lo abre con el visor de PDF del sistema
Ayuda (retroal-ayuda/visor_pdf.py). Al cerrar el visor se borra el PDF; no se guarda nada. Requiere internet.

Mando/teclado: arriba/abajo = mover, A / Enter = abrir, B / Esc = salir, START / SELECT / F5 = recargar la lista.
Prueba en el PC: documentacion.py --shot captura.png [--size 1280x720]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

API_URL = os.environ.get("RETROAL_DOC_API", "https://toolbox.retroal.com/api/documentacion.php")
BASE_DIR = os.environ.get("RETROAL_DOC_DIR", "/userdata/system/retroal-documentacion")

VISOR = os.environ.get("RETROAL_VISOR_PDF", "/userdata/system/retroal-ayuda/visor_pdf.py")

BG = (6, 2, 20)
PANEL = (20, 8, 48)
PANEL_BORDER = (110, 50, 190)
ACCENT = (0, 240, 255)
MAGENTA = (255, 40, 200)
YELLOW = (255, 230, 0)
GREEN = (80, 255, 140)
TEXT = (240, 240, 255)
MUTED = (160, 150, 210)

FONT_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf"]
FONT_BOLD_PATHS = ["/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf", "C:/Windows/Fonts/consolab.ttf"]


def http_get(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "batocera-retroal-documentacion"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def human_size(n):
    n = int(n or 0)
    return "%.1f MB" % (n / 1048576.0) if n >= 1048576 else "%d KB" % max(1, round(n / 1024.0))


def clean_items(data):
    items = []
    for d in data if isinstance(data, list) else []:
        if isinstance(d, dict) and isinstance(d.get("id"), int) and d.get("titulo"):
            items.append({"id": d["id"], "titulo": str(d["titulo"]), "tamano": int(d.get("tamano") or 0),
                          "fecha": int(d.get("fecha") or 0)})
    return items


class App:
    def __init__(self, pg, screen):
        self.pg = pg
        self.screen = screen
        self.w, self.h = screen.get_size()
        self.s = self.h / 1080.0
        self.fonts = {}
        self.items = []
        self.sel = 0
        self.scroll = 0.0
        self.status = "Cargando…"
        self.fetch = None  # resultado del hilo que consulta la API
        self.job = None  # resultado del hilo que descarga un PDF
        self.job_title = ""
        self.error_text = ""
        self.error_until = 0.0
        self.rects = []

    # ---------- utilidades de dibujo ----------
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
        self.screen.blit(sh, (x + d * 2, y + d * 2))
        self.screen.blit(f.render(text, True, color), (x, y))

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
        return x

    def fit(self, font, text, width):
        while font.size(text)[0] > width and len(text) > 2:
            text = text[:-2].rstrip() + "…" if not text.endswith("…") else text[:-2] + "…"
        return text

    # ---------- datos ----------
    def set_items(self, items):
        self.items = items
        self.sel = min(self.sel, max(0, len(items) - 1))

    def start_fetch(self):
        if self.fetch is not None:
            return
        self.status = "Actualizando lista…"
        res = self.fetch = {"done": False, "data": None, "err": None}

        def work():
            try:
                res["data"] = clean_items(json.loads(http_get(API_URL).decode("utf-8")))
            except Exception as e:
                res["err"] = e
            res["done"] = True

        threading.Thread(target=work, daemon=True).start()

    def poll_fetch(self):
        r = self.fetch
        if not r or not r["done"]:
            return
        self.fetch = None
        if r["err"] is not None:
            self.status = "Sin conexión: no se puede consultar la documentación"
            return
        self.set_items(r["data"])
        self.status = "%d documentos" % len(self.items)
    def busy(self):
        return self.job is not None

    def open_doc(self, idx):
        if self.busy() or not (0 <= idx < len(self.items)):
            return
        it = self.items[idx]
        self.job_title = it["titulo"]
        tmpdir = tempfile.mkdtemp(prefix="retroal-doc-")
        path = os.path.join(tmpdir, "%d.pdf" % int(it["id"]))
        res = self.job = {"done": False, "ok": False, "err": None, "cancel": False, "path": path, "dir": tmpdir}

        def work():
            try:
                data = http_get("%s?descargar=%d" % (API_URL, it["id"]), 60)
                if not data.startswith(b"%PDF-"):
                    raise ValueError("respuesta no válida")
                with open(path, "wb") as f:
                    f.write(data)
                res["ok"] = True
            except Exception as e:
                res["err"] = e
            res["done"] = True

        threading.Thread(target=work, daemon=True).start()
    def cancel_job(self):
        if self.job:
            self.job["cancel"] = True
            self.job = None

    def poll_job(self):
        r = self.job
        if not r or not r["done"]:
            return None
        self.job = None
        if r["cancel"] or not r["ok"]:
            shutil.rmtree(r["dir"], ignore_errors=True)
        if r["cancel"]:
            return None
        if not r["ok"]:
            self.error_text = "No se pudo descargar el documento (¿hay internet?)"
            self.error_until = time.time() + 4
            return None
        return r

    # ---------- geometría ----------
    def geometry(self):
        s = self.s
        m = int(60 * s)
        top = int(190 * s)
        bottom = int(110 * s)
        row_h = int(96 * s)
        gap = int(14 * s)
        return m, top, bottom, row_h, gap

    def max_scroll(self):
        m, top, bottom, row_h, gap = self.geometry()
        total = len(self.items) * (row_h + gap) - gap
        return max(0.0, total - (self.h - top - bottom))

    def row_rect(self, i):
        m, top, bottom, row_h, gap = self.geometry()
        return self.pg.Rect(m, top + i * (row_h + gap) - int(self.scroll), self.w - 2 * m, row_h)

    def ensure_visible(self):
        m, top, bottom, row_h, gap = self.geometry()
        r = self.row_rect(self.sel)
        if r.top < top:
            self.scroll -= top - r.top
        elif r.bottom > self.h - bottom:
            self.scroll += r.bottom - (self.h - bottom)
        self.scroll = max(0.0, min(self.scroll, self.max_scroll()))

    def move(self, d):
        if self.items:
            self.sel = max(0, min(len(self.items) - 1, self.sel + d))
            self.ensure_visible()

    def scroll_by(self, px):
        self.scroll = max(0.0, min(self.scroll + px, self.max_scroll()))

    def hover(self, pos):
        m, top, bottom, row_h, gap = self.geometry()
        if not (top <= pos[1] <= self.h - bottom):
            return None
        for i in range(len(self.items)):
            if self.row_rect(i).collidepoint(pos):
                return i
        return None

    # ---------- pintado ----------
    def draw(self):
        pg, s = self.pg, self.s
        self.draw_background()
        m, top, bottom, row_h, gap = self.geometry()
        self.glow_text("DOCUMENTACIÓN", 72, ACCENT, MAGENTA, m, int(40 * s))
        sub = self.font(26).render("Manuales y guías de Arcades Retroal en PDF", True, MUTED)
        self.screen.blit(sub, (m, int(130 * s)))

        f_title, f_meta = self.font(34, True), self.font(22)
        view = pg.Rect(0, top, self.w, self.h - top - bottom)
        self.screen.set_clip(view)
        if not self.items:
            msg = "Sin documentos" if self.fetch is None else "Cargando…"
            t = self.font(34).render(msg, True, MUTED)
            self.screen.blit(t, t.get_rect(center=(self.w // 2, self.h // 2)))
        for i, it in enumerate(self.items):
            r = self.row_rect(i)
            if r.bottom < top or r.top > self.h - bottom:
                continue
            selected = i == self.sel
            self.neon_rect(r, PANEL, MAGENTA if selected else PANEL_BORDER, 4 if selected else 2)
            pad = int(26 * s)
            estado, color = "PDF", MUTED
            right = f_meta.render(estado, True, color)
            self.screen.blit(right, (r.right - pad - right.get_width(), r.y + (r.height - right.get_height()) // 2))
            title = self.fit(f_title, it["titulo"], r.width - 2 * pad - right.get_width() - int(30 * s))
            self.screen.blit(f_title.render(title, True, YELLOW if selected else TEXT), (r.x + pad, r.y + int(14 * s)))
            self.screen.blit(f_meta.render(human_size(it["tamano"]), True, MUTED), (r.x + pad, r.y + int(58 * s)))
        self.screen.set_clip(None)

        ms = self.max_scroll()
        if ms > 0:
            bar_h = max(int(40 * s), int(view.height * view.height / (view.height + ms)))
            bar_y = top + int((view.height - bar_h) * self.scroll / ms)
            pg.draw.rect(self.screen, ACCENT, (self.w - int(22 * s), bar_y, int(8 * s), bar_h))

        f_foot = self.font(21)
        y = self.h - int(80 * s)
        x = self.draw_hints([("updown", "Mover"), ("b", "Abrir"), ("a", "Salir"), ("start", "Recargar")], m, y, f_foot)
        st = f_foot.render(self.status, True, MUTED)
        self.screen.blit(st, (self.w - m - st.get_width(), y + (f_foot.get_linesize() - st.get_height()) // 2))
        self.draw_scanlines()
        if self.job is not None or time.time() < self.error_until:
            self.draw_overlay()

    def draw_overlay(self):
        pg, s = self.pg, self.s
        veil = pg.Surface((self.w, self.h), pg.SRCALPHA)
        veil.fill((0, 0, 0, 190))
        self.screen.blit(veil, (0, 0))
        if self.job is not None:
            dots = "." * (int(time.time() * 2) % 4)
            lines = ["Descargando documento" + dots, self.job_title]
        else:
            lines = [self.error_text]
        y = self.h // 2 - int(40 * s)
        for i, text in enumerate(lines):
            f = self.font(44 if i == 0 else 30, i == 0)
            img = f.render(self.fit(f, text, self.w - int(120 * s)), True, TEXT if i == 0 else MUTED)
            self.screen.blit(img, img.get_rect(center=(self.w // 2, y)))
            y += int(70 * s)


def run_viewer(path):
    """Abre el PDF con el visor del sistema Ayuda y espera a que se cierre."""
    visor = VISOR if os.path.exists(VISOR) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "retroal-ayuda", "visor_pdf.py")
    try:
        subprocess.call([sys.executable, visor, path])
    except Exception:
        pass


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

    def open_display():
        if shot:
            return pygame.Surface(size or (1920, 1080))
        scr = pygame.display.set_mode(size or (0, 0), 0 if size else pygame.FULLSCREEN)
        pygame.display.set_caption("Retroal Documentación")
        pygame.mouse.set_visible(False)
        return scr

    screen = open_display()
    pads = []
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        pads.append(j)

    app = App(pygame, screen)
    app.start_fetch()


    if shot:
        deadline = time.time() + 15
        while time.time() < deadline and app.fetch is not None:
            app.poll_fetch()
            time.sleep(0.2)
        app.poll_fetch()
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
                continue
            if app.busy():
                if (e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_q)) or \
                        (e.type == pygame.JOYBUTTONDOWN and e.button == 1):
                    app.cancel_job()
                continue
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif e.key == pygame.K_UP:
                    app.move(-1)
                elif e.key == pygame.K_DOWN:
                    app.move(1)
                elif e.key == pygame.K_PAGEUP:
                    app.move(-5)
                elif e.key == pygame.K_PAGEDOWN:
                    app.move(5)
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    app.open_doc(app.sel)
                elif e.key == pygame.K_F5:
                    app.start_fetch()
            elif e.type == pygame.JOYHATMOTION:
                if e.value[1]:
                    app.move(-e.value[1])
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button == 1:
                    running = False
                elif e.button == 0:
                    app.open_doc(app.sel)
                elif e.button in (6, 7):
                    app.start_fetch()
                elif e.button == 4:
                    app.move(-5)
                elif e.button == 5:
                    app.move(5)
            elif e.type == pygame.JOYAXISMOTION:
                now = time.time()
                if e.axis == 1 and abs(e.value) > 0.7 and now - last_axis > 0.2:
                    last_axis = now
                    app.move(1 if e.value > 0 else -1)
            elif e.type == pygame.MOUSEMOTION:
                i = app.hover(e.pos)
                if i is not None:
                    app.sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                i = app.hover(e.pos)
                if i is not None:
                    app.sel = i
                    app.open_doc(i)
            elif e.type == pygame.MOUSEWHEEL:
                app.scroll_by(-e.y * 120 * app.s)

        app.poll_fetch()
        job = app.poll_job()
        if job:
            # El visor abre su propia ventana a pantalla completa: se cierra la nuestra mientras tanto
            pygame.display.quit()
            try:
                run_viewer(job["path"])
            finally:
                shutil.rmtree(job["dir"], ignore_errors=True)
            pygame.display.init()
            app.screen = open_display()
            app.__dict__.pop("_icons", None)
            pygame.event.clear()
        app.draw()
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()

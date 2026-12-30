#!/usr/bin/env python3
"""Pantalla de récords de Arcades Retroal para Batocera (pygame, sin navegador)."""
import hashlib
import json
import os
import sys
import threading
import time
import unicodedata
import urllib.request
from datetime import datetime

API_URL = "https://torneos.retroal.es/api/records.php"
API_CLASIFICACION_URL = "https://torneos.retroal.es/api/clasificacion_torneito.php"
API_SUPER_URL = "https://torneos.retroal.es/api/records_supertorneos.php"
API_RETOS_URL = "https://torneos.retroal.es/api/records_retos.php"
CACHE_DIR = os.environ.get("RETROAL_CACHE_DIR", "/userdata/system/retroal-records")
CACHE_FILE = os.path.join(CACHE_DIR, "records.json")
REFRESH_SECONDS = 600

SECTIONS = [
    ("ultimos", "ÚLTIMOS RECORDS", (120, 255, 120)),
    ("torneito", "TORNEITO", (0, 220, 255)),
    ("reto", "RETO", (255, 80, 200)),
    ("supertorneos", "SUPERTORNEOS", (255, 210, 40)),
]
# secciones con lista a la izquierda y detalle a la derecha: clave -> (nombre en plural, en singular)
MASTER_SECTIONS = {"supertorneos": ("supertorneos", "supertorneo"), "reto": ("retos", "reto")}
# columna (0 izquierda, 1 derecha) cuyo ↑↓ elige elemento en cada sección con lista
LIST_FOCUS = {"supertorneos": 0, "reto": 0, "torneito": 1}
KB_ROWS = [list("ABCDEFGHIJ"), list("KLMNOPQRST"), list("UVWXYZ0123"), list("456789-'.:"), ["ESPACIO", "BORRAR", "LIMPIAR", "LISTO"]]


def norm_text(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")

# Paleta de recreativa de los 90: fondo casi negro azulado y neones saturados
BG = (6, 2, 20)
PANEL = (20, 8, 48)
PANEL_BORDER = (110, 50, 190)
MAGENTA = (255, 40, 200)
YELLOW = (255, 230, 0)
TEXT = (240, 240, 255)
MUTED = (160, 150, 210)
MEDALS = [(255, 215, 0), (200, 205, 215), (205, 127, 50)]

FONT_PATHS = [
    "/usr/share/fonts/dejavu/DejaVuSansMono.ttf",
    "C:/Windows/Fonts/consola.ttf",
]
FONT_BOLD_PATHS = [
    "/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf",
    "C:/Windows/Fonts/consolab.ttf",
]


def fetch_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "batocera-retroal-records"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_json():
    data = fetch_url(API_URL)
    for key, url in (("clasificacion", API_CLASIFICACION_URL), ("super", API_SUPER_URL), ("retos_det", API_RETOS_URL)):
        try:
            data[key] = fetch_url(url)
        except Exception:
            # si solo falla una de ellas, se conserva la de la caché
            cached, _ = load_cache()
            if cached and cached.get(key):
                data[key] = cached[key]
    return data


def cover_path(url):
    ext = os.path.splitext(url.split("?")[0])[1].lower()[:5] or ".img"
    return os.path.join(CACHE_DIR, "covers", hashlib.md5(url.encode()).hexdigest() + ext)


def download_cover(url):
    path = cover_path(url)
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "batocera-retroal-records"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = resp.read()
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)


def load_cache():
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f), os.path.getmtime(CACHE_FILE)
    except (OSError, ValueError):
        return None, None


def save_cache(data):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, CACHE_FILE)
    except OSError:
        pass


def score_of(record):
    for v in record.get("valores", []):
        if v.get("tipo") == "numero" and v.get("valor_num") is not None:
            return v["valor_num"]
    return 0


def fmt_num(n):
    return f"{int(n):,}".replace(",", ".")


def fmt_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").strftime("%d/%m/%y")
    except (TypeError, ValueError):
        return s or ""


def cell_text(v):
    if v is None:
        return ""
    if v.get("tipo") == "numero" and v.get("valor_num") is not None:
        return fmt_num(v["valor_num"])
    return str(v.get("valor") or "")


def table_columns(records):
    """Columnas de parámetros (nombre, es_numérica) en orden de aparición."""
    cols = {}
    for r in records:
        for v in r.get("valores", []):
            if cell_text(v):
                cols.setdefault(v["parametro"], v.get("tipo") == "numero")
    # "Fase Texto" suele repetir el valor de "Fase": se oculta si siempre coincide
    for name in list(cols):
        if not name.endswith("Texto"):
            continue
        dup = True
        for r in records:
            vals = {v["parametro"]: cell_text(v) for v in r.get("valores", [])}
            if vals.get(name) and vals[name] not in [t for k, t in vals.items() if k != name]:
                dup = False
        if dup:
            del cols[name]
    return list(cols.items())

def cover_map(data):
    by_id, by_name = {}, {}
    for j in data.get("juegos") or []:
        url = j.get("logo") or j.get("caratula")
        if url:
            by_id[j.get("id")] = url
            by_name[(j.get("nombre") or "").strip().lower()] = url
    return by_id, by_name


def group_by_game(records, subtitle="", covers=None):
    by_id, by_name = covers or ({}, {})
    groups = {}
    for r in records:
        groups.setdefault(r.get("juego_id"), []).append(r)
    cards = []
    for recs in groups.values():
        recs.sort(key=score_of, reverse=True)
        name = recs[0].get("juego", "?")
        cover = by_id.get(recs[0].get("juego_id")) or by_name.get(name.strip().lower())
        cards.append({"title": name, "subtitle": subtitle, "records": recs, "cover": cover})
    return cards


def build_cards(data):
    """Devuelve {seccion: [tarjeta, ...]} con una tarjeta por juego."""
    out = {}
    covers = cover_map(data)
    tor = data.get("torneito") or []
    out["ultimos"] = group_by_game(tor, "", covers)
    return out


def build_torneito(data):
    """(tarjeta de clasificación general, lista de juegos con su top10) del Torneito."""
    clasif = data.get("clasificacion") or {}
    ranking = [
        {
            "usuario": j.get("nombre", "?"),
            "posicion": j.get("posicion"),
            "valores": [{"parametro": "Puntos", "tipo": "numero", "valor": str(j.get("puntos", 0)), "valor_num": j.get("puntos", 0)}],
        }
        for j in clasif.get("jugadores") or []
    ]
    card = {"title": "Clasificación", "subtitle": "Torneito", "records": ranking, "no_date": True}
    juegos = []
    for g in clasif.get("juegos") or []:
        top = g.get("top10") or []
        juegos.append({
            "nombre": g.get("juego") or "?",
            "logo": g.get("logo"),
            "top": [t.get("usuario", "") for t in top],
            "cards": [{"title": g.get("juego") or "?", "subtitle": "Torneito", "records": top, "cover": g.get("logo")}],
        })
    return card, juegos


def build_retos(data):
    """Lista de retos con una tarjeta por juego (top10)."""
    out = []
    for r in (data.get("retos_det") or {}).get("retos") or []:
        cards = [
            {"title": j.get("nombre", "?"), "subtitle": r.get("nombre", ""), "records": j.get("top10") or [], "cover": j.get("logo")}
            for j in r.get("juegos") or []
        ]
        out.append({"nombre": r.get("nombre", "?"), "logo": r.get("logo"), "cards": cards})
    return out


def build_supers(data):
    """Lista de supertorneos con sus tarjetas: clasificación general + una por juego."""
    out = []
    for st in (data.get("super") or {}).get("supertorneos") or []:
        ranking = [
            {
                "usuario": c.get("usuario", "?"),
                "posicion": c.get("posicion"),
                "valores": [{"parametro": "Puntos", "tipo": "numero", "valor": str(c.get("puntos", 0)), "valor_num": c.get("puntos", 0)}],
            }
            for c in st.get("clasificacion") or []
        ]
        cards = [{"title": "Clasificación general", "subtitle": st.get("nombre", ""), "records": ranking, "cover": st.get("logo"), "no_date": True}]
        for j in st.get("juegos") or []:
            cards.append({"title": j.get("nombre", "?"), "subtitle": "", "records": j.get("top10") or [], "cover": j.get("logo")})
        out.append({"nombre": st.get("nombre", "?"), "logo": st.get("logo"), "cards": cards})
    return out


class App:
    def __init__(self, pygame, screen):
        self.pg = pygame
        self.screen = screen
        self.w, self.h = screen.get_size()
        self.s = self.h / 1080.0
        self.fonts = {}
        self.cards = {}
        self.lists = {}
        self.sels = {}
        self.clasif = None
        self.popup = False
        self.filter = ""
        self.typing = False
        self.kb = False
        self.kb_pos = [0, 0]
        self.section = 0
        self.scroll = [[0.0, 0.0] for _ in SECTIONS]
        self.max_scroll = [0.0, 0.0]
        self.split = False
        self.focus = 0
        self.status = "Cargando…"
        self.updated = None
        self.lock = threading.Lock()
        self.pending = None
        self.fetching = False
        self.last_fetch = 0.0
        self.top = 0
        self.bottom = 0
        self.covers = {}
        self.cover_scaled = {}
        self.cover_queue = []
        self.cover_busy = False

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
        r = pg.Rect(r)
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
    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            px = max(10, int(size * self.s))
            paths = FONT_BOLD_PATHS if bold else FONT_PATHS
            path = next((p for p in paths if os.path.exists(p)), None)
            self.fonts[key] = self.pg.font.Font(path, px)
        return self.fonts[key]

    def fit(self, font, text, maxw):
        if font.size(text)[0] <= maxw:
            return text
        while text and font.size(text + "…")[0] > maxw:
            text = text[:-1]
        return text + "…"

    def set_data(self, data, ts, offline=False):
        self.cards = build_cards(data)
        self.clasif, torneito = build_torneito(data)
        self.lists = {"torneito": torneito, "supertorneos": build_supers(data), "reto": build_retos(data)}
        urls = [j.get("logo") or j.get("caratula") for j in data.get("juegos") or [] if j.get("logo") or j.get("caratula")]
        for lst in self.lists.values():
            for st in lst:
                urls += [c["cover"] for c in st["cards"] if c.get("cover")]
                if st.get("logo"):
                    urls.append(st["logo"])
        self.prefetch_covers(list(dict.fromkeys(urls)))
        self.updated = ts
        when = datetime.fromtimestamp(ts).strftime("%d/%m %H:%M")
        self.status = f"Sin conexión · datos del {when}" if offline else f"Actualizado {when}"

    def prefetch_covers(self, urls):
        with self.lock:
            self.cover_queue += [u for u in urls if u not in self.cover_queue and not os.path.exists(cover_path(u))]
            if self.cover_busy or not self.cover_queue:
                return
            self.cover_busy = True

        def work():
            while True:
                with self.lock:
                    if not self.cover_queue:
                        self.cover_busy = False
                        return
                    url = self.cover_queue.pop(0)
                try:
                    download_cover(url)
                except Exception:
                    self.covers[url] = False

        threading.Thread(target=work, daemon=True).start()

    def get_cover(self, url, box_w, box_h):
        """Carátula escalada para caber en la caja; None si aún se descarga, False si falló."""
        img = self.covers.get(url)
        if img is None:
            path = cover_path(url)
            if not os.path.exists(path):
                return None
            try:
                raw = self.pg.image.load(path)
                img = self.pg.Surface(raw.get_size(), self.pg.SRCALPHA, 32)
                img.blit(raw, (0, 0))
            except Exception:
                img = False
            self.covers[url] = img
        if img is False:
            return False
        key = (url, box_w, box_h)
        if key not in self.cover_scaled:
            k = min(box_w / img.get_width(), box_h / img.get_height())
            size = (max(1, int(img.get_width() * k)), max(1, int(img.get_height() * k)))
            self.cover_scaled[key] = self.pg.transform.smoothscale(img, size)
        return self.cover_scaled[key]

    def start_fetch(self):
        if self.fetching:
            return
        self.fetching = True
        self.last_fetch = time.time()
        self.status = "Actualizando…" if self.cards else "Cargando…"

        def work():
            try:
                data = fetch_json()
                save_cache(data)
                result = (data, time.time(), False)
            except Exception:
                result = None
            with self.lock:
                self.pending = result
                self.fetching = False
                self.done = True

        self.done = False
        threading.Thread(target=work, daemon=True).start()

    def poll_fetch(self):
        with self.lock:
            res, self.pending = self.pending, None
            done, self.done = self.done, False
        if res:
            self.set_data(*res)
        elif done:
            cached, ts = load_cache()
            if cached is not None:
                self.set_data(cached, ts, offline=True)
            else:
                self.status = "Sin conexión y sin datos en caché"
        if not self.fetching and time.time() - self.last_fetch > REFRESH_SECONDS:
            self.start_fetch()

    # ---------- dibujo ----------
    def draw_card(self, x, y, w, card, accent):
        pg, s = self.pg, self.s
        pad = int(18 * s)
        f_title, f_sub = self.font(34, True), self.font(22)
        f_row, f_head = self.font(28, True), self.font(20, True)
        f_cell = self.font(26)
        row_h = int(44 * s)
        cover_url = card.get("cover")
        head_h = int((120 if cover_url else 88) * s)
        th_h = int(36 * s)
        recs = card["records"]
        h = head_h + th_h + row_h * max(1, len(recs)) + pad
        if y + h < self.top or y > self.h - self.bottom:
            return h

        cols = table_columns(recs)
        gap = int(20 * s)
        rank_w = int(50 * s)
        date_w = 0 if card.get("no_date") else f_head.size("00/00/00")[0]
        pw = []
        for ci, (name, num) in enumerate(cols):
            fv = f_row if ci == 0 and num else f_cell
            texts = [cell_text(next((v for v in r.get("valores", []) if v["parametro"] == name), None)) for r in recs]
            pw.append(max([f_head.size(name.upper())[0]] + [fv.size(t)[0] for t in texts]))
        inner = w - 2 * pad - rank_w - date_w
        name_min = max([f_row.size(r.get("usuario", "?"))[0] for r in recs] + [f_head.size("JUGADOR")[0]])
        avail = inner - name_min - gap * (len(cols) + 1)
        if sum(pw) > avail > 0:
            k = avail / sum(pw)
            pw = [int(p * k) for p in pw]
        name_w = inner - sum(pw) - gap * (len(cols) + 1)

        self.neon_rect((x, y, w, h), PANEL, PANEL_BORDER)
        pg.draw.rect(self.screen, accent, (x, y + int(14 * s), int(6 * s), head_h - int(28 * s)))
        tx = x + pad
        if cover_url:
            box_w, box_h = int(170 * s), head_h - int(20 * s)
            img = self.get_cover(cover_url, box_w, box_h)
            if img is not False:
                if img:
                    self.screen.blit(img, (tx + (box_w - img.get_width()) // 2, y + (head_h - img.get_height()) // 2))
                tx += box_w + int(16 * s)
        tw = x + w - pad - tx
        th = f_title.get_height() + (f_sub.get_height() if card["subtitle"] else 0)
        ty = y + (head_h - th) // 2
        title = self.fit(f_title, card["title"], tw)
        self.screen.blit(f_title.render(title, True, accent), (tx, ty))
        if card["subtitle"]:
            sub = self.fit(f_sub, card["subtitle"], tw)
            self.screen.blit(f_sub.render(sub, True, MUTED), (tx, ty + f_title.get_height()))

        # posiciones x de cada columna
        x_name = x + pad + rank_w
        x_cols = []
        cx = x_name + name_w + gap
        for p in pw:
            x_cols.append(cx)
            cx += p + gap
        x_date_right = x + w - pad

        def put(font, text, color, left, width, right_align, cy):
            text = self.fit(font, text, width)
            img = font.render(text, True, color)
            px = left + width - img.get_width() if right_align else left
            self.screen.blit(img, (px, cy - img.get_height() // 2))

        hy = y + head_h
        cy = hy + th_h // 2
        put(f_head, "JUGADOR", MUTED, x_name, name_w, False, cy)
        for (name, num), cx, p in zip(cols, x_cols, pw):
            put(f_head, name.upper(), MUTED, cx, p, num, cy)
        if date_w:
            put(f_head, "FECHA", MUTED, x_date_right - date_w, date_w, True, cy)
        pg.draw.line(self.screen, PANEL_BORDER, (x + pad, hy + th_h - 2), (x + w - pad, hy + th_h - 2), 2)

        ry = hy + th_h
        for i, r in enumerate(recs):
            cy = ry + row_h // 2
            color = MEDALS[i] if i < 3 else MUTED
            rank = f_row.render(f"{r.get('posicion') or i + 1}", True, color)
            self.screen.blit(rank, (x + pad + int(30 * s) - rank.get_width(), cy - rank.get_height() // 2))
            put(f_row, r.get("usuario", "?"), TEXT, x_name, name_w, False, cy)
            vals = {v["parametro"]: v for v in r.get("valores", [])}
            for ci, ((name, num), cx, p) in enumerate(zip(cols, x_cols, pw)):
                big = ci == 0 and num
                put(f_row if big else f_cell, cell_text(vals.get(name)), accent if big else TEXT, cx, p, num, cy)
            if date_w:
                put(f_head, fmt_date(r.get("fecha")), MUTED, x_date_right - date_w, date_w, True, cy)
            ry += row_h
        if not recs:
            self.screen.blit(f_cell.render("Sin récords", True, MUTED), (x + pad, ry + int(8 * s)))
        return h

    def draw(self):
        pg, s = self.pg, self.s
        self.draw_background()
        key, label, accent = SECTIONS[self.section]
        margin = int(40 * s)
        gap = int(24 * s)
        self.top = int(170 * s)
        self.bottom = int(56 * s)

        self.glow_text("★ ARCADES RETROAL · RÉCORDS ★", 44, YELLOW, MAGENTA, margin, int(22 * s))
        f_tab = self.font(28, True)
        tx = margin
        ty = int(96 * s)
        for i, (_, name, col) in enumerate(SECTIONS):
            tw = f_tab.size(name)[0] + int(50 * s)
            th = int(50 * s)
            if i == self.section:
                self.neon_rect((tx, ty, tw, th), tuple(c // 3 for c in col), col, 3)
                txt = f_tab.render(name, True, TEXT)
            else:
                self.neon_rect((tx, ty, tw, th), PANEL, PANEL_BORDER)
                txt = f_tab.render(name, True, MUTED)
            self.screen.blit(txt, (tx + (tw - txt.get_width()) // 2, ty + (th - txt.get_height()) // 2))
            tx += tw + int(14 * s)

        if key == "torneito":
            self.draw_torneito(margin, gap, accent)
            return

        if key in MASTER_SECTIONS:
            self.draw_supers(margin, gap, accent)
            return

        # cada tarjeta se coloca en la columna más baja; la clasificación fija la columna izquierda
        cards = self.cards.get(key, [])
        cols = 2 if self.w / self.h > 1.4 else 1
        avail = self.w - 2 * margin - gap * (cols - 1)
        fixed_left = cols == 2 and any(c.get("left") for c in cards)
        if fixed_left:
            lw = int(avail * 0.36)
            widths = [lw, avail - lw]
        else:
            widths = [avail // cols] * cols
        xs = [margin + sum(widths[:i]) + gap * i for i in range(cols)]
        heights = [0] * cols
        clip = pg.Rect(0, self.top, self.w, self.h - self.top - self.bottom)
        self.screen.set_clip(clip)
        self.split = fixed_left
        if not fixed_left:
            self.focus = 0
        offs = self.scroll[self.section] if fixed_left else [self.scroll[self.section][0]] * cols
        if fixed_left:
            n = sum(len(c["records"]) for c in cards if not c.get("left"))
            f_h = self.font(34, True)
            head = self.fit(f_h, "ÚLTIMOS %d RÉCORDS" % n, widths[1])
            self.screen.blit(f_h.render(head, True, accent), (xs[1], self.top - int(offs[1])))
            heights[1] = f_h.get_height() + int(14 * s)
        for card in cards:
            if fixed_left:
                c = 0 if card.get("left") else 1
            else:
                c = heights.index(min(heights))
            y = self.top + heights[c] - int(offs[c])
            heights[c] += self.draw_card(xs[c], y, widths[c], card, accent) + gap
        self.screen.set_clip(None)
        if not cards:
            text = "Sin datos en esta sección" if self.updated else self.status
            self.screen.blit(self.font(30).render(text, True, MUTED), (margin, self.top + int(20 * s)))
        view = self.h - self.top - self.bottom
        if fixed_left:
            self.max_scroll = [max(0.0, h - view) for h in heights]
            bars = [(0, xs[0] + widths[0] + gap // 2 - int(3 * s)), (1, self.w - int(12 * s))]
        else:
            self.max_scroll = [max(0.0, max(heights) - view), 0.0]
            bars = [(0, self.w - int(12 * s))]
        for ci in (0, 1):
            self.scroll[self.section][ci] = min(self.scroll[self.section][ci], self.max_scroll[ci])
        for ci, bx in bars:
            ms = self.max_scroll[ci]
            if ms > 0:
                bar_h = max(int(40 * s), int(view * view / (view + ms)))
                bar_y = self.top + int((view - bar_h) * self.scroll[self.section][ci] / ms)
                color = accent if (not fixed_left or ci == self.focus) else PANEL_BORDER
                pg.draw.rect(self.screen, color, (bx, bar_y, int(6 * s), bar_h), border_radius=3)

        self.draw_footer(margin)

    @property
    def supers(self):
        key = SECTIONS[self.section][0]
        lst = self.lists.get(key, [])
        if key == "torneito" and self.filter.strip():
            words = norm_text(self.filter).split()
            lst = [g for g in lst if all(w in g.setdefault("_n", norm_text(g["nombre"])) for w in words)]
        return lst

    def set_filter(self, text):
        self.filter = text[:24]
        self.sels["torneito"] = 0
        self.scroll[self.section][1] = 0.0

    def start_typing(self):
        if SECTIONS[self.section][0] == "torneito" and not self.popup and not self.kb:
            self.typing = True
            self.focus = 1

    def typing_key(self, e):
        pg = self.pg
        if e.key in (pg.K_ESCAPE, pg.K_RETURN, pg.K_KP_ENTER):
            self.typing = False
        elif e.key in (pg.K_UP, pg.K_DOWN):
            self.typing = False
            self.move_sel(1 if e.key == pg.K_DOWN else -1)
        elif e.key == pg.K_BACKSPACE:
            self.set_filter(self.filter[:-1])
        elif e.unicode and e.unicode.isprintable():
            self.set_filter(self.filter + e.unicode)

    def open_kb(self):
        if SECTIONS[self.section][0] == "torneito" and not self.popup:
            self.kb = True
            self.kb_pos = [0, 0]
            self.focus = 1

    def kb_move(self, dx, dy):
        r, c = self.kb_pos
        if dy:
            n = max(0, min(len(KB_ROWS) - 1, r + dy))
            if n != r:
                c = min(len(KB_ROWS[n]) - 1, c * len(KB_ROWS[n]) // len(KB_ROWS[r]))
                r = n
        if dx:
            c = (c + dx) % len(KB_ROWS[r])
        self.kb_pos = [r, c]

    def kb_press(self):
        tok = KB_ROWS[self.kb_pos[0]][self.kb_pos[1]]
        if tok == "ESPACIO":
            self.set_filter(self.filter + " ")
        elif tok == "BORRAR":
            self.set_filter(self.filter[:-1])
        elif tok == "LIMPIAR":
            self.set_filter("")
        elif tok == "LISTO":
            self.kb = False
        else:
            self.set_filter(self.filter + tok)

    def draw_kb(self, accent):
        pg, s = self.pg, self.s
        shade = pg.Surface((self.w, self.h), pg.SRCALPHA)
        shade.fill((0, 0, 0, 200))
        self.screen.blit(shade, (0, 0))
        ks, kg = int(74 * s), int(8 * s)
        f_key, f_in = self.font(30, True), self.font(34, True)
        pw = len(KB_ROWS[0]) * (ks + kg) + kg + int(40 * s)
        ph = len(KB_ROWS) * (ks + kg) + int(110 * s)
        px, py = (self.w - pw) // 2, (self.h - ph) // 2
        self.neon_rect((px, py, pw, ph), PANEL, accent)
        cursor = "_" if int(time.time() * 2) % 2 == 0 else " "
        self.screen.blit(f_in.render("BUSCAR: " + self.filter + cursor, True, TEXT), (px + int(24 * s), py + int(20 * s)))
        top = py + int(84 * s)
        for r, row in enumerate(KB_ROWS):
            n = len(row)
            span = pw - int(40 * s)
            kw = ks if n == len(KB_ROWS[0]) else (span - (n + 1) * kg) // n
            x0 = px + int(20 * s) + (span - (n * kw + (n - 1) * kg)) // 2
            for c, tok in enumerate(row):
                on = self.kb_pos == [r, c]
                rect = (x0 + c * (kw + kg), top + r * (ks + kg), kw, ks)
                self.neon_rect(rect, tuple(v // 3 for v in accent) if on else BG, accent if on else PANEL_BORDER)
                img = f_key.render(tok if len(tok) == 1 else tok, True, TEXT if on else MUTED)
                if img.get_width() > kw - 6:
                    img = self.font(20, True).render(tok, True, TEXT if on else MUTED)
                self.screen.blit(img, (rect[0] + (kw - img.get_width()) // 2, rect[1] + (ks - img.get_height()) // 2))

    @property
    def sel(self):
        return self.sels.get(SECTIONS[self.section][0], 0)

    @sel.setter
    def sel(self, v):
        self.sels[SECTIONS[self.section][0]] = v

    def draw_footer(self, margin):
        s = self.s
        key = SECTIONS[self.section][0]
        f_foot = self.font(21)
        if self.kb:
            hints = [("updown", "Fila"), ("leftright", "Tecla"), ("b", "Escribir"), ("x", "Borrar"), ("a", "Cerrar")]
        elif self.typing:
            hints = [("Intro", "Terminar de escribir"), ("Retroceso", "Borrar")]
        elif self.popup:
            hints = [("b", "Cerrar")]
        else:
            names = MASTER_SECTIONS.get(key)
            selecting = self.selecting()
            if key == "torneito":
                label = "Elegir juego" if selecting else "Desplazar"
            elif names:
                label = "Elegir " + names[1] if selecting else "Desplazar"
            else:
                label = "Desplazar"
            hints = [("leftright", "Sección"), ("updown", label)]
            if self.split:
                if key == "torneito":
                    hints.append(("b", "Columna: %s" % ("clasificación" if self.focus == 0 else "juegos")))
                elif names:
                    hints.append(("b", "Cambiar columna (%s)" % (names[0] if self.focus == 0 else "detalle")))
            if key == "torneito":
                hints.append(("y", "Buscar"))
                if self.supers:
                    hints.append(("select", "Ver clasificación"))
            hints += [("a", "Salir"), ("start", "Actualizar")]
        self.draw_hints(hints, margin, self.h - int(44 * s), f_foot)
        st = f_foot.render(self.status, True, MUTED)
        self.screen.blit(st, (self.w - margin - st.get_width(), self.h - int(40 * s)))
        self.draw_scanlines()

    def draw_torneito(self, margin, gap, accent):
        """Izquierda: clasificación general. Derecha: tabla con los 10 primeros de cada juego (como la web)."""
        pg, s = self.pg, self.s
        self.split = True
        sec = self.section
        games = self.supers
        if not games and not (self.clasif and self.clasif["records"]):
            text = "Sin datos en esta sección" if self.updated else self.status
            self.screen.blit(self.font(30).render(text, True, MUTED), (margin, self.top + int(20 * s)))
            self.max_scroll = [0.0, 0.0]
            self.draw_footer(margin)
            return
        avail = self.w - 2 * margin - gap
        f_row = self.font(28, True)
        names = [r.get("usuario", "?") for r in self.clasif["records"]] or ["?"]
        fit_w = max(f_row.size(n)[0] for n in names) + f_row.size("000.000")[0] + int(170 * s)
        lw = max(int(avail * 0.22), min(fit_w, int(avail * 0.30)))
        rw = avail - lw
        xl, xr = margin, margin + lw + gap
        view = self.h - self.top - self.bottom
        clip = pg.Rect(0, self.top, self.w, view)

        self.screen.set_clip(clip)
        h = self.draw_card(xl, self.top - int(self.scroll[sec][0]), lw, self.clasif, accent)
        self.screen.set_clip(None)
        left_max = max(0.0, h - view)

        # buscador y cabecera fija; las filas hacen scroll siguiendo a la selección
        f_head, f_name, f_cell = self.font(20, True), self.font(22, True), self.font(17)
        sh = int(44 * s)
        active_in = self.typing or self.kb
        self.neon_rect((xr, self.top, rw, sh), PANEL, accent if active_in else PANEL_BORDER)
        f_s = self.font(22, True)
        if self.filter or active_in:
            cur = "_" if active_in and int(time.time() * 2) % 2 == 0 else ""
            st = f_s.render("BUSCAR: " + self.filter + cur, True, TEXT)
        else:
            st = f_s.render("Buscar juego…", True, MUTED)
        self.screen.blit(st, (xr + int(14 * s), self.top + (sh - st.get_height()) // 2))
        cnt = f_head.render("%d / %d" % (len(games), len(self.lists.get("torneito", []))), True, MUTED)
        self.screen.blit(cnt, (xr + rw - cnt.get_width() - int(14 * s), self.top + (sh - cnt.get_height()) // 2))
        hy = self.top + sh + int(8 * s)
        th_h, row_h, rgap = int(40 * s), int(72 * s), int(6 * s)
        name_w = int(240 * s)
        pos_w = (rw - name_w) / 10.0
        self.neon_rect((xr, hy, rw, th_h), PANEL, PANEL_BORDER)
        hs = f_head.render("JUEGO", True, MUTED)
        self.screen.blit(hs, (xr + int(14 * s), hy + (th_h - hs.get_height()) // 2))
        for k in range(10):
            hs = f_head.render("%dº" % (k + 1), True, MEDALS[k] if k < 3 else MUTED)
            cx = xr + name_w + k * pos_w
            self.screen.blit(hs, (cx + (pos_w - hs.get_width()) / 2, hy + (th_h - hs.get_height()) // 2))
        body_top = hy + th_h + int(8 * s)
        body_h = self.top + view - body_top
        if not games:
            self.screen.blit(self.font(26).render("Sin resultados", True, MUTED), (xr + int(14 * s), body_top + int(10 * s)))
        total = len(games) * (row_h + rgap)
        self.sel = max(0, min(self.sel, max(0, len(games) - 1)))
        sel_top = self.sel * (row_h + rgap)
        off = self.scroll[sec][1]
        if sel_top < off:
            off = sel_top
        elif sel_top + row_h > off + body_h:
            off = sel_top + row_h - body_h
        right_max = max(0.0, total - body_h)
        off = max(0.0, min(off, right_max))
        self.scroll[sec][1] = off
        self.screen.set_clip(pg.Rect(0, body_top, self.w, body_h))
        for i, g in enumerate(games):
            y = body_top + i * (row_h + rgap) - int(off)
            if y + row_h < body_top or y > body_top + body_h:
                continue
            active = i == self.sel
            fill = tuple(c // 3 for c in accent) if active else PANEL
            self.neon_rect((xr, y, rw, row_h), fill, accent if active else PANEL_BORDER, 3 if self.focus == 1 and active else 2)
            tx = xr + int(12 * s)
            box_w, box_h = int(96 * s), row_h - int(12 * s)
            if g.get("logo"):
                img = self.get_cover(g["logo"], box_w, box_h)
                if img:
                    self.screen.blit(img, (tx + (box_w - img.get_width()) // 2, y + (row_h - img.get_height()) // 2))
            nx = tx + box_w + int(10 * s)
            lines = self.wrap(f_cell, g["nombre"], xr + name_w - nx - int(6 * s))
            ty = y + (row_h - len(lines) * f_cell.get_height()) // 2
            for ln in lines:
                self.screen.blit(f_cell.render(ln, True, TEXT if active else MUTED), (nx, ty))
                ty += f_cell.get_height()
            for k, who in enumerate(g["top"][:10]):
                txt = f_cell.render(self.fit(f_cell, who, int(pos_w - 8 * s)), True, MEDALS[k] if k < 3 else TEXT)
                cx = xr + name_w + k * pos_w
                self.screen.blit(txt, (cx + (pos_w - txt.get_width()) / 2, y + (row_h - txt.get_height()) // 2))
        self.screen.set_clip(None)
        self.max_scroll = [left_max, right_max]
        self.scroll[sec][0] = min(self.scroll[sec][0], left_max)

        for ci, bx, ms, vtop, vh in ((0, xl + lw + gap // 2 - int(3 * s), left_max, self.top, view), (1, self.w - int(12 * s), right_max, body_top, body_h)):
            if ms > 0:
                bar_h = max(int(40 * s), int(vh * vh / (vh + ms)))
                bar_y = vtop + int((vh - bar_h) * self.scroll[sec][ci] / ms)
                pg.draw.rect(self.screen, accent if ci == self.focus else PANEL_BORDER, (bx, bar_y, int(6 * s), bar_h), border_radius=3)

        if self.popup and games:
            self.draw_popup(games[self.sel]["cards"][0], accent)
        if self.kb:
            self.draw_kb(accent)
        self.draw_footer(margin)

    def draw_popup(self, card, accent):
        """Clasificación del juego elegido, centrada sobre el resto de la pantalla."""
        pg, s = self.pg, self.s
        shade = pg.Surface((self.w, self.h), pg.SRCALPHA)
        shade.fill((0, 0, 0, 200))
        self.screen.blit(shade, (0, 0))
        w = min(self.w - int(80 * s), int(1000 * s))
        saved = self.top, self.bottom
        self.top, self.bottom = 0, 0
        h = self.draw_card(0, self.h * 2, w, card, accent)
        x = (self.w - w) // 2
        y = max(int(20 * s), (self.h - h) // 2)
        self.draw_card(x, y, w, card, accent)
        self.top, self.bottom = saved

    def selecting(self):
        key = SECTIONS[self.section][0]
        return not self.popup and LIST_FOCUS.get(key) == self.focus

    def toggle_popup(self):
        if self.popup or (SECTIONS[self.section][0] == "torneito" and self.supers):
            self.popup = not self.popup

    def wrap(self, font, text, maxw, lines=2):
        words, out, cur = text.split(), [], ""
        for w in words:
            test = (cur + " " + w).strip()
            if cur and font.size(test)[0] > maxw:
                out.append(cur)
                cur = w
            else:
                cur = test
        if cur:
            out.append(cur)
        out = out[:lines]
        return [self.fit(font, t, maxw) for t in out]

    def draw_supers(self, margin, gap, accent):
        """Izquierda: lista (supertorneos o retos) con logo. Derecha: detalle del elegido."""
        pg, s = self.pg, self.s
        self.split = True
        sec = self.section
        if not self.supers:
            text = "Sin datos en esta sección" if self.updated else self.status
            self.screen.blit(self.font(30).render(text, True, MUTED), (margin, self.top + int(20 * s)))
            self.max_scroll = [0.0, 0.0]
            self.draw_footer(margin)
            return
        self.sel = max(0, min(self.sel, len(self.supers) - 1))
        avail = self.w - 2 * margin - gap
        lw = int(avail * 0.24)
        rw = avail - lw
        xl, xr = margin, margin + lw + gap
        view = self.h - self.top - self.bottom
        clip = pg.Rect(0, self.top, self.w, view)

        # columna izquierda
        row_h, rgap = int(110 * s), int(12 * s)
        total = len(self.supers) * (row_h + rgap)
        sel_top = self.sel * (row_h + rgap)
        off = self.scroll[sec][0]
        if sel_top < off:
            off = sel_top
        elif sel_top + row_h > off + view:
            off = sel_top + row_h - view
        left_max = max(0.0, total - view)
        off = max(0.0, min(off, left_max))
        self.scroll[sec][0] = off
        f_name = self.font(28, True)
        self.screen.set_clip(clip)
        for i, st in enumerate(self.supers):
            y = self.top + i * (row_h + rgap) - int(off)
            if y + row_h < self.top or y > self.h - self.bottom:
                continue
            active = i == self.sel
            fill = tuple(c // 3 for c in accent) if active else PANEL
            self.neon_rect((xl, y, lw, row_h), fill, accent if active else PANEL_BORDER, 3 if self.focus == 0 and active else 2)
            tx = xl + int(18 * s)
            box_w, box_h = int(110 * s), row_h - int(20 * s)
            if st.get("logo"):
                img = self.get_cover(st["logo"], box_w, box_h)
                if img:
                    self.screen.blit(img, (tx + (box_w - img.get_width()) // 2, y + (row_h - img.get_height()) // 2))
                tx += box_w + int(16 * s)
            lines = self.wrap(f_name, st["nombre"], xl + lw - int(18 * s) - tx)
            ty = y + (row_h - len(lines) * f_name.get_height()) // 2
            for ln in lines:
                self.screen.blit(f_name.render(ln, True, TEXT if active else MUTED), (tx, ty))
                ty += f_name.get_height()
        self.screen.set_clip(None)

        # columna derecha: clasificación general y debajo los juegos, todos a todo el ancho
        cards = self.supers[self.sel]["cards"]
        offr = self.scroll[sec][1]
        self.screen.set_clip(clip)
        hy = 0
        for card in cards:
            hy += self.draw_card(xr, self.top + hy - int(offr), rw, card, accent) + gap
        self.screen.set_clip(None)
        right_max = max(0.0, hy - view)
        self.max_scroll = [left_max, right_max]
        self.scroll[sec][1] = min(self.scroll[sec][1], right_max)

        for ci, bx, ms in ((0, xl + lw + gap // 2 - int(3 * s), left_max), (1, self.w - int(12 * s), right_max)):
            if ms > 0:
                bar_h = max(int(40 * s), int(view * view / (view + ms)))
                bar_y = self.top + int((view - bar_h) * self.scroll[sec][ci] / ms)
                pg.draw.rect(self.screen, accent if ci == self.focus else PANEL_BORDER, (bx, bar_y, int(6 * s), bar_h), border_radius=3)
        self.draw_footer(margin)

    def move_sel(self, d):
        if self.supers:
            n = max(0, min(len(self.supers) - 1, self.sel + d))
            if n != self.sel:
                self.sel = n
                if SECTIONS[self.section][0] in MASTER_SECTIONS:
                    self.scroll[self.section][1] = 0.0

    def toggle_focus(self):
        if self.split and not self.popup:
            self.focus = 1 - self.focus

    def change_section(self, d):
        if self.popup:
            return
        self.section = (self.section + d) % len(SECTIONS)
        self.focus = LIST_FOCUS.get(SECTIONS[self.section][0], 0)


def main():
    args = sys.argv[1:]
    shot = args[args.index("--shot") + 1] if "--shot" in args else None
    size = None
    if "--size" in args:
        w, h = args[args.index("--size") + 1].split("x")
        size = (int(w), int(h))
    section_arg = int(args[args.index("--section") + 1]) if "--section" in args else 0

    import pygame

    pygame.init()
    pygame.font.init()
    pygame.joystick.init()
    if shot:
        screen = pygame.Surface(size or (1920, 1080))
    else:
        pygame.mouse.set_visible(False)
        screen = pygame.display.set_mode(size or (0, 0), 0 if size else pygame.FULLSCREEN)
    if not shot:
        pygame.display.set_caption("Retroal Récords")

    pads = []
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        pads.append(j)

    app = App(pygame, screen)
    app.section = section_arg
    app.focus = LIST_FOCUS.get(SECTIONS[app.section][0], 0)
    cached, ts = load_cache()
    if cached is not None:
        app.set_data(cached, ts, offline=True)
    app.start_fetch()

    if shot:
        deadline = time.time() + 15
        while app.fetching and time.time() < deadline:
            time.sleep(0.1)
        app.poll_fetch()
        while app.cover_busy and time.time() < deadline + 30:
            time.sleep(0.1)
        app.draw()
        for ci in (0, 1):
            app.scroll[app.section][ci] = min(app.max_scroll[ci], float(os.environ.get("SHOT_SCROLL", 0)))
        app.draw()
        pygame.image.save(screen, shot)
        return

    clock = pygame.time.Clock()
    running = True
    last_axis_nav = 0.0
    last_axis_sel = 0.0
    while running:
        dt = clock.tick(30) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif app.typing and e.type == pygame.KEYDOWN:
                app.typing_key(e)
            elif app.kb:
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_LEFT:
                        app.kb_move(-1, 0)
                    elif e.key == pygame.K_RIGHT:
                        app.kb_move(1, 0)
                    elif e.key == pygame.K_UP:
                        app.kb_move(0, -1)
                    elif e.key == pygame.K_DOWN:
                        app.kb_move(0, 1)
                    elif e.key in (pygame.K_RETURN, pygame.K_SPACE):
                        app.kb_press()
                    elif e.key == pygame.K_BACKSPACE:
                        app.set_filter(app.filter[:-1])
                    elif e.key == pygame.K_ESCAPE:
                        app.kb = False
                elif e.type == pygame.JOYHATMOTION:
                    app.kb_move(e.value[0], -e.value[1])
                elif e.type == pygame.JOYBUTTONDOWN:
                    if e.button == 0:
                        app.kb_press()
                    elif e.button == 2:
                        app.set_filter(app.filter[:-1])
                    elif e.button in (1, 3):
                        app.kb = False
            elif e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_q):
                    if app.popup:
                        app.popup = False
                    else:
                        running = False
                elif e.key == pygame.K_SLASH:
                    app.start_typing()
                elif e.key == pygame.K_y:
                    app.open_kb()
                elif e.key == pygame.K_LEFT:
                    app.change_section(-1)
                elif e.key == pygame.K_RIGHT:
                    app.change_section(1)
                elif e.key == pygame.K_TAB:
                    app.toggle_focus()
                elif e.key in (pygame.K_x, pygame.K_SPACE):
                    app.toggle_popup()
                elif e.key in (pygame.K_UP, pygame.K_DOWN) and app.selecting():
                    app.move_sel(1 if e.key == pygame.K_DOWN else -1)
                elif e.key in (pygame.K_F5, pygame.K_RETURN):
                    app.start_fetch()
            elif e.type == pygame.JOYHATMOTION:
                if e.value[0]:
                    app.change_section(e.value[0])
                elif e.value[1] and app.selecting():
                    app.move_sel(-e.value[1])
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button == 1:
                    if app.popup:
                        app.popup = False
                    else:
                        running = False
                elif e.button in (4, 9):
                    app.change_section(-1)
                elif e.button in (5, 10):
                    app.change_section(1)
                elif e.button == 0:
                    if app.popup:
                        app.popup = False
                    else:
                        app.toggle_focus()
                elif e.button == 3:
                    app.open_kb()
                elif e.button in (6, 8):
                    app.toggle_popup()
                elif e.button == 7:
                    app.start_fetch()

        if app.kb or app.typing:
            for j in pads:
                if j.get_numaxes() >= 2 and app.kb and time.time() - last_axis_sel > 0.2:
                    ax, ay = j.get_axis(0), j.get_axis(1)
                    if abs(ax) > 0.5 or abs(ay) > 0.5:
                        app.kb_move(int(ax > 0.5) - int(ax < -0.5), int(ay > 0.5) - int(ay < -0.5))
                        last_axis_sel = time.time()
            app.poll_fetch()
            app.draw()
            pygame.display.flip()
            continue

        keys = pygame.key.get_pressed()
        in_list = app.selecting()
        vy = (keys[pygame.K_DOWN] - keys[pygame.K_UP]) + (keys[pygame.K_PAGEDOWN] - keys[pygame.K_PAGEUP]) * 3
        for j in pads:
            if not in_list and j.get_numhats():
                vy -= j.get_hat(0)[1]
            if j.get_numaxes() >= 2:
                ay = j.get_axis(1)
                if abs(ay) > 0.3:
                    if in_list:
                        if time.time() - last_axis_sel > 0.25:
                            app.move_sel(1 if ay > 0 else -1)
                            last_axis_sel = time.time()
                    else:
                        vy += ay * 1.5
                ax = j.get_axis(0)
                now = time.time()
                if abs(ax) > 0.7 and now - last_axis_nav > 0.35:
                    app.change_section(1 if ax > 0 else -1)
                    last_axis_nav = now
        if in_list or app.popup:
            vy = 0
        if vy:
            sc = app.scroll[app.section]
            f = app.focus
            sc[f] = max(0.0, min(app.max_scroll[f], sc[f] + vy * 900 * app.s * dt))

        app.poll_fetch()
        app.draw()
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()

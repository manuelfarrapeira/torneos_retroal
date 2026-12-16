#!/usr/bin/env python3
"""Popup de avisos nuevos de Arcades Retroal para Batocera (se lanza desde el servicio retroal_avisos al arrancar).

Consulta la API de avisos, y si hay avisos vigentes que aún no se han mostrado, los lista en un popup
con un botón para cerrar y otro para abrir el port "- AVISOS -". Los ids mostrados se guardan en
avisos_vistos.json para no volver a mostrarlos en el siguiente arranque.
Uso: aviso_popup.py [--forzar]   (--forzar ignora los avisos ya vistos, solo para pruebas)
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

API_URL = os.environ.get("RETROAL_AVISOS_API", "https://codefm.synology.me/administrador_batocera/api/avisos.php")
APP_DIR = os.environ.get("RETROAL_AVISOS_DIR", "/userdata/system/retroal-avisos")
VISTOS_FILE = os.path.join(APP_DIR, "avisos_vistos.json")
PORT_SH = "/userdata/roms/ayuda/- AVISOS - .sh"
ES_API = "http://127.0.0.1:1234"
MAX_LINEAS = 6
TIMEOUT_POPUP = 15
LOG = "/tmp/avisos-popup.log"


def log(*a):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a) + "\n")
    except OSError:
        pass


def es_arrancado():
    try:
        urllib.request.urlopen(ES_API + "/caps", timeout=3).read()
        return True
    except Exception:
        return False


def esperar_es(max_seg=240):
    fin = time.time() + max_seg
    while time.time() < fin:
        if es_arrancado():
            time.sleep(4)  # deja que EmulationStation termine de pintar la pantalla
            return True
        time.sleep(3)
    return False


def obtener_avisos(intentos=12, espera=10):
    # En el arranque la red puede tardar en estar disponible
    for i in range(intentos):
        try:
            req = urllib.request.Request(API_URL, headers={"User-Agent": "retroal-avisos-popup"})
            with urllib.request.urlopen(req, timeout=10) as r:
                datos = json.loads(r.read().decode("utf-8"))
            if isinstance(datos, list):
                return datos
        except Exception as e:
            log("API sin respuesta (intento %d): %s" % (i + 1, e))
        time.sleep(espera)
    return None


def cargar_vistos():
    try:
        with open(VISTOS_FILE, encoding="utf-8") as f:
            return set(int(x) for x in json.load(f))
    except Exception:
        return set()


def guardar_vistos(ids):
    os.makedirs(APP_DIR, exist_ok=True)
    tmp = VISTOS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sorted(ids), f)
    os.replace(tmp, VISTOS_FILE)


def abrir_avisos():
    """Lanza el port - AVISOS - a través de EmulationStation (o directamente si falla)."""
    try:
        req = urllib.request.Request(ES_API + "/launch", data=PORT_SH.encode("utf-8"), method="POST")
        urllib.request.urlopen(req, timeout=10).read()
        log("Lanzado con la API de ES")
        return
    except Exception as e:
        log("Fallo /launch:", e)
    try:
        subprocess.Popen(["bash", PORT_SH], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        log("Fallo al lanzar el port:", e)


def mostrar_popup(titulos):
    """Muestra el aviso unos segundos, sin interacción."""
    os.environ["SDL_VIDEODRIVER"] = "x11"
    os.environ.setdefault("DISPLAY", ":0")
    import pygame
    pygame.init()
    info = pygame.display.Info()
    sw, sh = info.current_w, info.current_h

    s = max(0.8, min(sw / 1280.0, sh / 800.0))

    def fuente(n, bold=True):
        return pygame.font.SysFont("dejavusans", max(10, int(n * s)), bold=bold)

    f_tit, f_lin, f_btn = fuente(24), fuente(22), fuente(20)

    PANEL = (20, 8, 48)
    CYAN, MAGENTA, YELLOW, TXT = (0, 240, 255), (255, 40, 200), (255, 230, 0), (240, 240, 255)

    lineas = titulos[:MAX_LINEAS]
    extra = len(titulos) - len(lineas)
    w = int(min(sw - 40, 900 * s))
    pad = int(28 * s)
    alto_lin = int(36 * s)
    n_lin = len(lineas) + (1 if extra > 0 else 0)
    h = pad + int(40 * s) + n_lin * alto_lin + int(30 * s) + pad
    # La propia ventana es el panel, situada arriba a la izquierda; el resto de la pantalla no se toca
    os.environ["SDL_VIDEO_WINDOW_POS"] = "0,0"
    scr = pygame.display.set_mode((w, h), pygame.NOFRAME)
    pygame.display.set_caption("Retroal avisos")
    ox, oy = 0, 0

    def recortar(f, texto, ancho):
        if f.size(texto)[0] <= ancho:
            return texto
        while texto and f.size(texto + "…")[0] > ancho:
            texto = texto[:-1]
        return texto + "…"

    titulo = ("NUEVO AVISO" if len(titulos) == 1 else "NUEVOS AVISOS (%d)" % len(titulos)) + " - Acude a ayuda / avisos para verlo"
    t0 = time.time()
    reloj = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return False
        restante = TIMEOUT_POPUP - (time.time() - t0)
        if restante <= 0:
            return

        scr.fill(PANEL)
        pygame.draw.rect(scr, PANEL, (ox, oy, w, h))
        pygame.draw.rect(scr, MAGENTA, (ox, oy, w, h), 4)
        pygame.draw.rect(scr, CYAN, (ox + 8, oy + 8, w - 16, h - 16), 2)
        scr.blit(f_tit.render(recortar(f_tit, titulo, w - 2 * pad), True, MAGENTA), (ox + pad, oy + pad))
        y = oy + pad + int(48 * s)
        for t in lineas:
            scr.blit(f_lin.render("• " + recortar(f_lin, t, w - 2 * pad - int(24 * s)), True, YELLOW), (ox + pad, y))
            y += alto_lin
        if extra > 0:
            scr.blit(f_lin.render("… y %d más" % extra, True, TXT), (ox + pad, y))

        pygame.draw.rect(scr, CYAN, (ox + pad, oy + h - int(16 * s), int((w - 2 * pad) * restante / TIMEOUT_POPUP), int(5 * s)))
        pygame.display.flip()
        reloj.tick(30)


def main():
    forzar = "--forzar" in sys.argv
    log("Inicio", "(forzar)" if forzar else "")
    if not esperar_es():
        log("EmulationStation no arrancó; se cancela")
        return
    avisos = obtener_avisos()
    if avisos is None:
        log("No se pudo consultar la API; no se muestra nada")
        return
    vistos = set() if forzar else cargar_vistos()
    nuevos = [a for a in avisos if isinstance(a, dict) and a.get("vigente") is True
              and isinstance(a.get("id"), int) and a["id"] not in vistos]
    log("Avisos: %d, nuevos vigentes: %d" % (len(avisos), len(nuevos)))
    if not nuevos:
        return
    # Se registran antes de mostrar: si el popup falla o se cierra, no se repite en el siguiente arranque
    guardar_vistos(cargar_vistos() | {a["id"] for a in nuevos})
    try:
        mostrar_popup([str(a.get("titulo", "")).strip() or "(sin título)" for a in nuevos])
    except Exception as e:
        log("Error en el popup:", e)
        return
    try:
        import pygame
        pygame.quit()
    except Exception:
        pass


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Popup de avisos nuevos de Arcades Retroal para Batocera (se lanza desde el servicio retroal_avisos al arrancar).

Consulta la API de avisos, y si hay avisos vigentes que aún no se han mostrado, los lista en un popup
con un botón para cerrar y otro para abrir el port "Avisos". Los ids mostrados se guardan en
avisos_vistos.json para no volver a mostrarlos en el siguiente arranque.
Uso: aviso_popup.py [--forzar]   (--forzar ignora los avisos ya vistos, solo para pruebas)
"""
import json
import fcntl
import os
import re
import struct
import subprocess
import sys
import time
import urllib.request

API_URL = os.environ.get("RETROAL_AVISOS_API", "https://toolbox.retroal.com/api/avisos.php")
APP_DIR = os.environ.get("RETROAL_AVISOS_DIR", "/userdata/system/retroal-avisos")
VISTOS_FILE = os.path.join(APP_DIR, "avisos_vistos.json")
PORT_SH = "/userdata/roms/ayuda/Avisos.sh"
ES_API = "http://127.0.0.1:1234"
MAX_LINEAS = 6
BOTONES_HOTKEY = (6, 8)  # select/back y guide (hotkey de Batocera); los números reales se registran en el log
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


def version_batocera():
    """Versión mayor de Batocera (p. ej. 43) o None si no se puede determinar."""
    try:
        with open("/usr/share/batocera/batocera.version", encoding="utf-8") as f:
            m = re.match(r"\s*(\d+)", f.read())
        return int(m.group(1)) if m else None
    except OSError:
        return None


def obtener_avisos(intentos=12, espera=10):
    v = version_batocera()
    url = API_URL + ("?batocera=%d" % v if v is not None else "")
    # En el arranque la red puede tardar en estar disponible
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "retroal-avisos-popup"})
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
    """Lanza el port Avisos a través de EmulationStation (o directamente si falla)."""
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


class Mandos:
    """Captura en exclusiva (EVIOCGRAB) los mandos mientras el popup está abierto, para que la pulsación del
    hotkey la reciba solo el popup y no EmulationStation (que abriría su menú)."""
    EVIOCGRAB = 0x40044590
    FMT = "llHHi"

    def __init__(self):
        self.fds = {}  # fd -> código de la tecla hotkey de ese dispositivo
        for nombre in sorted(os.listdir("/dev/input")):
            if not nombre.startswith("event"):
                continue
            try:
                fd = os.open("/dev/input/" + nombre, os.O_RDWR | os.O_NONBLOCK)
            except OSError:
                continue
            try:
                buf = bytearray(96)
                fcntl.ioctl(fd, 0x80000000 | (96 << 16) | (0x45 << 8) | (0x20 + 1), buf)  # EVIOCGBIT(EV_KEY)
                codigos = [i for i in range(768) if buf[i // 8] >> (i % 8) & 1]
                botones = [c for c in codigos if c >= 0x100]
                es_mando = any(0x120 <= c <= 0x13f for c in codigos) and 0x110 not in codigos
                if not es_mando:
                    os.close(fd)
                    continue
                fcntl.ioctl(fd, self.EVIOCGRAB, 1)
                self.fds[fd] = (botones[6] if len(botones) > 6 else 0x13a, botones[7] if len(botones) > 7 else 0x13b)
                log("Mando capturado:", nombre, "hotkey/start=códigos", self.fds[fd])
            except OSError as e:
                log("No se pudo capturar", nombre, e)
                os.close(fd)

    def accion_pulsada(self):
        """Devuelve "cerrar" (hotkey), "abrir" (start) o None."""
        accion = None
        for fd, (hotkey, start) in self.fds.items():
            while True:
                try:
                    datos = os.read(fd, 24 * 32)
                except OSError:
                    break
                if not datos:
                    break
                for i in range(0, len(datos) - 23, 24):
                    _, _, tipo, codigo, valor = struct.unpack(self.FMT, datos[i:i + 24])
                    if tipo == 1 and valor == 1:
                        log("Botón de mando, código:", codigo)
                        if codigo in (start, 0x13b):
                            accion = "abrir"
                        elif codigo in (hotkey, 0x13a, 0x13c) and accion is None:
                            accion = "cerrar"
        return accion

    def soltar(self):
        for fd in self.fds:
            try:
                fcntl.ioctl(fd, self.EVIOCGRAB, 0)
            except OSError:
                pass
            os.close(fd)
        self.fds = {}


def mostrar_popup(titulos):
    mandos = Mandos()
    try:
        return _mostrar_popup(titulos, mandos)
    finally:
        mandos.soltar()


def _mostrar_popup(titulos, mandos):
    """Muestra el aviso hasta que se pulse la tecla hotkey."""
    os.environ["SDL_VIDEODRIVER"] = "x11"
    os.environ.setdefault("DISPLAY", ":0")
    os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
    import pygame
    pygame.init()
    pygame.joystick.init()
    pads = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
    for pad in pads:
        pad.init()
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
    h = pad + int(48 * s) + n_lin * alto_lin + int(28 * s) + int(34 * s) + pad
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
    icono_hotkey = icono_start = None
    try:
        dir_iconos = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iconos")
        cargar = lambda n: pygame.transform.smoothscale(
            pygame.image.load(os.path.join(dir_iconos, n)).convert_alpha(), (int(34 * s), int(34 * s)))
        icono_hotkey, icono_start = cargar("select.png"), cargar("start.png")
    except Exception as e:
        log("Sin iconos de la leyenda:", e)
    reloj = pygame.time.Clock()
    t0 = time.time()
    while time.time() - t0 < 600:  # tope de seguridad: libera los mandos aunque no se pulse nada
        accion = mandos.accion_pulsada()
        if accion:
            return accion
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "cerrar"
            if e.type == pygame.JOYBUTTONDOWN:
                log("Botón pulsado:", e.button)
                if e.button == 7:
                    return "abrir"
                if e.button in BOTONES_HOTKEY:
                    return "cerrar"
            elif e.type == pygame.KEYDOWN:
                log("Tecla pulsada:", e.key)
                if e.key == pygame.K_RETURN:
                    return "abrir"
                if e.key in (pygame.K_ESCAPE, pygame.K_RSHIFT):
                    return "cerrar"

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

        tam = int(34 * s)
        ty = oy + h - pad - tam
        x = ox + pad
        for icono, texto, alt in ((icono_hotkey, "cerrar", "HOTKEY"), (icono_start, "abrir avisos", "START")):
            if icono:
                scr.blit(icono, (x, ty))
                x += tam + int(10 * s)
                etiqueta = texto
            else:
                etiqueta = alt + " " + texto
            img = f_btn.render(etiqueta, True, CYAN)
            scr.blit(img, (x, ty + (tam - img.get_height()) // 2))
            x += img.get_width() + int(40 * s)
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
        accion = mostrar_popup([str(a.get("titulo", "")).strip() or "(sin título)" for a in nuevos])
    except Exception as e:
        log("Error en el popup:", e)
        return
    try:
        import pygame
        pygame.quit()
    except Exception:
        pass
    if accion == "abrir":
        log("START: se abre el port Avisos")
        abrir_avisos()


if __name__ == "__main__":
    main()

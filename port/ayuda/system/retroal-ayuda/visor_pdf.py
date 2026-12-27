#!/usr/bin/env python3
"""Visor de PDF sencillo para el sistema "Ayuda" de Batocera (pdftoppm + pygame, manejable con mando).

Uso: visor_pdf.py fichero.pdf
Mando/teclado: izq/der o arriba/abajo = página anterior/siguiente, A = siguiente,
L/R = 10 páginas, B / Esc = salir.
"""
import glob
import hashlib
import os
import re
import subprocess
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "x11")
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
import pygame

DPI = 110


def paginas(carpeta):
    def num(ruta):
        m = re.search(r"-(\d+)\.jpg$", ruta)
        return int(m.group(1)) if m else 0
    return sorted(glob.glob(os.path.join(carpeta, "pag-*.jpg")), key=num)


def main():
    pdf = sys.argv[1]
    clave = hashlib.md5(("%s|%s" % (pdf, os.path.getmtime(pdf))).encode()).hexdigest()[:12]
    carpeta = "/tmp/retroal-pdf-" + clave
    proc = None
    if not os.path.exists(os.path.join(carpeta, "listo")):
        os.makedirs(carpeta, exist_ok=True)
        for f in glob.glob(os.path.join(carpeta, "pag-*.jpg")):
            os.remove(f)
        proc = subprocess.Popen(["pdftoppm", "-jpeg", "-r", str(DPI), pdf, os.path.join(carpeta, "pag")],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    pygame.init()
    pygame.joystick.init()
    pads = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
    for pad in pads:
        pad.init()
    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.mouse.set_visible(False)
    w, h = screen.get_size()
    fuente = pygame.font.Font(None, max(24, h // 28))
    lista, idx, cache = [], 0, {}
    clock = pygame.time.Clock()
    last_axis = 0.0
    running = True

    def mover(d):
        nonlocal idx
        if lista:
            idx = max(0, min(len(lista) - 1, idx + d))

    while running:
        clock.tick(30)
        if proc is not None and proc.poll() is not None:
            open(os.path.join(carpeta, "listo"), "w").close()
            proc = None
        lista = paginas(carpeta)
        # La última página puede estar aún escribiéndose mientras pdftoppm sigue
        if proc is not None and lista:
            lista = lista[:-1] or lista
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif e.key in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_SPACE, pygame.K_RETURN, pygame.K_PAGEDOWN):
                    mover(1)
                elif e.key in (pygame.K_LEFT, pygame.K_UP, pygame.K_PAGEUP):
                    mover(-1)
            elif e.type == pygame.JOYHATMOTION:
                if e.value != (0, 0):
                    mover(1 if e.value[0] > 0 or e.value[1] < 0 else -1)
            elif e.type == pygame.JOYBUTTONDOWN:
                if e.button == 1:
                    running = False
                elif e.button == 0:
                    mover(1)
                elif e.button == 4:
                    mover(-10)
                elif e.button == 5:
                    mover(10)
            elif e.type == pygame.JOYAXISMOTION:
                now = time.time()
                if abs(e.value) > 0.7 and now - last_axis > 0.25 and e.axis in (0, 1):
                    last_axis = now
                    mover(1 if e.value > 0 else -1)
            elif e.type == pygame.MOUSEBUTTONDOWN:
                mover(1 if e.button in (1, 5) else -1)

        screen.fill((0, 0, 0))
        if not lista:
            txt = fuente.render("Cargando...", True, (255, 255, 255))
            screen.blit(txt, txt.get_rect(center=(w // 2, h // 2)))
        else:
            ruta = lista[idx]
            if ruta not in cache:
                cache.clear()
                img = pygame.image.load(ruta).convert()
                iw, ih = img.get_size()
                esc = min(w / iw, h / ih)
                cache[ruta] = pygame.transform.smoothscale(img, (int(iw * esc), int(ih * esc)))
            img = cache[ruta]
            screen.blit(img, img.get_rect(center=(w // 2, h // 2)))
            total = "%d%s" % (len(lista), "+" if proc is not None else "")
            txt = fuente.render("%d / %s" % (idx + 1, total), True, (255, 255, 0), (0, 0, 0))
            screen.blit(txt, (w - txt.get_width() - 12, h - txt.get_height() - 8))
        pygame.display.flip()
    pygame.quit()
    if proc is not None:
        proc.terminate()


if __name__ == "__main__":
    main()

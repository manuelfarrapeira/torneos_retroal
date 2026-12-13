#!/usr/bin/env python3
"""Activa evmapy (mando -> ratón/teclado) para "- WEB TORNEOS -".

El sistema "Scripts" de EmulationStation lanza los .sh con xterm, sin pasar por emulatorlauncher,
así que Batocera no arranca evmapy y el fichero "- WEB TORNEOS - .sh.keys" se ignora. Este script
hace lo mismo que emulatorlauncher: genera la configuración de cada mando, arranca evmapy y se
queda esperando; al recibir SIGTERM (cuando se cierra Firefox) lo para.
"""
import os
import signal
import sys
import time
from argparse import Namespace
from pathlib import Path

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import evdev
import pygame
from configgen.controller import Controller
from configgen.utils.evmapy import evmapy

ROM = Path(sys.argv[1])
MAX_PLAYERS = 8


def device_path(index):
    # /dev/input/jsN -> eventM del mismo mando (hay mandos con el mismo nombre)
    for ev in sorted(Path(f"/sys/class/input/js{index}/device").glob("event*")):
        return f"/dev/input/{ev.name}"
    return ""

def build_args():
    pygame.joystick.init()
    args = Namespace()
    for n in range(1, MAX_PLAYERS + 1):
        for attr in ("index", "guid", "name", "devicepath", "nbbuttons", "nbhats", "nbaxes"):
            setattr(args, f"p{n}{attr}", None)
    for i in range(min(pygame.joystick.get_count(), MAX_PLAYERS)):
        j = pygame.joystick.Joystick(i)
        n = i + 1
        name = j.get_name()
        setattr(args, f"p{n}index", i)
        setattr(args, f"p{n}guid", j.get_guid())
        setattr(args, f"p{n}name", name)
        setattr(args, f"p{n}devicepath", device_path(i))
        setattr(args, f"p{n}nbbuttons", j.get_numbuttons())
        setattr(args, f"p{n}nbhats", j.get_numhats())
        setattr(args, f"p{n}nbaxes", j.get_numaxes())
    return args


def main():
    controllers = Controller.load_for_players(MAX_PLAYERS, build_args())
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    signal.signal(signal.SIGINT, lambda *_: stop.append(1))
    with evmapy("ports", "sh", "sh", ROM, controllers, []):
        print("evmapy activo para %d mando(s)" % len(controllers), flush=True)
        while not stop:
            time.sleep(0.5)


if __name__ == "__main__":
    main()

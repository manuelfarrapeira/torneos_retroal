#!/usr/bin/env python3
import os
import json
import shutil
import subprocess
import time
import traceback
from datetime import datetime
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib

try:
    # En Batocera el driver "dummy" no existe y pygame se quedaba sin eventos
    os.environ["SDL_VIDEODRIVER"] = "x11"
    os.environ.setdefault("DISPLAY", ":0")
    os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
    import pygame
    PYGAME_OK = True
except Exception:
    PYGAME_OK = False

VERSION = "v15"
ICONOS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iconos")
LOG_FILE = "/userdata/system/logs/perfiles.log"
ROMS_DIR = os.path.realpath("/userdata/roms")
BASE = "/userdata/perfiles"
IMAGENES_PERFIL_DIR = os.path.join(BASE, "imagenes", "perfil")
IMAGENES_FONDO_DIR = os.path.join(BASE, "imagenes", "fondo")
ACTIVO_FILE = os.path.join(BASE, "activo.txt")
CONFIG_FILE = os.path.join(BASE, "perfiles.json")

THEMES_ROOT_DIR = "/userdata/themes"
ES_SETTINGS_FILE = "/userdata/system/configs/emulationstation/es_settings.cfg"

TAGS_PERSONALES = {"favorite", "playcount", "lastplayed", "gametime", "kidgame", "hidden"}
EXTENSIONES_IGNORADAS = {".xml", ".txt", ".sh", ".keys", ".png", ".jpg", ".jpeg", ".mp4", ".pdf", ".srm", ".state"}
EXTENSIONES_IMAGEN = {".png", ".jpg", ".jpeg", ".webp"}


def log(mensaje, nivel="INFO"):
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    linea = f"[{fecha}] [{VERSION}] {nivel}: {mensaje}"
    print(linea, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(linea + "\n")
        f.flush()


def detener_emulationstation():
    subprocess.run(["killall", "-TERM", "emulationstation"], stderr=subprocess.DEVNULL)
    for _ in range(25):
        res = subprocess.run(["pgrep", "-x", "emulationstation"], stdout=subprocess.DEVNULL)
        if res.returncode != 0:
            return
        time.sleep(0.3)
    subprocess.run(["killall", "-9", "emulationstation"], stderr=subprocess.DEVNULL)
    time.sleep(0.5)


COPIAS_ES_SETTINGS_DIR = os.path.join(os.path.dirname(ES_SETTINGS_FILE), "copias_es_settings")
MAX_COPIAS_ES_SETTINGS = 5


def copiar_es_settings():
    """Copia es_settings.cfg a copias_es_settings/ conservando solo las últimas 5 (borra la más antigua)."""
    os.makedirs(COPIAS_ES_SETTINGS_DIR, exist_ok=True)
    copias = sorted(f for f in os.listdir(COPIAS_ES_SETTINGS_DIR) if f.startswith("es_settings.cfg.bak-"))
    for vieja in copias[:max(0, len(copias) - (MAX_COPIAS_ES_SETTINGS - 1))]:
        os.remove(os.path.join(COPIAS_ES_SETTINGS_DIR, vieja))
    shutil.copy2(ES_SETTINGS_FILE, os.path.join(COPIAS_ES_SETTINGS_DIR, "es_settings.cfg.bak-" + time.strftime("%Y%m%d%H%M%S")))


def activar_nick_personalizado():
    """Marca en es_settings.cfg la opción del tema 'Tu apodo: Personalizado' para que se muestre el perfil.
    Debe llamarse con EmulationStation parado: al cerrarse reescribe el fichero y pisaría el cambio."""
    try:
        arbol = ET.parse(ES_SETTINGS_FILE)
        raiz = arbol.getroot()
        nodo = next((n for n in raiz.findall("string") if n.get("name") == "subset.user-username"), None)
        if nodo is None:
            nodo = ET.SubElement(raiz, "string", name="subset.user-username", value="custom")
        elif nodo.get("value") == "custom":
            return
        nodo.set("value", "custom")
        copiar_es_settings()
        ET.indent(arbol, space="\t")
        arbol.write(ES_SETTINGS_FILE, encoding="utf-8", xml_declaration=True)
        log("Opción del tema 'user-username' puesta en 'custom' en es_settings.cfg")
    except Exception as e:
        log(f"No se pudo activar el apodo personalizado del tema: {e}", "WARN")


AJUSTES_ES_POR_PERFIL = ("CollectionSystemsAuto", "CollectionSystemsCustom", "HiddenSystems")


def cambiar_ajustes_es_de_perfil(actual, nuevo):
    """Guarda las colecciones activas y los sistemas ocultos del perfil que sale y carga los del que entra.
    Si el perfil entrante aún no tiene ajustes guardados, conserva los actuales.
    Debe llamarse con EmulationStation parado."""
    try:
        arbol = ET.parse(ES_SETTINGS_FILE)
        raiz = arbol.getroot()
        nodos = {n.get("name"): n for n in raiz.findall("string") if n.get("name") in AJUSTES_ES_POR_PERFIL}

        os.makedirs(os.path.join(BASE, actual), exist_ok=True)
        with open(os.path.join(BASE, actual, "es_ajustes.json"), "w", encoding="utf-8") as f:
            json.dump({k: nodos[k].get("value", "") if k in nodos else "" for k in AJUSTES_ES_POR_PERFIL}, f, indent=2)

        ruta_nuevo = os.path.join(BASE, nuevo, "es_ajustes.json")
        if not os.path.exists(ruta_nuevo):
            log(f"Perfil '{nuevo}' sin ajustes de ES guardados: hereda los actuales")
            return
        with open(ruta_nuevo, "r", encoding="utf-8") as f:
            guardados = json.load(f)

        for clave in AJUSTES_ES_POR_PERFIL:
            if clave not in guardados:
                continue
            nodo = nodos.get(clave)
            if nodo is None:
                nodo = ET.SubElement(raiz, "string", name=clave, value="")
            nodo.set("value", guardados[clave])
        copiar_es_settings()
        ET.indent(arbol, space="\t")
        arbol.write(ES_SETTINGS_FILE, encoding="utf-8", xml_declaration=True)
        log(f"Colecciones activas y sistemas ocultos cargados para '{nuevo}'")
    except Exception as e:
        log(f"No se pudieron cambiar los ajustes de ES por perfil: {e}", "WARN")


def tema_activo_dir():
    """Carpeta del tema activo de ES si está en /userdata/themes y usa la estructura de 00-RETROAL-THEME
    (art/logos y system/infos); si no, None."""
    try:
        raiz = ET.parse(ES_SETTINGS_FILE).getroot()
        nodo = next((n for n in raiz.findall("string") if n.get("name") == "ThemeSet"), None)
        nombre = nodo.get("value") if nodo is not None else ""
    except Exception:
        return None
    carpeta = os.path.join(THEMES_ROOT_DIR, nombre) if nombre else ""
    if carpeta and os.path.isdir(os.path.join(carpeta, "art", "logos")) and os.path.isdir(os.path.join(carpeta, "system", "infos")):
        return carpeta
    log(f"El tema activo '{nombre}' no usa la estructura de 00-RETROAL-THEME: no se actualiza el apodo/logo del perfil", "WARN")
    return None


def actualizar_tema_animatics(nombre_perfil, ruta_avatar=None):
    """Actualiza your-nickname.xml y your-logo.png en el tema activo (si tiene la estructura de 00-RETROAL-THEME) y en /userdata/themes/."""
    tema = tema_activo_dir()
    if tema is None:
        return
    destinos = [tema, THEMES_ROOT_DIR]

    xml_nickname = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<theme>\n'
        '    <formatVersion>7</formatVersion>\n'
        '    <variables>\n'
        f'        <custom.nick>{xml_escape(nombre_perfil)}</custom.nick>\n'
        '    </variables>\n'
        '</theme>\n'
    )

    for carpeta in destinos:
        if not os.path.isdir(carpeta):
            try:
                os.makedirs(carpeta, exist_ok=True)
            except Exception as e:
                log(f"No se pudo crear directorio de tema {carpeta}: {e}", "WARN")
                continue

        # 1. Actualizar your-nickname.xml
        nickname_xml_path = os.path.join(carpeta, "your-nickname.xml")
        try:
            with open(nickname_xml_path, "w", encoding="utf-8") as f:
                f.write(xml_nickname)
            log(f"Actualizado {nickname_xml_path} con perfil '{nombre_perfil}'")
        except Exception as e:
            log(f"Error escribiendo {nickname_xml_path}: {e}", "WARN")

        # 2. Convertir y guardar avatar como your-logo.png
        if ruta_avatar and os.path.exists(ruta_avatar):
            logo_png_path = os.path.join(carpeta, "your-logo.png")
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file(ruta_avatar)
                pb.savev(logo_png_path, "png", [], [])
                log(f"Avatar convertido y guardado en {logo_png_path} desde {ruta_avatar}")
            except Exception as e:
                log(f"Error convirtiendo avatar con GdkPixbuf a {logo_png_path}, intentando copia directa: {e}", "WARN")
                try:
                    shutil.copy2(ruta_avatar, logo_png_path)
                except Exception as e2:
                    log(f"Error copiando avatar a {logo_png_path}: {e2}", "WARN")


def asegurar_carpetas_e_imagenes():
    os.makedirs(IMAGENES_PERFIL_DIR, exist_ok=True)
    os.makedirs(IMAGENES_FONDO_DIR, exist_ok=True)

    # Avatares que se distribuyen junto al script (carpeta "avatares")
    carpeta_avatares = os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatares")
    if os.path.isdir(carpeta_avatares):
        for f in sorted(os.listdir(carpeta_avatares)):
            destino = os.path.join(IMAGENES_PERFIL_DIR, f)
            if os.path.splitext(f)[1].lower() in EXTENSIONES_IMAGEN and not os.path.exists(destino):
                try:
                    shutil.copy2(os.path.join(carpeta_avatares, f), destino)
                except Exception as e:
                    log(f"No se pudo copiar avatar {f}: {e}", "WARN")

    existentes = [f for f in os.listdir(IMAGENES_PERFIL_DIR) if os.path.splitext(f)[1].lower() in EXTENSIONES_IMAGEN]
    if existentes:
        return

    colores = [
        ("avatar_azul.png", (41, 128, 185, 255)),
        ("avatar_rojo.png", (192, 57, 43, 255)),
        ("avatar_verde.png", (39, 174, 96, 255)),
        ("avatar_morado.png", (142, 68, 173, 255)),
        ("avatar_naranja.png", (211, 84, 0, 255)),
        ("avatar_turquesa.png", (22, 160, 133, 255)),
    ]
    for nombre, (r, g, b, a) in colores:
        ruta = os.path.join(IMAGENES_PERFIL_DIR, nombre)
        try:
            pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 180, 180)
            pixel = (r << 24) | (g << 16) | (b << 8) | a
            pb.fill(pixel)
            pb.savev(ruta, "png", [], [])
        except Exception as e:
            log(f"No se pudo generar avatar por defecto {nombre}: {e}", "WARN")
    log(f"Generados avatares iniciales en {IMAGENES_PERFIL_DIR}")


def obtener_imagen_fondo():
    if not os.path.exists(IMAGENES_FONDO_DIR):
        return None
    for f in sorted(os.listdir(IMAGENES_FONDO_DIR)):
        if os.path.splitext(f)[1].lower() in EXTENSIONES_IMAGEN:
            return os.path.join(IMAGENES_FONDO_DIR, f)
    return None


def cargar_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def guardar_config(cfg):
    os.makedirs(BASE, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def obtener_imagenes_disponibles():
    asegurar_carpetas_e_imagenes()
    imgs = []
    for f in sorted(os.listdir(IMAGENES_PERFIL_DIR)):
        if os.path.splitext(f)[1].lower() in EXTENSIONES_IMAGEN:
            imgs.append(os.path.join(IMAGENES_PERFIL_DIR, f))
    return imgs


def obtener_avatar_perfil(nombre_perfil):
    cfg = cargar_config()
    ruta = cfg.get(nombre_perfil, {}).get("avatar", "")
    if ruta and os.path.exists(ruta):
        return ruta
    imgs = obtener_imagenes_disponibles()
    if imgs:
        idx = sum(ord(c) for c in nombre_perfil) % len(imgs)
        return imgs[idx]
    return None


def asignar_avatar_perfil(nombre_perfil, ruta_imagen):
    cfg = cargar_config()
    if nombre_perfil not in cfg:
        cfg[nombre_perfil] = {}
    cfg[nombre_perfil]["avatar"] = ruta_imagen
    guardar_config(cfg)
    log(f"Avatar de '{nombre_perfil}' actualizado a: {ruta_imagen}")


def crear_pixbuf_cuadrado(ruta, tamano=155):
    if ruta and os.path.exists(ruta):
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file(ruta)
            w, h = pb.get_width(), pb.get_height()
            lado = min(w, h)
            x = (w - lado) // 2
            y = (h - lado) // 2
            recorte = pb.new_subpixbuf(x, y, lado, lado)
            return recorte.scale_simple(tamano, tamano, GdkPixbuf.InterpType.BILINEAR)
        except Exception as e:
            log(f"Error cargando imagen {ruta}: {e}", "WARN")
    pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, tamano, tamano)
    pb.fill(0x2c3e50ff)
    return pb


def obtener_carpetas_sistemas():
    sistemas = []
    if not os.path.exists(ROMS_DIR):
        log(f"No existe el directorio {ROMS_DIR}", "ERROR")
        return sistemas
    for nombre in sorted(os.listdir(ROMS_DIR)):
        ruta = os.path.join(ROMS_DIR, nombre)
        if os.path.isdir(ruta) and nombre not in {"ports", "scripts", "ayuda", "images", "downloaded_images"}:
            sistemas.append(ruta)
    return sistemas


def crear_gamelist_limpio(origen_xml, destino_xml):
    try:
        tree = ET.parse(origen_xml)
        root = tree.getroot()
        eliminados = 0
        for game in root.findall("game"):
            for tag in list(game):
                if tag.tag in TAGS_PERSONALES:
                    game.remove(tag)
                    eliminados += 1
        tree.write(destino_xml, encoding="utf-8", xml_declaration=True)
        log(f"Plantilla limpia generada: {destino_xml} (etiquetas borradas: {eliminados})")
    except Exception as e:
        log(f"Error parseando {origen_xml}, copiando archivo tal cual: {e}", "WARN")
        shutil.copy2(origen_xml, destino_xml)


def crear_gamelist_vacio_con_juegos(carpeta_sistema, destino_xml):
    root = ET.Element("gameList")
    juegos = 0
    for archivo in sorted(os.listdir(carpeta_sistema)):
        ruta_completa = os.path.join(carpeta_sistema, archivo)
        if os.path.isfile(ruta_completa):
            nombre_base, ext = os.path.splitext(archivo)
            if ext.lower() not in EXTENSIONES_IGNORADAS and not archivo.startswith("gamelist"):
                game = ET.SubElement(root, "game")
                path_el = ET.SubElement(game, "path")
                path_el.text = f"./{archivo}"
                name_el = ET.SubElement(game, "name")
                name_el.text = nombre_base
                juegos += 1
    if juegos > 0:
        tree = ET.ElementTree(root)
        tree.write(destino_xml, encoding="utf-8", xml_declaration=True)
        log(f"Plantilla limpia creada desde ROMs: {destino_xml} ({juegos} juegos)")


def inicializar_backups_y_limpios(forzar=False):
    log(f"--- Inicializando gamelist-original.xml y gamelist-limpio.xml (forzar={forzar}) ---")
    for carpeta in obtener_carpetas_sistemas():
        origen = os.path.join(carpeta, "gamelist.xml")
        original = os.path.join(carpeta, "gamelist-original.xml")
        limpio = os.path.join(carpeta, "gamelist-limpio.xml")

        if os.path.exists(origen) and (forzar or not os.path.exists(original)):
            shutil.copy2(origen, original)

        if forzar or not os.path.exists(limpio):
            if os.path.exists(origen):
                crear_gamelist_limpio(origen, limpio)
            else:
                crear_gamelist_vacio_con_juegos(carpeta, limpio)


def sincronizar_saves(origen, destino):
    os.makedirs(destino, exist_ok=True)
    subprocess.run([
        "rsync", "-a", "--delete",
        "--exclude=/psvita/ux0",
        "--exclude=/psvita/ux0/**",
        "--exclude=/flatpak",
        "--exclude=/flatpak/**",
        origen, destino
    ])


def crear_primer_perfil_desde_actual(nombre_perfil, ruta_avatar=None):
    log(f"Configurando primer perfil '{nombre_perfil}' con el estado actual del sistema...")
    sincronizar_saves("/userdata/saves/", f"{BASE}/{nombre_perfil}/saves/")

    for carpeta in obtener_carpetas_sistemas():
        origen = os.path.join(carpeta, "gamelist.xml")
        limpio = os.path.join(carpeta, "gamelist-limpio.xml")
        destino_perfil = os.path.join(carpeta, f"gamelist-{nombre_perfil}.xml")
        if os.path.exists(origen):
            shutil.copy2(origen, destino_perfil)
        elif os.path.exists(limpio):
            shutil.copy2(limpio, origen)
            shutil.copy2(limpio, destino_perfil)

    with open(ACTIVO_FILE, "w", encoding="utf-8") as f:
        f.write(nombre_perfil)
    avatar = ruta_avatar or obtener_avatar_perfil(nombre_perfil)
    asignar_avatar_perfil(nombre_perfil, avatar)
    actualizar_tema_animatics(nombre_perfil, avatar)


def crear_gamelists_para_perfil(nombre_perfil):
    log(f"Generando archivos gamelist-{nombre_perfil}.xml desde gamelist-limpio.xml...")
    creados = 0
    for carpeta in obtener_carpetas_sistemas():
        limpio = os.path.join(carpeta, "gamelist-limpio.xml")
        destino_perfil = os.path.join(carpeta, f"gamelist-{nombre_perfil}.xml")
        if not os.path.exists(limpio):
            origen = os.path.join(carpeta, "gamelist.xml")
            if os.path.exists(origen):
                crear_gamelist_limpio(origen, limpio)
            else:
                crear_gamelist_vacio_con_juegos(carpeta, limpio)
        if os.path.exists(limpio):
            shutil.copy2(limpio, destino_perfil)
            creados += 1
    log(f"Creados {creados} archivos gamelist-{nombre_perfil}.xml")


def borrar_gamelists_de_perfil(nombre_perfil):
    borrados = 0
    for carpeta in obtener_carpetas_sistemas():
        archivo_perfil = os.path.join(carpeta, f"gamelist-{nombre_perfil}.xml")
        if os.path.exists(archivo_perfil):
            os.remove(archivo_perfil)
            borrados += 1
    cfg = cargar_config()
    if nombre_perfil in cfg:
        del cfg[nombre_perfil]
        guardar_config(cfg)
    log(f"Eliminados {borrados} archivos gamelist-{nombre_perfil}.xml")


def renombrar_gamelists_de_perfil(viejo, nuevo):
    for carpeta in obtener_carpetas_sistemas():
        origen = os.path.join(carpeta, f"gamelist-{viejo}.xml")
        if os.path.exists(origen):
            os.replace(origen, os.path.join(carpeta, f"gamelist-{nuevo}.xml"))
    cfg = cargar_config()
    if viejo in cfg:
        cfg[nuevo] = cfg.pop(viejo)
        guardar_config(cfg)


class GestorPerfiles(Gtk.Window):
    def __init__(self):
        super().__init__(title=f"Gestor de Perfiles Batocera ({VERSION})")
        self.fullscreen()
        self.set_keep_above(True)

        css = b"""
        * { font-family: "DejaVu Sans Mono", monospace; }
        window { background-color: #060214; color: #f0f0ff; }
        box.capa_oscura { background-color: rgba(6, 2, 20, 0.80); padding: 30px; }
        label.titulo { font-size: 34px; font-weight: bold; color: #ffe600; margin-bottom: 6px; text-shadow: 3px 3px 0 #ff28c8; }
        label.subtitulo { font-size: 18px; color: #00f0ff; margin-bottom: 18px; }
        label.titulo_teclado { font-size: 46px; }
        label.subtitulo_teclado { font-size: 28px; }
        label.nombre_perfil { font-size: 22px; font-weight: bold; color: #f0f0ff; margin-top: 8px; }
        label.badge_activo { font-size: 14px; font-weight: bold; color: #3cff82; }
        label.badge_inactivo { font-size: 14px; color: #a096d2; }
        label.mas_grande { font-size: 64px; font-weight: bold; color: #ff28c8; }
        label.toast {
            background-color: rgba(20, 8, 48, 0.97);
            color: #ffe600;
            font-size: 22px;
            font-weight: bold;
            padding: 16px 32px;
            border: 3px solid #3cff82;
            border-radius: 0;
        }

        button.tarjeta {
            background: rgba(20, 8, 48, 0.92);
            border: 3px solid #6e32be;
            border-radius: 0;
            padding: 16px;
        }
        button.tarjeta:focus, button.tarjeta:hover {
            background: rgba(40, 10, 70, 0.98);
            border-color: #00f0ff;
        }
        button.tarjeta_activa {
            border-color: #3cff82;
            background: rgba(10, 40, 30, 0.95);
        }
        button.tarjeta_activa:focus, button.tarjeta_activa:hover {
            border-color: #ffe600;
            background: rgba(15, 55, 40, 0.98);
        }

        button.accion {
            font-size: 18px;
            font-weight: bold;
            padding: 12px 22px;
            border-radius: 0;
            background: rgba(20, 8, 48, 0.95);
            color: #f0f0ff;
            border: 2px solid #6e32be;
        }
        button.accion:focus, button.accion:hover {
            background: #ff28c8;
            border-color: #ffe600;
            color: #ffffff;
        }

        label.texto_leyenda { font-size: 18px; font-weight: bold; color: #f0f0ff; }
        label.tecla_leyenda {
            font-size: 13px;
            font-weight: bold;
            color: #ffe600;
            border: 2px solid #ffe600;
            border-radius: 12px;
            padding: 4px 8px;
        }

        button.tecla {
            font-size: 20px;
            font-weight: bold;
            padding: 10px;
            border-radius: 0;
            background: #140830;
            color: white;
            border: 2px solid #6e32be;
        }
        button.tecla:focus, button.tecla:hover {
            background: #ff28c8;
            border-color: #ffe600;
        }
        button.tecla_grande { font-size: 30px; padding: 22px 10px; }
        button.tecla_ok:focus { background: #1fae5c; border-color: #3cff82; }
        button.tecla_del:focus { background: #c0233a; border-color: #ff4660; }
        label.caja_texto {
            font-size: 44px;
            font-weight: bold;
            color: #ffe600;
            background: #0c0420;
            padding: 12px 20px;
            border-radius: 0;
            border: 2px solid #00f0ff;
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self.overlay = Gtk.Overlay()
        self.add(self.overlay)

        ruta_fondo = obtener_imagen_fondo()
        if ruta_fondo:
            try:
                pantalla = Gdk.Screen.get_default()
                w = pantalla.get_width() if pantalla else 1920
                h = pantalla.get_height() if pantalla else 1080
                pb_fondo = GdkPixbuf.Pixbuf.new_from_file_at_scale(ruta_fondo, w, h, False)
                img_fondo = Gtk.Image.new_from_pixbuf(pb_fondo)
                self.overlay.add(img_fondo)
                log(f"Imagen de fondo cargada: {ruta_fondo} ({w}x{h})")
            except Exception as e:
                log(f"Error cargando imagen de fondo {ruta_fondo}: {e}", "WARN")

        self.vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        if ruta_fondo:
            self.vbox.get_style_context().add_class("capa_oscura")
        else:
            self.vbox.set_border_width(30)
        self.overlay.add_overlay(self.vbox)

        self.accion_atras = None
        self.menu_principal = False
        self.ultimo_input_mando = 0
        self.connect("key-press-event", self.on_tecla_presionada)
        self.iniciar_mando()

        perfiles = self.get_perfiles()
        if not perfiles or not os.path.exists(ACTIVO_FILE):
            self.pantalla_primer_uso()
        else:
            activo = self.get_activo()
            actualizar_tema_animatics(activo, obtener_avatar_perfil(activo))
            self.construir_menu()

    def on_tecla_presionada(self, widget, event):
        if self.menu_principal:
            acciones = {Gdk.KEY_x: "renombrar", Gdk.KEY_y: "imagen", Gdk.KEY_Delete: "borrar", Gdk.KEY_F5: "plantilla"}
            if event.keyval in acciones:
                self.accion_menu(acciones[event.keyval])
                return True
        if event.keyval in (Gdk.KEY_Escape, Gdk.KEY_BackSpace):
            if callable(self.accion_atras):
                self.accion_atras()
                return True
        return False

    def iniciar_mando(self):
        if not PYGAME_OK:
            log("Pygame no disponible; confiando en mapeo evmapy/teclado", "WARN")
            return
        try:
            pygame.init()
            pygame.joystick.init()
            num = pygame.joystick.get_count()
            self.joysticks = [pygame.joystick.Joystick(i) for i in range(num)]
            for j in self.joysticks:
                j.init()
                log(f"Mando detectado en pygame: {j.get_name()}")
            GLib.timeout_add(35, self.leer_eventos_mando)
        except Exception as e:
            log(f"Error inicializando mando en pygame: {e}", "WARN")

    def mover_foco(self, direccion):
        self.child_focus(direccion)

    def leer_eventos_mando(self):
        try:
            pygame.event.pump()
            ahora = time.time()
            # Detectar mandos conectados en caliente
            if pygame.joystick.get_count() != len(getattr(self, "joysticks", [])):
                self.joysticks = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
                for j in self.joysticks:
                    j.init()

            for event in pygame.event.get():
                if event.type == pygame.JOYHATMOTION:
                    hx, hy = event.value
                    if hy == 1:
                        self.mover_foco(Gtk.DirectionType.UP)
                    elif hy == -1:
                        self.mover_foco(Gtk.DirectionType.DOWN)
                    elif hx == -1:
                        self.mover_foco(Gtk.DirectionType.LEFT)
                    elif hx == 1:
                        self.mover_foco(Gtk.DirectionType.RIGHT)
                elif event.type == pygame.JOYAXISMOTION and (ahora - self.ultimo_input_mando > 0.18):
                    if event.axis == 1:
                        if event.value < -0.6:
                            self.mover_foco(Gtk.DirectionType.UP)
                            self.ultimo_input_mando = ahora
                        elif event.value > 0.6:
                            self.mover_foco(Gtk.DirectionType.DOWN)
                            self.ultimo_input_mando = ahora
                    elif event.axis == 0:
                        if event.value < -0.6:
                            self.mover_foco(Gtk.DirectionType.LEFT)
                            self.ultimo_input_mando = ahora
                        elif event.value > 0.6:
                            self.mover_foco(Gtk.DirectionType.RIGHT)
                            self.ultimo_input_mando = ahora
                elif event.type == pygame.JOYBUTTONDOWN:
                    if self.menu_principal and event.button in (2, 3, 6, 7):
                        self.accion_menu({2: "renombrar", 3: "imagen", 6: "borrar", 7: "plantilla"}[event.button])
                    elif event.button in (0, 2, 7):
                        foco = self.get_focus()
                        if isinstance(foco, Gtk.Button):
                            foco.clicked()
                    elif event.button == 1:
                        if callable(self.accion_atras):
                            self.accion_atras()
        except Exception as e:
            if not getattr(self, "_error_mando_logueado", False):
                self._error_mando_logueado = True
                log(f"Error leyendo eventos del mando: {e}", "WARN")
        return True

    def crear_leyenda(self, items):
        # items: (icono o texto, descripción); si no hay PNG con ese nombre se dibuja el texto en mayúsculas
        barra = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=26)
        barra.set_halign(Gtk.Align.CENTER)
        for clave, texto in items:
            caja = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            ruta = os.path.join(ICONOS_DIR, clave + ".png")
            if os.path.exists(ruta):
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_size(ruta, 36, 36)
                    caja.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
                except Exception:
                    caja.pack_start(Gtk.Label(label=clave.upper()), False, False, 0)
            else:
                etq = Gtk.Label(label=clave.upper())
                etq.get_style_context().add_class("tecla_leyenda")
                caja.pack_start(etq, False, False, 0)
            lbl = Gtk.Label(label=texto)
            lbl.get_style_context().add_class("texto_leyenda")
            caja.pack_start(lbl, False, False, 0)
            barra.pack_start(caja, False, False, 0)
        return barra

    def perfil_enfocado(self):
        return getattr(self.get_focus(), "perfil", None)

    def accion_menu(self, accion):
        # Acciones de los botones del mando sobre el perfil seleccionado en el menú principal
        perfil = self.perfil_enfocado()
        if accion == "plantilla":
            self.on_actualizar_plantilla(None)
        elif perfil is None:
            self.mostrar_aviso("Selecciona primero un perfil.")
        elif accion == "renombrar":
            self.pedir_nuevo_nombre(None, perfil)
        elif accion == "imagen":
            self.on_galeria_avatares(None, perfil)
        elif accion == "borrar":
            if perfil == self.get_activo():
                self.mostrar_aviso("No puedes borrar el perfil activo.")
            else:
                self.pedir_confirmacion_borrado(None, perfil)

    def limpiar_ui(self):
        self.menu_principal = False
        for child in self.vbox.get_children():
            self.vbox.remove(child)

    def get_activo(self):
        if not os.path.exists(ACTIVO_FILE):
            return ""
        with open(ACTIVO_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()

    def get_perfiles(self):
        if not os.path.exists(BASE):
            return []
        return sorted([
            d for d in os.listdir(BASE)
            if os.path.isdir(os.path.join(BASE, d)) and d != "imagenes"
        ])

    def pantalla_primer_uso(self):
        self.mostrar_teclado_virtual(
            titulo="BIENVENIDO AL GESTOR DE PERFILES",
            subtitulo="Escribe el nombre de tu PRIMER PERFIL (conservará tus partidas y listas actuales):",
            callback_ok=self.finalizar_primer_uso,
            permitir_cancelar=False
        )

    def finalizar_primer_uso(self, nombre):
        if obtener_imagenes_disponibles():
            self.on_galeria_avatares(
                None, nombre,
                al_elegir=lambda r: self.crear_primer_perfil_con_avatar(nombre, r),
                volver=self.pantalla_primer_uso)
        else:
            self.crear_primer_perfil_con_avatar(nombre, None)

    def crear_primer_perfil_con_avatar(self, nombre, ruta_avatar):
        self.limpiar_ui()
        self.accion_atras = None
        lbl = Gtk.Label(label=f"Creando backup gamelist-original.xml, plantilla limpia\ny perfil '{nombre}'... Espera unos segundos.")
        lbl.get_style_context().add_class("titulo")
        self.vbox.pack_start(lbl, True, True, 0)
        self.show_all()
        while Gtk.events_pending():
            Gtk.main_iteration()

        inicializar_backups_y_limpios(forzar=False)
        crear_primer_perfil_desde_actual(nombre, ruta_avatar)
        # Se reinicia ES para que cargue el nombre del perfil y la opción del tema que lo muestra
        detener_emulationstation()
        activar_nick_personalizado()
        Gtk.main_quit()

    def construir_menu(self):
        self.limpiar_ui()
        self.accion_atras = lambda: Gtk.main_quit()
        actual = self.get_activo()
        perfiles = self.get_perfiles()

        lbl_titulo = Gtk.Label(label="¿Quién va a jugar hoy?")
        lbl_titulo.get_style_context().add_class("titulo")
        self.vbox.pack_start(lbl_titulo, False, False, 0)

        lbl_sub = Gtk.Label(label=f"Perfil activo: {actual}  |  Elige un perfil para cargar sus partidas y favoritos")
        lbl_sub.get_style_context().add_class("subtitulo")
        self.vbox.pack_start(lbl_sub, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)

        alineacion = Gtk.Alignment(xalign=0.5, yalign=0.5, xscale=0.0, yscale=0.0)
        grid = Gtk.Grid()
        grid.set_row_spacing(22)
        grid.set_column_spacing(26)
        alineacion.add(grid)
        scroll.add(alineacion)
        self.vbox.pack_start(scroll, True, True, 0)

        columnas = 4
        primer_boton = None

        for idx, perfil in enumerate(perfiles):
            fila = idx // columnas
            col = idx % columnas

            card_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            ruta_img = obtener_avatar_perfil(perfil)
            pixbuf = crear_pixbuf_cuadrado(ruta_img, tamano=155)
            img_widget = Gtk.Image.new_from_pixbuf(pixbuf)
            card_box.pack_start(img_widget, False, False, 0)

            lbl_nom = Gtk.Label(label=perfil)
            lbl_nom.get_style_context().add_class("nombre_perfil")
            card_box.pack_start(lbl_nom, False, False, 0)

            lbl_estado = Gtk.Label(label="* ACTIVO *" if perfil == actual else "Cargar perfil")
            lbl_estado.get_style_context().add_class("badge_activo" if perfil == actual else "badge_inactivo")
            card_box.pack_start(lbl_estado, False, False, 0)

            btn = Gtk.Button()
            btn.add(card_box)
            btn.get_style_context().add_class("tarjeta")
            if perfil == actual:
                btn.get_style_context().add_class("tarjeta_activa")
            btn.connect("clicked", self.on_cambiar_perfil, perfil)
            btn.perfil = perfil

            grid.attach(btn, col, fila, 1, 1)
            if primer_boton is None:
                primer_boton = btn

        idx_add = len(perfiles)
        add_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        marco_plus = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        marco_plus.set_size_request(155, 155)
        lbl_plus = Gtk.Label(label="+")
        lbl_plus.get_style_context().add_class("mas_grande")
        marco_plus.pack_start(lbl_plus, True, True, 0)
        add_box.pack_start(marco_plus, False, False, 0)

        lbl_add = Gtk.Label(label="Añadir")
        lbl_add.get_style_context().add_class("nombre_perfil")
        add_box.pack_start(lbl_add, False, False, 0)

        lbl_add_sub = Gtk.Label(label="Nuevo perfil")
        lbl_add_sub.get_style_context().add_class("badge_inactivo")
        add_box.pack_start(lbl_add_sub, False, False, 0)

        btn_add = Gtk.Button()
        btn_add.add(add_box)
        btn_add.get_style_context().add_class("tarjeta")
        btn_add.connect("clicked", self.on_crear_perfil)
        grid.attach(btn_add, idx_add % columnas, idx_add // columnas, 1, 1)

        self.vbox.pack_start(self.crear_leyenda([
            ("b", "Cargar perfil"), ("r", "Renombrar"), ("y", "Cambiar imagen"),
            ("select", "Borrar"), ("start", "Actualizar plantilla"), ("a", "Salir"),
        ]), False, False, 10)
        self.menu_principal = True
        self.show_all()
        self.present()
        if primer_boton:
            GLib.idle_add(primer_boton.grab_focus)

    def on_elegir_perfil_para_avatar(self, widget):
        self.limpiar_ui()
        self.accion_atras = self.construir_menu

        lbl = Gtk.Label(label="¿A qué perfil quieres cambiarle la imagen?")
        lbl.get_style_context().add_class("titulo")
        self.vbox.pack_start(lbl, False, False, 0)

        lbl_sub = Gtk.Label(label=f"Carpeta de imágenes: {IMAGENES_PERFIL_DIR}")
        lbl_sub.get_style_context().add_class("subtitulo")
        self.vbox.pack_start(lbl_sub, False, False, 0)

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        hbox.set_halign(Gtk.Align.CENTER)
        primer = None

        for perfil in self.get_perfiles():
            box_p = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            pb = crear_pixbuf_cuadrado(obtener_avatar_perfil(perfil), tamano=140)
            box_p.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            lbl_n = Gtk.Label(label=perfil)
            lbl_n.get_style_context().add_class("nombre_perfil")
            box_p.pack_start(lbl_n, False, False, 0)

            btn = Gtk.Button()
            btn.add(box_p)
            btn.get_style_context().add_class("tarjeta")
            btn.connect("clicked", self.on_galeria_avatares, perfil)
            hbox.pack_start(btn, False, False, 0)
            if primer is None:
                primer = btn

        self.vbox.pack_start(hbox, True, False, 0)

        btn_volver = Gtk.Button(label="<<  Volver")
        btn_volver.get_style_context().add_class("accion")
        btn_volver.set_halign(Gtk.Align.CENTER)
        btn_volver.connect("clicked", lambda w: self.construir_menu())
        self.vbox.pack_start(btn_volver, False, False, 10)
        self.show_all()
        if primer:
            GLib.idle_add(primer.grab_focus)

    def on_galeria_avatares(self, widget, perfil, al_elegir=None, volver=None):
        # al_elegir: si se indica (creación de perfil), se llama con la ruta elegida en vez de guardar el avatar
        volver = volver or self.construir_menu
        self.limpiar_ui()
        self.accion_atras = volver

        lbl = Gtk.Label(label=f"Elige una imagen para '{perfil}'")
        lbl.get_style_context().add_class("titulo")
        self.vbox.pack_start(lbl, False, False, 0)

        lbl_sub = Gtk.Label(label=f"Carpeta de imágenes: {IMAGENES_PERFIL_DIR}")
        lbl_sub.get_style_context().add_class("subtitulo")
        self.vbox.pack_start(lbl_sub, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)

        alineacion = Gtk.Alignment(xalign=0.5, yalign=0.5, xscale=0.0, yscale=0.0)
        grid = Gtk.Grid()
        grid.set_row_spacing(18)
        grid.set_column_spacing(18)
        alineacion.add(grid)
        scroll.add(alineacion)
        self.vbox.pack_start(scroll, True, True, 0)

        imagenes = obtener_imagenes_disponibles()
        columnas = 5
        primer = None

        for idx, ruta_img in enumerate(imagenes):
            box_i = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            pb = crear_pixbuf_cuadrado(ruta_img, tamano=130)
            box_i.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)

            nombre_corto = os.path.splitext(os.path.basename(ruta_img))[0][:16]
            lbl_f = Gtk.Label(label=nombre_corto)
            lbl_f.get_style_context().add_class("badge_inactivo")
            box_i.pack_start(lbl_f, False, False, 0)

            btn = Gtk.Button()
            btn.add(box_i)
            btn.get_style_context().add_class("tarjeta")
            if al_elegir:
                btn.connect("clicked", lambda w, r=ruta_img: al_elegir(r))
            else:
                btn.connect("clicked", self.guardar_seleccion_avatar, perfil, ruta_img)
            grid.attach(btn, idx % columnas, idx // columnas, 1, 1)
            if primer is None:
                primer = btn

        btn_volver = Gtk.Button(label="<<  Cancelar")
        btn_volver.get_style_context().add_class("accion")
        btn_volver.set_halign(Gtk.Align.CENTER)
        btn_volver.connect("clicked", lambda w: volver())
        self.vbox.pack_start(btn_volver, False, False, 10)
        self.show_all()
        if primer:
            GLib.idle_add(primer.grab_focus)

    def guardar_seleccion_avatar(self, widget, perfil, ruta_img):
        asignar_avatar_perfil(perfil, ruta_img)
        if perfil == self.get_activo():
            actualizar_tema_animatics(perfil, ruta_img)
        self.construir_menu()

    def mostrar_teclado_virtual(self, titulo, subtitulo, callback_ok, permitir_cancelar=True):
        self.limpiar_ui()
        self.accion_atras = self.construir_menu if permitir_cancelar else None
        self.texto_actual = ""

        lbl_t = Gtk.Label(label=titulo)
        lbl_t.get_style_context().add_class("titulo")
        lbl_t.get_style_context().add_class("titulo_teclado")
        self.vbox.pack_start(lbl_t, False, False, 0)

        lbl_s = Gtk.Label(label=subtitulo)
        lbl_s.get_style_context().add_class("subtitulo")
        lbl_s.get_style_context().add_class("subtitulo_teclado")
        self.vbox.pack_start(lbl_s, False, False, 0)

        lbl_input = Gtk.Label(label="_")
        lbl_input.get_style_context().add_class("caja_texto")
        self.vbox.pack_start(lbl_input, False, False, 10)

        def actualizar_texto():
            lbl_input.set_text(self.texto_actual + "_")

        def pulsar_letra(w, letra):
            if len(self.texto_actual) < 16:
                self.texto_actual += letra
                actualizar_texto()

        def pulsar_borrar(w):
            self.texto_actual = self.texto_actual[:-1]
            actualizar_texto()

        def pulsar_aceptar(w):
            nombre = self.texto_actual.strip()
            if not nombre:
                return
            callback_ok(nombre)

        filas = [
            ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"],
            ["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"],
            ["A", "S", "D", "F", "G", "H", "J", "K", "L", "-"],
            ["Z", "X", "C", "V", "B", "N", "M", "_", "BORRAR"],
        ]

        grid = Gtk.Grid()
        grid.set_row_spacing(8)
        grid.set_column_spacing(8)
        grid.set_halign(Gtk.Align.CENTER)
        primer_btn = None

        for r, fila in enumerate(filas):
            for c, tecla in enumerate(fila):
                btn = Gtk.Button(label=tecla)
                btn.get_style_context().add_class("tecla")
                if tecla == "BORRAR":
                    btn.get_style_context().add_class("tecla_del")
                    btn.connect("clicked", pulsar_borrar)
                    grid.attach(btn, c, r, 2, 1)
                    continue
                btn.connect("clicked", pulsar_letra, tecla)
                grid.attach(btn, c, r, 1, 1)
                if primer_btn is None:
                    primer_btn = btn

        # Fila inferior: CANCELAR y ACEPTAR, anchas y grandes
        fila_final = len(filas)
        ancho = 10 if not permitir_cancelar else 5
        btn_ok = Gtk.Button(label="ACEPTAR")
        btn_ok.get_style_context().add_class("tecla")
        btn_ok.get_style_context().add_class("tecla_ok")
        btn_ok.get_style_context().add_class("tecla_grande")
        btn_ok.connect("clicked", pulsar_aceptar)
        if permitir_cancelar:
            btn_cancel = Gtk.Button(label="CANCELAR")
            btn_cancel.get_style_context().add_class("tecla")
            btn_cancel.get_style_context().add_class("tecla_del")
            btn_cancel.get_style_context().add_class("tecla_grande")
            btn_cancel.connect("clicked", lambda w: self.construir_menu())
            grid.attach(btn_cancel, 0, fila_final, ancho, 1)
            grid.attach(btn_ok, ancho, fila_final, ancho, 1)
        else:
            grid.attach(btn_ok, 0, fila_final, ancho, 1)

        self.vbox.pack_start(grid, True, False, 10)

        self.show_all()
        if primer_btn:
            GLib.idle_add(primer_btn.grab_focus)

    def on_cambiar_perfil(self, widget, nuevo):
        actual = self.get_activo()
        if actual == nuevo:
            self.mostrar_aviso("Este perfil ya está activo.")
            return

        log(f"=== CAMBIANDO PERFIL: '{actual}' -> '{nuevo}' ===")
        self.accion_atras = None
        self.limpiar_ui()
        lbl = Gtk.Label(label=f"Guardando partidas de '{actual}'\ny cargando perfil '{nuevo}'... Espera.")
        lbl.get_style_context().add_class("titulo")
        self.vbox.pack_start(lbl, True, True, 0)
        self.show_all()
        while Gtk.events_pending():
            Gtk.main_iteration()

        # El tema se escribe ANTES de parar ES: se reinicia solo al instante y lee el apodo/logo al arrancar
        actualizar_tema_animatics(nuevo, obtener_avatar_perfil(nuevo))

        detener_emulationstation()
        cambiar_ajustes_es_de_perfil(actual, nuevo)
        activar_nick_personalizado()

        sincronizar_saves("/userdata/saves/", f"{BASE}/{actual}/saves/")

        for carpeta in obtener_carpetas_sistemas():
            gamelist_activo = os.path.join(carpeta, "gamelist.xml")
            gamelist_actual_perfil = os.path.join(carpeta, f"gamelist-{actual}.xml")
            gamelist_nuevo_perfil = os.path.join(carpeta, f"gamelist-{nuevo}.xml")
            gamelist_limpio = os.path.join(carpeta, "gamelist-limpio.xml")

            if os.path.exists(gamelist_activo):
                shutil.copy2(gamelist_activo, gamelist_actual_perfil)

            if os.path.exists(gamelist_nuevo_perfil):
                shutil.copy2(gamelist_nuevo_perfil, gamelist_activo)
            elif os.path.exists(gamelist_limpio):
                shutil.copy2(gamelist_limpio, gamelist_activo)
                shutil.copy2(gamelist_limpio, gamelist_nuevo_perfil)

        sincronizar_saves(f"{BASE}/{nuevo}/saves/", "/userdata/saves/")

        with open(ACTIVO_FILE, "w", encoding="utf-8") as f:
            f.write(nuevo)

        log(f"=== PERFIL '{nuevo}' CARGADO. REINICIANDO EMULATIONSTATION ===")
        Gtk.main_quit()

    def on_crear_perfil(self, widget):
        self.mostrar_teclado_virtual(
            titulo="NUEVO PERFIL",
            subtitulo="Escribe el nombre del nuevo perfil usando el mando:",
            callback_ok=self.finalizar_creacion_perfil,
            permitir_cancelar=True
        )

    def finalizar_creacion_perfil(self, nombre):
        ruta = os.path.join(BASE, nombre)
        if os.path.exists(ruta):
            self.mostrar_aviso(f"El perfil '{nombre}' ya existe.")
            self.construir_menu()
            return
        if obtener_imagenes_disponibles():
            self.on_galeria_avatares(
                None, nombre,
                al_elegir=lambda r: self.crear_perfil_con_avatar(nombre, r))
        else:
            self.crear_perfil_con_avatar(nombre, None)

    def crear_perfil_con_avatar(self, nombre, ruta_avatar):
        ruta = os.path.join(BASE, nombre)
        log(f"Creando perfil nuevo '{nombre}'...")
        os.makedirs(os.path.join(ruta, "saves"), exist_ok=True)
        crear_gamelists_para_perfil(nombre)
        asignar_avatar_perfil(nombre, ruta_avatar or obtener_avatar_perfil(nombre))
        self.mostrar_aviso(f"Perfil '{nombre}' creado correctamente.")
        self.construir_menu()

    def on_renombrar_perfil(self, widget):
        actual = self.get_activo()
        self.limpiar_ui()
        self.accion_atras = self.construir_menu

        lbl = Gtk.Label(label="SELECCIONA EL PERFIL A RENOMBRAR")
        lbl.get_style_context().add_class("titulo")
        self.vbox.pack_start(lbl, False, False, 0)

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        hbox.set_halign(Gtk.Align.CENTER)
        primer = None

        for p in self.get_perfiles():
            box_p = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            pb = crear_pixbuf_cuadrado(obtener_avatar_perfil(p), tamano=130)
            box_p.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            lbl_n = Gtk.Label(label=f"{p} (activo)" if p == actual else p)
            lbl_n.get_style_context().add_class("nombre_perfil")
            box_p.pack_start(lbl_n, False, False, 0)

            btn = Gtk.Button()
            btn.add(box_p)
            btn.get_style_context().add_class("tarjeta")
            btn.connect("clicked", self.pedir_nuevo_nombre, p)
            hbox.pack_start(btn, False, False, 0)
            if primer is None:
                primer = btn

        self.vbox.pack_start(hbox, True, False, 0)

        btn_volver = Gtk.Button(label="<<  Cancelar y volver")
        btn_volver.get_style_context().add_class("accion")
        btn_volver.set_halign(Gtk.Align.CENTER)
        btn_volver.connect("clicked", lambda w: self.construir_menu())
        self.vbox.pack_start(btn_volver, False, False, 10)
        self.show_all()
        if primer:
            GLib.idle_add(primer.grab_focus)

    def pedir_nuevo_nombre(self, widget, viejo):
        self.mostrar_teclado_virtual(
            titulo=f"RENOMBRAR '{viejo}'",
            subtitulo="Escribe el nuevo nombre del perfil:",
            callback_ok=lambda nombre: self.ejecutar_renombrado(viejo, nombre),
            permitir_cancelar=True
        )
        self.accion_atras = self.construir_menu

    def ejecutar_renombrado(self, viejo, nuevo):
        if nuevo == viejo:
            self.construir_menu()
            return
        if os.path.exists(os.path.join(BASE, nuevo)):
            self.mostrar_aviso(f"El perfil '{nuevo}' ya existe.")
            return

        log(f"Renombrando perfil '{viejo}' -> '{nuevo}'")
        os.rename(os.path.join(BASE, viejo), os.path.join(BASE, nuevo))
        renombrar_gamelists_de_perfil(viejo, nuevo)

        if viejo == self.get_activo():
            with open(ACTIVO_FILE, "w", encoding="utf-8") as f:
                f.write(nuevo)
            actualizar_tema_animatics(nuevo, obtener_avatar_perfil(nuevo))
            # Se reinicia ES para que el tema muestre el nuevo nombre
            self.accion_atras = None
            self.limpiar_ui()
            lbl = Gtk.Label(label=f"Perfil renombrado a '{nuevo}'.\nReiniciando EmulationStation... Espera.")
            lbl.get_style_context().add_class("titulo")
            self.vbox.pack_start(lbl, True, True, 0)
            self.show_all()
            while Gtk.events_pending():
                Gtk.main_iteration()
            detener_emulationstation()
            activar_nick_personalizado()
            Gtk.main_quit()
            return

        self.mostrar_aviso(f"Perfil renombrado a '{nuevo}'.")
        self.construir_menu()

    def on_actualizar_plantilla(self, widget):
        self.limpiar_ui()
        self.accion_atras = self.construir_menu

        lbl = Gtk.Label(label="¿ACTUALIZAR LA PLANTILLA LIMPIA?")
        lbl.get_style_context().add_class("titulo")
        self.vbox.pack_start(lbl, False, False, 10)

        explicacion = (
            "La plantilla limpia (gamelist-limpio.xml) es la lista de juegos sin favoritos ni partidas jugadas\n"
            "que se usa como punto de partida al crear un perfil nuevo.\n\n"
            "Se regenerará en cada sistema a partir de su gamelist.xml actual (quitando favoritos, partidas\n"
            "jugadas y última partida) y se actualizará la copia gamelist-original.xml.\n"
            "Así los perfiles que crees a partir de ahora tendrán los juegos y carátulas nuevos.\n\n"
            "No borra ni modifica los perfiles que ya existen ni sus partidas."
        )
        lbl_sub = Gtk.Label(label=explicacion)
        lbl_sub.get_style_context().add_class("subtitulo")
        self.vbox.pack_start(lbl_sub, False, False, 20)

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=25)
        hbox.set_halign(Gtk.Align.CENTER)

        btn_no = Gtk.Button(label="<<  NO, cancelar")
        btn_no.get_style_context().add_class("accion")
        btn_no.connect("clicked", lambda w: self.construir_menu())
        hbox.pack_start(btn_no, False, False, 0)

        btn_si = Gtk.Button(label="SÍ, actualizar plantilla")
        btn_si.get_style_context().add_class("accion")
        btn_si.connect("clicked", self.ejecutar_actualizar_plantilla)
        hbox.pack_start(btn_si, False, False, 0)

        self.vbox.pack_start(hbox, True, False, 0)
        self.show_all()
        GLib.idle_add(btn_no.grab_focus)

    def ejecutar_actualizar_plantilla(self, widget):
        inicializar_backups_y_limpios(forzar=True)
        self.construir_menu()
        self.mostrar_aviso("Plantillas 'gamelist-limpio.xml' actualizadas con las últimas carátulas y juegos.")

    def on_borrar_perfil(self, widget):
        actual = self.get_activo()
        otros = [p for p in self.get_perfiles() if p != actual]
        if not otros:
            self.mostrar_aviso("No hay otros perfiles para borrar (no puedes borrar el perfil activo).")
            return

        self.limpiar_ui()
        self.accion_atras = self.construir_menu

        lbl = Gtk.Label(label="SELECCIONA EL PERFIL A ELIMINAR")
        lbl.get_style_context().add_class("titulo")
        self.vbox.pack_start(lbl, False, False, 0)

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        hbox.set_halign(Gtk.Align.CENTER)
        primer = None

        for p in otros:
            box_p = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            pb = crear_pixbuf_cuadrado(obtener_avatar_perfil(p), tamano=130)
            box_p.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            lbl_n = Gtk.Label(label=f"[X] {p}")
            lbl_n.get_style_context().add_class("nombre_perfil")
            box_p.pack_start(lbl_n, False, False, 0)

            btn = Gtk.Button()
            btn.add(box_p)
            btn.get_style_context().add_class("tarjeta")
            btn.connect("clicked", self.pedir_confirmacion_borrado, p)
            hbox.pack_start(btn, False, False, 0)
            if primer is None:
                primer = btn

        self.vbox.pack_start(hbox, True, False, 0)

        btn_volver = Gtk.Button(label="<<  Cancelar y volver")
        btn_volver.get_style_context().add_class("accion")
        btn_volver.set_halign(Gtk.Align.CENTER)
        btn_volver.connect("clicked", lambda w: self.construir_menu())
        self.vbox.pack_start(btn_volver, False, False, 10)
        self.show_all()
        if primer:
            GLib.idle_add(primer.grab_focus)

    def pedir_confirmacion_borrado(self, widget, perfil):
        self.limpiar_ui()
        self.accion_atras = self.construir_menu

        lbl = Gtk.Label(label=f"¿ESTÁS SEGURO DE QUE QUIERES BORRAR '{perfil}'?")
        lbl.get_style_context().add_class("titulo")
        self.vbox.pack_start(lbl, False, False, 10)

        lbl_sub = Gtk.Label(label=f"Se eliminarán todas sus partidas guardadas y su gamelist-{perfil}.xml de forma permanente.")
        lbl_sub.get_style_context().add_class("subtitulo")
        self.vbox.pack_start(lbl_sub, False, False, 20)

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=25)
        hbox.set_halign(Gtk.Align.CENTER)

        btn_no = Gtk.Button(label="<<  NO, cancelar")
        btn_no.get_style_context().add_class("accion")
        btn_no.connect("clicked", lambda w: self.construir_menu())
        hbox.pack_start(btn_no, False, False, 0)

        btn_si = Gtk.Button(label=f"[DEL]  SÍ, borrar '{perfil}'")
        btn_si.get_style_context().add_class("accion")
        btn_si.connect("clicked", self.ejecutar_borrado, perfil)
        hbox.pack_start(btn_si, False, False, 0)

        self.vbox.pack_start(hbox, True, False, 0)
        self.show_all()
        GLib.idle_add(btn_no.grab_focus)

    def ejecutar_borrado(self, widget, perfil):
        log(f"Borrado confirmado para el perfil '{perfil}'")
        shutil.rmtree(os.path.join(BASE, perfil), ignore_errors=True)
        borrar_gamelists_de_perfil(perfil)
        cfg = cargar_config()
        if cfg.pop(perfil, None) is not None:
            guardar_config(cfg)
        self.construir_menu()

    def mostrar_aviso(self, mensaje, segundos=2.5):
        # Aviso tipo "toast": se superpone unos segundos y se cierra solo
        if getattr(self, "_toast", None) is not None:
            self.overlay.remove(self._toast)
            self._toast = None
        etiqueta = Gtk.Label(label=mensaje)
        etiqueta.get_style_context().add_class("toast")
        etiqueta.set_halign(Gtk.Align.CENTER)
        etiqueta.set_valign(Gtk.Align.END)
        etiqueta.set_margin_bottom(70)
        self.overlay.add_overlay(etiqueta)
        etiqueta.show()
        self._toast = etiqueta

        def cerrar():
            if self._toast is etiqueta:
                self.overlay.remove(etiqueta)
                self._toast = None
            return False

        GLib.timeout_add(int(segundos * 1000), cerrar)


if __name__ == "__main__":
    try:
        log("==========================================")
        log(f"Abriendo Gestor de Perfiles Batocera {VERSION} (ROMS_DIR={ROMS_DIR})")
        os.makedirs(BASE, exist_ok=True)
        asegurar_carpetas_e_imagenes()
        win = GestorPerfiles()
        win.connect("destroy", Gtk.main_quit)
        Gtk.main()
    except Exception:
        log("ERROR CRÍTICO EN GESTOR DE PERFILES:\n" + traceback.format_exc(), "ERROR")

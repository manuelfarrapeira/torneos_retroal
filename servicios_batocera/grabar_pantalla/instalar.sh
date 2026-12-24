#!/bin/bash
# Instala el servicio "Batocera Manager" (grabar partidas, capturas y torneos) de Arcades Retroal.
# Uso (en Batocera, desde un terminal):
#   bash /userdata/instalador-grabar_pantalla/instalar.sh
# También lo ejecuta el instalador de Retroal (pestaña Servicios).
# Solo copia el código: no toca el estado de runtime (game_session.json, juegos_catalogo.json, logs).
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)"
APP_DIR=/userdata/system/retroal-batocera-manager
SERVICES_DIR=/userdata/system/services
SERVICIO=grabacion_pantalla
SERVICIO_ANTIGUO=batocera_manager

paso() { echo; echo "==> $*"; }

paso "Comprobando requisitos"
command -v python3 >/dev/null 2>&1 && echo "python3 OK" || { echo "ERROR: no se encuentra python3"; exit 1; }
[ -d "$ORIGEN/system/retroal-batocera-manager" ] && [ -f "$ORIGEN/system/services/$SERVICIO" ] \
  || { echo "ERROR: faltan los ficheros del servicio en el paquete"; exit 1; }

paso "Parando el servicio si estaba en marcha"
# Migración: el servicio se llamaba antes batocera_manager
if [ -f "$SERVICES_DIR/$SERVICIO_ANTIGUO" ]; then
  bash "$SERVICES_DIR/$SERVICIO_ANTIGUO" stop </dev/null || true
  command -v batocera-services >/dev/null 2>&1 && batocera-services disable "$SERVICIO_ANTIGUO" </dev/null || true
  rm -f "$SERVICES_DIR/$SERVICIO_ANTIGUO"
  echo "Servicio antiguo '$SERVICIO_ANTIGUO' eliminado"
fi
[ -f "$SERVICES_DIR/$SERVICIO" ] && bash "$SERVICES_DIR/$SERVICIO" stop </dev/null || true

paso "Copiando la aplicación a $APP_DIR"
mkdir -p "$APP_DIR"
cp -r "$ORIGEN/system/retroal-batocera-manager/." "$APP_DIR/"
# Los ficheros de texto se normalizan a LF por si el paquete viene de Windows
find "$APP_DIR" -type f \( -name '*.py' -o -name '*.js' -o -name '*.html' -o -name '*.css' -o -name '*.json' -o -name '*.txt' \) \
  -not -name 'juegos_catalogo.json' -not -name 'game_session.json' -exec sed -i 's/\r$//' {} +
mkdir -p "$APP_DIR/logs"

paso "Instalando el script del servicio en $SERVICES_DIR"
mkdir -p "$SERVICES_DIR"
tr -d '\r' < "$ORIGEN/system/services/$SERVICIO" > "$SERVICES_DIR/$SERVICIO"
chmod 755 "$SERVICES_DIR/$SERVICIO"

paso "Activando el servicio al arrancar Batocera"
if command -v batocera-services >/dev/null 2>&1; then
  batocera-services enable "$SERVICIO" </dev/null || echo "AVISO: no se pudo activar el servicio (actívalo en Menú > Ajustes del sistema > Servicios)"
else
  echo "AVISO: no se encuentra batocera-services; actívalo en Menú > Ajustes del sistema > Servicios"
fi

paso "Arrancando el servicio"
bash "$SERVICES_DIR/$SERVICIO" start </dev/null || echo "AVISO: el servicio no pudo arrancar; revisa $APP_DIR/logs/server.log"

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
[ -n "$IP" ] || IP="$(hostname 2>/dev/null)"
paso "Instalación completada. Entra desde el navegador en http://${IP:-batocera}:8080"

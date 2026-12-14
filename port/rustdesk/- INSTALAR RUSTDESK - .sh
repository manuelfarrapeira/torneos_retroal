#!/bin/bash
# Instala RustDesk (control remoto) en Batocera mediante Flatpak y lo deja arrancando con el sistema.
# Ejecutar desde EmulationStation (sistema Scripts) o desde un terminal: bash "- INSTALAR RUSTDESK - .sh"
# Requiere internet. Al terminar se muestran el ID y una contraseña permanente aleatoria (se guardan en
# /userdata/system/rustdesk-id.txt). El registro de la instalación queda en /userdata/system/rustdesk-instalacion.log
export DISPLAY="${DISPLAY:-:0}"
# Desde EmulationStation no hay terminal: se relanza en una ventana xterm para poder leer el resultado
if [ ! -t 1 ] && [ -z "$RD_XTERM" ] && command -v xterm >/dev/null 2>&1; then
  export RD_XTERM=1 DISPLAY=:0
  exec xterm -maximized -fa Monospace -fs 16 -bg black -fg white -e bash "$0" "$@"
fi
exec > >(tee /userdata/system/rustdesk-instalacion.log) 2>&1
APP=com.rustdesk.RustDesk
SERVICIO=/userdata/system/services/rustdesk

paso() { echo; echo "==> $*"; }
# flatpak kill no siempre encuentra la instancia (según el entorno), así que se remata matando el proceso por nombre
parar_rustdesk() {
  batocera-services stop rustdesk >/dev/null 2>&1
  for i in 1 2 3; do flatpak kill "$APP" 2>/dev/null; pkill -x rustdesk 2>/dev/null; sleep 2; pgrep -x rustdesk >/dev/null || break; pkill -9 -x rustdesk 2>/dev/null; done
}

command -v flatpak >/dev/null 2>&1 || { echo "ERROR: este Batocera no tiene flatpak"; sleep 10; exit 1; }

paso "Comprobando el repositorio Flathub"
flatpak remotes 2>/dev/null | grep -qi flathub || flatpak remote-add --system --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo

paso "Instalando RustDesk (puede tardar unos minutos)"
flatpak info --system "$APP" >/dev/null 2>&1 || flatpak install -y --noninteractive --system flathub "$APP" || { echo "ERROR: no se pudo instalar RustDesk"; sleep 10; exit 1; }

paso "Creando el servicio para que arranque con Batocera"
mkdir -p "$(dirname "$SERVICIO")"
cat > "$SERVICIO" <<'EOF'
#!/bin/bash
# Servicio de Batocera: arranca RustDesk en segundo plano para poder conectarse en remoto.
case "$1" in
  start)
    export DISPLAY=:0
    # setsid: desvincula RustDesk de la terminal/sesión que lo arranca (si no, muere al cerrarse el xterm o el SSH)
    setsid nohup bash -c 'sleep 20; pgrep -f "[r]ustdesk --server" >/dev/null || flatpak run com.rustdesk.RustDesk --server >/tmp/rustdesk.log 2>&1' </dev/null >/dev/null 2>&1 &
    ;;
  stop)
    flatpak kill com.rustdesk.RustDesk 2>/dev/null
    pkill -x rustdesk 2>/dev/null
    ;;
esac
EOF
chmod 755 "$SERVICIO"
batocera-services enable rustdesk 2>/dev/null || echo "AVISO: actívalo en Menú > Ajustes del sistema > Servicios > rustdesk"

paso "Creando el script de ID y contraseña: \"- RUSTDESK ID - .sh\" (en Scripts)"
cat > "/userdata/roms/scripts/- RUSTDESK ID - .sh" <<'EOF'
#!/bin/bash
# Muestra el ID y la contraseña de RustDesk y permite cambiar la contraseña desde la propia Batocera (sin SSH).
if [ ! -t 1 ] && [ -z "$RD_XTERM" ] && command -v xterm >/dev/null 2>&1; then
  export RD_XTERM=1 DISPLAY=:0
  exec xterm -maximized -fa Monospace -fs 16 -bg black -fg white -e bash "$0" "$@"
fi
APP=com.rustdesk.RustDesk
SERVICIO=/userdata/system/services/rustdesk
TXT=/userdata/system/rustdesk-id.txt
salir() { echo; echo "Pulsa una tecla para salir..."; read -r -n1 -t 900; exit "${1:-0}"; }
ID="$(flatpak run $APP --get-id 2>/dev/null | tail -1)"
PASS="$(sed -n 's/^Contraseña: //p' $TXT 2>/dev/null)"
echo
echo "=============================="
echo "  ID DE RUSTDESK: ${ID:-no disponible (¿está arrancado el servicio?)}"
echo "  CONTRASEÑA:     ${PASS:-no disponible}"
echo "=============================="
echo
read -r -p "¿Quieres cambiar la contraseña? (s/N): " R
case "$R" in s|S|y|Y|si|SI|Si) ;; *) salir 0 ;; esac
CFG="$(find /userdata/saves/flatpak/data/.var/app/$APP -name RustDesk.toml 2>/dev/null | head -1)"
[ -n "$CFG" ] || { echo "RustDesk aún no está configurado. Ejecuta primero \"- INSTALAR RUSTDESK - .sh\"."; salir 1; }
echo
echo "Escribe la nueva contraseña (mínimo 6 caracteres: letras, números y . _ @ # % + = -) y pulsa Enter."
echo "Si pulsas Enter sin escribir nada, se genera una aleatoria (útil si no tienes teclado)."
echo
read -r -p "Nueva contraseña: " NUEVA
if [ -z "$NUEVA" ]; then
  NUEVA="$(tr -dc 'A-HJ-NP-Za-km-z2-9' </dev/urandom | head -c 10)"
else
  case "$NUEVA" in *[!A-Za-z0-9._@#%+=-]*) echo "Caracteres no permitidos. No se ha cambiado nada."; salir 1 ;; esac
  [ "${#NUEVA}" -ge 6 ] || { echo "Demasiado corta (mínimo 6). No se ha cambiado nada."; salir 1; }
fi
batocera-services stop rustdesk >/dev/null 2>&1
for i in 1 2 3; do flatpak kill "$APP" 2>/dev/null; pkill -x rustdesk 2>/dev/null; sleep 2; pgrep -x rustdesk >/dev/null || break; pkill -9 -x rustdesk 2>/dev/null; done
cp "$CFG" "$CFG.bak"
sed -i "s/^password = .*/password = '$NUEVA'/" "$CFG"
if grep -q '^Contraseña: ' "$TXT" 2>/dev/null; then sed -i "s/^Contraseña: .*/Contraseña: $NUEVA/" "$TXT"; else echo "Contraseña: $NUEVA" >> "$TXT"; fi
batocera-services start rustdesk >/dev/null 2>&1 || bash "$SERVICIO" start
echo
echo "Reiniciando RustDesk (unos 25 segundos)..."
for i in $(seq 1 15); do sleep 3; pgrep -f "[r]ustdesk --server" >/dev/null && break; done
pgrep -f "[r]ustdesk --server" >/dev/null || echo "AVISO: RustDesk no ha arrancado; reinicia Batocera."
echo
echo "=============================="
echo "  ID DE RUSTDESK: ${ID:-no disponible}"
echo "  NUEVA CONTRASEÑA: $NUEVA"
echo "=============================="
salir 0
EOF
chmod 755 "/userdata/roms/scripts/- RUSTDESK ID - .sh"
paso "Arrancando RustDesk"
parar_rustdesk  # evita dos instancias si se ejecuta varias veces
batocera-services start rustdesk >/dev/null 2>&1 || bash "$SERVICIO" start
ID=""
# Se espera a que el servidor esté arrancado (el servicio lo lanza a los ~20 s) antes de pedir el ID
for i in $(seq 1 30); do pgrep -f "[r]ustdesk --server" >/dev/null && break; sleep 2; done
for i in $(seq 1 40); do
  ID="$(flatpak run $APP --get-id 2>/dev/null | tail -1)"
  case "$ID" in ''|*[!0-9]*) ID="" ;; esac
  [ -n "$ID" ] && break
  sleep 2
done

paso "Fijando la contraseña permanente"
# El comando --password no funciona en la versión Flatpak, así que se escribe en la configuración con RustDesk parado
CFG="$(find /userdata/saves/flatpak/data/.var/app/$APP -name RustDesk.toml 2>/dev/null | head -1)"
PASS=""
if [ -n "$CFG" ]; then
  PASS="$(sed -n "s/^password = '\(.*\)'/\1/p" "$CFG" | head -1)"
  GUARDADA="$(sed -n 's/^Contraseña: //p' /userdata/system/rustdesk-id.txt 2>/dev/null | head -1)"
  case "$PASS" in
    00*) # RustDesk la guarda cifrada: se conserva la que ya se anotó; si no hay ninguna anotada, se crea otra
      case "$GUARDADA" in ""|no\ disponible*) PASS="" ; CAMBIAR=1 ;; *) PASS="$GUARDADA" ;; esac ;;
    "") CAMBIAR=1 ;;
  esac
  if [ -n "$CAMBIAR" ]; then
    parar_rustdesk
    PASS="$(tr -dc 'A-HJ-NP-Za-km-z2-9' </dev/urandom | head -c 10)"
    cp "$CFG" "$CFG.bak"
    sed -i "s/^password = .*/password = '$PASS'/" "$CFG"
    batocera-services start rustdesk >/dev/null 2>&1 || bash "$SERVICIO" start
  fi
else
  echo "AVISO: no se encontró la configuración de RustDesk; la contraseña no se ha podido fijar."
fi
{ echo "ID: $ID"; echo "Contraseña: ${PASS:-no disponible, fíjala en RustDesk Ajustes Seguridad}"; } > /userdata/system/rustdesk-id.txt
echo
echo "=============================="
echo "  ID DE RUSTDESK: ${ID:-no disponible todavía}"
echo "  CONTRASEÑA:     ${PASS:-no disponible}"
echo "=============================="
echo "Más adelante puedes verlos ejecutando \"- RUSTDESK ID - .sh\" en Scripts (o en /userdata/system/rustdesk-id.txt)."
echo
echo "Instalación completada. Pulsa una tecla para salir..."
read -r -n1 -t 900
if [ -z "$RETROAL_SIN_RECARGA" ] && curl -s -m 5 http://127.0.0.1:1234/caps >/dev/null 2>&1; then
  curl -s -m 30 http://127.0.0.1:1234/reloadgames >/dev/null || true
fi

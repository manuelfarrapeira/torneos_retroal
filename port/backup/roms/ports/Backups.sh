#!/bin/bash
# Script Unificado Backup / Restaurar / Borrar - ARCADES RETROAL V1.0

# --- Colores ANSI ---
ROJO='\033[1;31m'
AMARILLO='\033[1;33m'
CIAN='\033[1;36m'
BLANCO='\033[1;37m'
RESET='\033[0m'

BACKUP_DIR="/userdata/system/retroal-backups/"
BACKUP_PROTEGIDO="ARCADES RETROAL.tar.gz"
CLAVE_BORRADO_PROTEGIDO="pedro"
LETRAS="ABCDEFGHIJKLMNOPQRSTUVWXYZ"

RUTAS_BACKUP=(
    "system/batocera.conf"
    "system/configs"
    "system/.config"
    "system/custom.sh"
    "system/services"
    "system/scripts"
    "saves"
    "perfiles"
)

EXCLUSIONES_BACKUP=(
    "system/configs/rpcs3"
    "system/configs/shadps4/user/sys_modules"
    "system/configs/citron/nand/system/Contents/registered"
    "system/configs/yuzu/nand"
    "system/configs/Ryujinx/bis/system"
    "system/configs/hypseus-singe/bezels"
    "system/configs/theforceengine"
    "saves/psvita/ux0"
    "saves/flatpak"
    "saves/xbox"
)

pausa_salida() {
    echo ""
    read -r -p "Presiona [Enter] para salir y cerrar esta ventana..."
}

esperar_enter_15s() {
    local tecla=""
    echo -en "${AMARILLO}Presiona [Enter] en menos de 15 segundos para iniciar (cualquier otra tecla vuelve al menu): ${RESET}"

    if ! IFS= read -r -n 1 -t 15 tecla; then
        echo ""
        echo -e "${ROJO}Tiempo de espera agotado (15s). Volviendo al menu principal...${RESET}"
        sleep 1
        return 1
    fi

    if [ -n "$tecla" ] && [ "$tecla" != $'\r' ]; then
        echo ""
        echo -e "${ROJO}Tecla distinta de [Enter] pulsada. Volviendo al menu principal...${RESET}"
        sleep 1
        return 1
    fi

    echo ""
    return 0
}

mostrar_progreso_pid() {
    local pid="$1"
    local espaciado="$2"

    while kill -0 "$pid" 2>/dev/null; do
        if [ "$espaciado" = "con_espacio" ]; then
            echo -en "${AMARILLO}. ${RESET}"
        else
            echo -en "${AMARILLO}.${RESET}"
        fi
        sleep 1
    done
    echo ""
}

crear_backup() {
    clear
    echo -e "${CIAN}-------------- CREACIÓN DE BACKUP -----------------------------${RESET}"
    echo -e "${BLANCO}Se va a crear una copia de seguridad de las configuraciones de Batocera${RESET}"
    echo ""

    esperar_enter_15s || return 0

    clear
    mkdir -p "$BACKUP_DIR" || {
        echo -e "${ROJO}Error: no se pudo crear $BACKUP_DIR${RESET}"
        read -r -p "Presiona [Enter] para volver al menu principal..."
        return 1
    }

    local fecha archivo lista_temp ruta tamano tar_pid primer_backup
    primer_backup=$(find "$BACKUP_DIR" -maxdepth 1 -type f -name "*.tar.gz" -print -quit)

    if [ -z "$primer_backup" ]; then
        archivo="$BACKUP_DIR/$BACKUP_PROTEGIDO"
    else
        fecha=$(date +"%Y%m%d_%H%M%S")
        archivo="$BACKUP_DIR/batocera_configs_${fecha}.tar.gz"
    fi

    lista_temp="/tmp/batocera_backup_files.txt"

    echo -e "${CIAN}Recopilando rutas de configuracion de Batocera...${RESET}"
    : > "$lista_temp"

    for ruta in "${RUTAS_BACKUP[@]}"; do
        if [ -e "/userdata/$ruta" ]; then
            echo "$ruta" >> "$lista_temp"
        else
            echo -e "${AMARILLO}Aviso: no existe /userdata/$ruta; se omite.${RESET}"
        fi
    done

    if [ ! -s "$lista_temp" ]; then
        echo -e "${ROJO}Error: no se encontraron archivos o carpetas para respaldar.${RESET}"
        rm -f "$lista_temp"
        read -r -p "Presiona [Enter] para volver al menu principal..."
        return 1
    fi

    local args_tar=(-czhf "$archivo")
    local excl
    for excl in "${EXCLUSIONES_BACKUP[@]}"; do
        args_tar+=(--exclude="$excl")
    done
    args_tar+=(-C /userdata -T "$lista_temp")

    echo -en "${CIAN}Comprimiendo respaldo en: ${BLANCO}${archivo}${RESET} "
    tar "${args_tar[@]}" &
    tar_pid=$!

    mostrar_progreso_pid "$tar_pid" "con_espacio"

    if wait "$tar_pid"; then
        tamano=$(du -h "$archivo" | cut -f1)
        echo -e "${BLANCO}Listo. Respaldo completado (${tamano}): ${archivo}${RESET}"
        echo -e "${AMARILLO}Consejo: copia este archivo a un USB, PC o nube por seguridad.${RESET}"
        echo ""
        echo -e "${CIAN}Backup finalizado con exito.${RESET}"
        echo ""
    else
        echo ""
        echo -e "${ROJO}Error: no se pudo crear el respaldo.${RESET}"
        echo ""
        rm -f "$archivo"
        rm -f "$lista_temp"
        read -r -p "Presiona [Enter] para volver al menu principal..."
        return 1
    fi

    rm -f "$lista_temp"
    read -r -p "Presiona [Enter] para volver al menu principal..."
    return 0
}

cargar_backups() {
    BACKUPS=()
    if [ -d "$BACKUP_DIR" ]; then
        while IFS= read -r -d '' archivo; do
            BACKUPS+=("$archivo")
        done < <(find "$BACKUP_DIR" -maxdepth 1 -type f -name "*.tar.gz" -print0 | sort -zr)
    fi

    TOTAL=${#BACKUPS[@]}
    if [ "$TOTAL" -gt 26 ]; then
        TOTAL=26
    fi
}

mostrar_menu_backups() {
    local accion="$1"
    clear
    echo -e "${CIAN}=== Backups disponibles para ${accion} ===${RESET}"
    echo ""
    if [ "$TOTAL" -eq 0 ]; then
        echo -e "${AMARILLO}No se encontraron archivos .tar.gz en $BACKUP_DIR${RESET}"
        return 1
    fi

    if [ "${#BACKUPS[@]}" -gt 26 ]; then
        echo -e "${AMARILLO}Aviso: hay mas de 26 backups; se muestran los 26 mas recientes (A-Z).${RESET}"
    fi

    local i=0
    local letra ruta nombre tamano
    while [ "$i" -lt "$TOTAL" ]; do
        letra="${LETRAS:$i:1}"
        ruta="${BACKUPS[$i]}"
        nombre=$(basename "$ruta")
        tamano=$(du -h "$ruta" 2>/dev/null | cut -f1)
        if [ "$accion" = "BORRAR" ] && [ "$nombre" = "$BACKUP_PROTEGIDO" ]; then
            printf "  ${AMARILLO}[%s]${RESET}${BLANCO}%s${RESET} (%s) ${ROJO}[PROTEGIDO]${RESET}\n" "$letra" "$nombre" "$tamano"
        else
            printf "  ${AMARILLO}[%s]${RESET}${BLANCO}%s${RESET} (%s)\n" "$letra" "$nombre" "$tamano"
        fi
        i=$((i + 1))
    done
    echo -e "  ${CIAN}[0]${RESET} Cancelar / Volver"
    return 0
}

letra_a_indice() {
    local entrada
    entrada=$(echo "$1" | tr '[:lower:]' '[:upper:]')

    if [ ${#entrada} -ne 1 ]; then
        return 1
    fi

    local i=0
    local letra
    while [ "$i" -lt "$TOTAL" ]; do
        letra="${LETRAS:$i:1}"
        if [ "$entrada" = "$letra" ]; then
            INDICE_ELEGIDO="$i"
            return 0
        fi
        i=$((i + 1))
    done
    return 1
}

seleccionar_backup() {
    local titulo="$1"
    local prompt_letra="$2"
    local opcion=""

    cargar_backups
    if ! mostrar_menu_backups "$titulo"; then
        read -r -p "Presiona [Enter] para volver..."
        return 1
    fi

    echo ""
    read -r -p "$prompt_letra" opcion
    if [ "$opcion" = "0" ]; then
        echo -e "${AMARILLO}Operacion cancelada.${RESET}"
        sleep 1
        return 1
    fi

    if ! letra_a_indice "$opcion"; then
        echo -e "${ROJO}Seleccion no valida.${RESET}"
        sleep 1
        return 1
    fi

    ARCHIVO_SELECCIONADO="${BACKUPS[$INDICE_ELEGIDO]}"
    NOMBRE_SELECCIONADO=$(basename "$ARCHIVO_SELECCIONADO")
    return 0
}

restaurar_backup_accion() {
    clear
    echo -e "${CIAN}--------------------------------- RESTAURACION DE BACKUP ---------------------------------${RESET}"
    echo -e "${ROJO}                     ATENCION: USA ESTA FUNCION CON CUIDADO${RESET}"
    echo -e "${ROJO} Para dejar tu maquina arcade como salio de fabrica, selecciona el backup ARCADES RETROAL${RESET}"
    echo ""
    echo -e "${AMARILLO}Al realizar una restauracion es muy posible que pierdas configuraciones${RESET}"
    echo -e "${AMARILLO}que hayas creado o modificado, asi como las partidas guardadas y los perfiles${RESET}"
    echo -e "${AMARILLO}que tenias (los perfiles se dejan exactamente como estaban en el backup)${RESET}"
    echo ""

    esperar_enter_15s || return 0

    seleccionar_backup "RESTAURAR" "Elige una letra (A-Z) o 0 para cancelar: " || return

    local confirma tar_pid
    echo ""
    echo -e "${BLANCO}Vas a restaurar: ${NOMBRE_SELECCIONADO}${RESET}"
    echo -e "${AMARILLO}Esto sobrescribira los archivos actuales en /userdata con los del respaldo.${RESET}"
    read -r -p "¿Confirmas la restauracion? (s/N): " confirma
    case "$confirma" in
        [sS]|[sS][iI])
            echo -en "${CIAN}Restaurando en /userdata${RESET}"
            rm -rf "/userdata/system/configs/lr-mame/custom"
            # Solo si el backup incluye perfiles: se limpian los actuales para que queden exactamente los del backup
            if tar -tzf "$ARCHIVO_SELECCIONADO" 2>/dev/null | grep -q '^\(\./\)\?perfiles/'; then
                rm -rf /userdata/perfiles
            fi
            tar -xzf "$ARCHIVO_SELECCIONADO" -C /userdata &
            tar_pid=$!

            mostrar_progreso_pid "$tar_pid" "sin_espacio"

            if wait "$tar_pid"; then
                echo -e "${BLANCO}Restauracion completada con exito.${RESET}"
                echo -e "${AMARILLO}Consejo: reinicia EmulationStation o Batocera para aplicar todos los cambios.${RESET}"
                echo ""
            else
                echo -e "${ROJO}Error: ocurrio un problema durante la restauracion.${RESET}"
                echo ""
            fi
            read -r -p "Presiona [Enter] para continuar..."
            ;;
        *)
            echo -e "${AMARILLO}Restauracion cancelada.${RESET}"
            sleep 1
            ;;
    esac
}

borrar_backup_accion() {
    seleccionar_backup "BORRAR" "Elige la letra (A-Z) del backup a borrar o 0 para cancelar: " || return

    local confirma
    if [ "$NOMBRE_SELECCIONADO" = "$BACKUP_PROTEGIDO" ]; then
        local clave_ingresada=""
        echo ""
        echo -e "${ROJO}El backup "${BACKUP_PROTEGIDO}" esta protegido.${RESET}"
        read -r -p "Introduce la clave para desbloquear y presiona ENTER (o pulsa ENTER para cancelar): " clave_ingresada
        if [ "$clave_ingresada" != "$CLAVE_BORRADO_PROTEGIDO" ]; then
            echo -e "${AMARILLO}Borrado cancelado.${RESET}"
            sleep 1
            return
        fi
    fi

    echo ""
    echo -e "${ROJO}Vas a eliminar permanentemente: ${BLANCO}${NOMBRE_SELECCIONADO}${RESET}"
    read -r -p "¿Estas seguro de que quieres borrar este backup? (s/N): " confirma
    case "$confirma" in
        [sS]|[sS][iI])
            if rm -f "$ARCHIVO_SELECCIONADO"; then
                echo -e "${BLANCO}Backup eliminado correctamente.${RESET}"
                echo ""
            else
                echo -e "${ROJO}Error: no se pudo eliminar el archivo.${RESET}"
                echo ""
            fi
            read -r -p "Presiona [Enter] para continuar..."
            ;;
        *)
            echo -e "${AMARILLO}Borrado cancelado.${RESET}"
            sleep 1
            ;;
    esac
}

imprimir_menu_principal() {
    clear
	echo -e "${CIAN}--------------- GESTOR DE  BACKUPS V1.0 ---------------${RESET}"
    echo -e "${CIAN}------------------- MENU PRINCIPAL -------------------${RESET}"
    echo -e "  ${AMARILLO}[1]${RESET} ${BLANCO}CREAR BACKUP${RESET}"
    echo -e "  ${AMARILLO}[2]${RESET} ${BLANCO}RESTAURAR BACKUP${RESET}"
    echo -e "  ${AMARILLO}[3]${RESET} ${BLANCO}BORRAR BACKUP${RESET}"
    echo -e "  ${AMARILLO}[4]${RESET} ${BLANCO}SALIR${RESET}"
    echo -e "${CIAN}------------------------------------------------------${RESET}"
    echo -e "${AMARILLO}Si no entras en una opcion en 30 segundos, se cerrara.${RESET}"
    echo ""
}

leer_opcion_menu_principal() {
    local prompt="$1"
    local timeout_seg="$2"
    local tecla=""

    echo -en "$prompt"

    if ! IFS= read -r -n 1 -t "$timeout_seg" tecla; then
        return 2
    fi

    if [ -z "$tecla" ] || [ "$tecla" = $'\r' ] || [ "$tecla" = $'\n' ]; then
        echo ""
        OPCION_PRINCIPAL=""
        return 0
    fi

    if [ "$tecla" = $'\x7f' ] || [ "$tecla" = $'\x08' ]; then
        OPCION_PRINCIPAL=""
        return 1
    fi

    OPCION_PRINCIPAL="$tecla"
    return 1
}

# ==============================================================================
# --- MENU PRINCIPAL: CREAR / RESTAURAR / BORRAR / SALIR (V10) ---
# ==============================================================================
while true; do
    imprimir_menu_principal

    OPCION_PRINCIPAL=""
    leer_opcion_menu_principal "Elige una opcion [1-4] y presiona ENTER: " 30
    rc=$?

    if [ "$rc" -eq 2 ]; then
        echo ""
        echo -e "${ROJO}Tiempo de espera agotado (30s). Cerrando el script...${RESET}"
        sleep 1
        clear
        exit 0
    fi

    if [ "$rc" -eq 1 ]; then
        imprimir_menu_principal
        read -r -e -i "$OPCION_PRINCIPAL" -p "Elige una opcion [1-4] y presiona ENTER: " OPCION_PRINCIPAL
    fi

    case "$OPCION_PRINCIPAL" in
        1)
            crear_backup
            ;;
        2)
            restaurar_backup_accion
            ;;
        3)
            borrar_backup_accion
            ;;
        4)
            clear
            break
            ;;
        *)
            echo -e "${ROJO}Opcion no valida. Elige 1, 2, 3 o 4.${RESET}"
            sleep 1
            ;;
    esac
done

# ==============================================================================
# --- PAUSA FINAL ---
# ==============================================================================
pausa_salida
exit 0

<?php
// Utilidades comunes del Gestor Batocera: BD SQLite, respuestas JSON, sesión y ficheros de descargas.

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-cache, no-store, must-revalidate');
header('X-Content-Type-Options: nosniff');

require_once __DIR__ . '/html.php';

const SECCIONES = ['ports', 'scripts', 'servicios'];

// Cualquier fallo de PHP se devuelve como JSON para que el frontend pueda mostrarlo.
set_exception_handler(function (Throwable $e) {
    echo json_encode(['error' => 'Error interno: ' . $e->getMessage(), 'status' => 500], JSON_UNESCAPED_UNICODE);
});
register_shutdown_function(function () {
    $err = error_get_last();
    if ($err && in_array($err['type'], [E_ERROR, E_PARSE, E_CORE_ERROR, E_COMPILE_ERROR], true) && !headers_sent()) {
        echo json_encode(['error' => 'Error PHP: ' . $err['message'], 'status' => 500], JSON_UNESCAPED_UNICODE);
    }
});

function ok($data): void {
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

// Web Station sustituye cualquier respuesta >=400 por su página de error en HTML,
// así que se responde siempre 200 y el código real va dentro del JSON.
function fail(string $msg, int $code = 400): void {
    echo json_encode(['error' => $msg, 'status' => $code], JSON_UNESCAPED_UNICODE);
    exit;
}

function bodyJson(): array {
    $data = json_decode(file_get_contents('php://input'), true);
    return is_array($data) ? $data : [];
}

function db(): PDO {
    static $db = null;
    if ($db) return $db;
    $dir = __DIR__ . '/../data';
    if (!is_dir($dir)) mkdir($dir, 0775, true);
    $db = new PDO('sqlite:' . $dir . '/gestor.sqlite');
    $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
    $db->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);
    $db->exec('CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario TEXT NOT NULL UNIQUE,
        clave_hash TEXT NOT NULL
    )');
    $db->exec('CREATE TABLE IF NOT EXISTS intentos_login (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ip TEXT NOT NULL,
        momento INTEGER NOT NULL
    )');
    $db->exec('CREATE TABLE IF NOT EXISTS elementos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        seccion TEXT NOT NULL,
        titulo TEXT NOT NULL,
        resumen TEXT NOT NULL DEFAULT "",
        fichero TEXT NOT NULL,
        orden INTEGER NOT NULL DEFAULT 0,
        creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )');
    // Migración: columna de versión añadida después de crear la tabla
    $cols = array_column($db->query('PRAGMA table_info(elementos)')->fetchAll(), 'name');
    if (!in_array('version', $cols, true)) $db->exec('ALTER TABLE elementos ADD COLUMN version TEXT NOT NULL DEFAULT ""');
    // Rango de versiones de Batocera (número mayor, ej. 43) para las que es válido; vacío = sin límite
    foreach (['bat_desde', 'bat_hasta'] as $c) {
        if (!in_array($c, $cols, true)) $db->exec("ALTER TABLE elementos ADD COLUMN $c TEXT NOT NULL DEFAULT ''");
    }
    $db->exec('CREATE TABLE IF NOT EXISTS tutoriales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        titulo TEXT NOT NULL,
        enlace TEXT NOT NULL,
        orden INTEGER NOT NULL DEFAULT 0,
        creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )');
    $db->exec('CREATE TABLE IF NOT EXISTS avisos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        titulo TEXT NOT NULL,
        enlace TEXT NOT NULL,
        orden INTEGER NOT NULL DEFAULT 0,
        activo INTEGER NOT NULL DEFAULT 1,
        creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )');
    $db->exec('CREATE TABLE IF NOT EXISTS documentacion (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        titulo TEXT NOT NULL,
        fichero TEXT NOT NULL UNIQUE,
        orden INTEGER NOT NULL DEFAULT 0,
        activo INTEGER NOT NULL DEFAULT 1,
        creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )');
    $db->exec('CREATE TABLE IF NOT EXISTS ajustes (
        clave TEXT PRIMARY KEY,
        valor TEXT NOT NULL DEFAULT ""
    )');
    // Fecha opcional del aviso (YYYY-MM-DD), editable desde el panel
    $c = array_column($db->query('PRAGMA table_info(avisos)')->fetchAll(), 'name');
    if (!in_array('fecha_aviso', $c, true)) $db->exec('ALTER TABLE avisos ADD COLUMN fecha_aviso TEXT NOT NULL DEFAULT ""');
    // Días de vigencia desde fecha_aviso; vacío = 0
    if (!in_array('dias_vigencia', $c, true)) $db->exec('ALTER TABLE avisos ADD COLUMN dias_vigencia INTEGER NOT NULL DEFAULT 0');
    // Rango de versiones de Batocera del aviso (vacío = sin límite)
    foreach (['bat_desde', 'bat_hasta'] as $col) {
        if (!in_array($col, $c, true)) $db->exec("ALTER TABLE avisos ADD COLUMN $col TEXT NOT NULL DEFAULT ''");
    }
    // Migración: activo=0 oculta el elemento de la API pública
    foreach (['elementos', 'tutoriales'] as $t) {
        $c = array_column($db->query("PRAGMA table_info($t)")->fetchAll(), 'name');
        if (!in_array('activo', $c, true)) $db->exec("ALTER TABLE $t ADD COLUMN activo INTEGER NOT NULL DEFAULT 1");
    }
    sembrar($db);
    return $db;
}

// Datos iniciales: usuario de acceso, los 3 ports actuales y los tutoriales de tutoriales.php.
function sembrar(PDO $db): void {
    if (!(int) $db->query('SELECT COUNT(*) FROM usuarios')->fetchColumn()) {
        $db->prepare('INSERT INTO usuarios (usuario, clave_hash) VALUES (?, ?)')
           ->execute(['pedro', password_hash('retroal', PASSWORD_DEFAULT)]);
    }
    if (!(int) $db->query('SELECT COUNT(*) FROM elementos')->fetchColumn()) {
        $ports = [
            ['Torneos', 'Instala en Batocera las colecciones de torneos de Arcades Retroal: "- WEB TORNEOS -" abre la web de torneos en Firefox modo kiosco (la palanca hace de ratón, con leyenda de botones) y "- ULTIMOS RECORDS -" muestra en pantalla los récords de Torneito, Reto y Supertorneos junto a la clasificación general, con caché y refresco automático cada 10 minutos. Crea la colección "Torneos" en EmulationStation y añade sus juegos.', 'torneos.rar'],
            ['Tutoriales', 'Port "- TUTORIALES -": muestra la lista de vídeos tutoriales de las arcades con sus miniaturas y los reproduce en streaming (720p máx., sin descargarlos y sin navegador), manejado con el mando. Incluye mpv, yt-dlp y deno, e instalador automático.', 'tutoriales.rar'],
            ['Grabaciones partidas', 'Port "- GRABACIONES -": lista las grabaciones de partidas guardadas en Batocera agrupadas por juego (con su logo y nombre), con una tira de miniaturas con fecha y duración por juego. Permite reproducirlas con mpv y eliminar vídeos con confirmación. Funciona sin internet.', 'grabaciones.rar'],
        ];
        $st = $db->prepare('INSERT INTO elementos (seccion, titulo, resumen, fichero, orden) VALUES ("ports", ?, ?, ?, ?)');
        foreach ($ports as $i => $p) $st->execute([$p[0], $p[1], $p[2], $i + 1]);
    }
    if (!(int) $db->query('SELECT COUNT(*) FROM tutoriales')->fetchColumn()) {
        $videos = [
            ['_qjloNRrgwE', 'Como desembalar tu nueva arcade'],
            ['1chM6odHpTA', 'Accesorios y Extras de nuestras arcades'],
            ['cqnaU_HCGV0', 'Puesta en marcha de la arcade'],
            ['mCMVruNZaR0', 'Actualizaciones de Batocera... Mira antes este vídeo'],
            ['baQfcZh2HQ0', 'Controles básicos de la máquina arcade'],
            ['KFMO2zioLIQ', 'Controles básicos para los juegos'],
            ['4mp12us_ZEE', 'Función analógica/digital de los joysticks en las arcades'],
            ['HF2ZGvdTcOM', 'Activar Wi-Fi en la arcade (y como añadir juegos)'],
            ['ZGp3oDmwFyg', 'Como añadir juegos a la arcade desde un pendrive o disco duro'],
            ['pe4wHC2AsIs', 'Como usar los gamepads (mandos inalámbricos) en la arcade'],
            ['inpfQgt0IBk', 'Activar modo restringido/niños'],
            ['EsIlbllJcls', 'Ajustes gráficos avanzados para los juegos'],
            ['mCuhg7oblvA', 'Juegos de pinball en la arcade'],
            ['cvwJR1qJM9I', 'Juegos Multidisco'],
            ['XxsJE_9g9r0', 'Juegos de pistola'],
            ['yphjI5ko7HM', 'Marquesina digital'],
            ['9gldKY_s0Xk', 'Scrapear juegos - Descargar portadas, videos... de los juegos'],
            ['iU7-Yok3iG4', 'Activar Kodi en la arcade'],
            ['9r4DOgUTd7s', 'Duplicar pantalla y salida de audio'],
            ['LyyHWn2trS0', 'Volver a configurar los gamepads'],
            ['Hp7lvhq2zT0', 'Volver a configurar los joysticks'],
            ['uZGZo0SAAwg', 'Como entrar a Windows 11'],
            ['npYS8mQxKsw', 'Windows 11 & Teknoparrot'],
        ];
        $st = $db->prepare('INSERT INTO tutoriales (titulo, enlace, orden) VALUES (?, ?, ?)');
        foreach ($videos as $i => $v) $st->execute([$v[1], 'https://www.youtube.com/watch?v=' . $v[0], $i + 1]);
    }
}

function iniciarSesion(): void {
    if (session_status() === PHP_SESSION_ACTIVE) return;
    $https = !empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off';
    session_name('gestor_batocera');
    session_set_cookie_params(['lifetime' => 0, 'path' => '/', 'secure' => $https, 'httponly' => true, 'samesite' => 'Lax']);
    session_start();
}

function requerirLogin(): void {
    iniciarSesion();
    if (empty($_SESSION['usuario'])) fail('No autorizado', 401);
}

// Carpeta física de descargas de una sección (null si no existe).
function carpetaDescargas(string $seccion): ?string {
    if (!in_array($seccion, SECCIONES, true)) return null;
    $dir = realpath(__DIR__ . '/../descargas/' . $seccion);
    return $dir !== false ? $dir : null;
}

// Carpeta de los PDF de documentación (puede no existir todavía).
function carpetaDocumentacion(): string {
    return __DIR__ . '/../descargas/documentacion';
}

// Sirve un PDF como descarga (nombre de fichero ya validado).
function enviarPdf(string $ruta): void {
    header_remove('Content-Type');
    header('Content-Type: application/pdf');
    header('Content-Disposition: attachment; filename="' . basename($ruta) . '"');
    header('Content-Length: ' . filesize($ruta));
    readfile($ruta);
    exit;
}

// Nombre de fichero seguro: sin rutas, sin ".." y sin ficheros ocultos.
function ficheroSeguro(string $f): bool {
    return $f !== '' && strlen($f) <= 200 && preg_match('/^[A-Za-z0-9][A-Za-z0-9._ ()\-]*$/', $f) === 1 && strpos($f, '..') === false;
}

// Devuelve el nombre real del fichero: el indicado tal cual o, si no existe, el que coincida sin extensión.
function resolverFichero(string $seccion, string $f): ?string {
    $dir = carpetaDescargas($seccion);
    if ($dir === null || !ficheroSeguro($f)) return null;
    if (is_file($dir . DIRECTORY_SEPARATOR . $f)) return $f;
    foreach (archivosDeSeccion($seccion) as $a) {
        if (strcasecmp(pathinfo($a, PATHINFO_FILENAME), $f) === 0) return $a;
    }
    return null;
}

function ficheroExiste(string $seccion, string $f): bool {
    return resolverFichero($seccion, $f) !== null;
}

// Retroal ToolBox: versión publicada (tabla ajustes) y rar en descargas/ (también se admite el nombre retoal_toolbox.rar).
function versionToolbox(PDO $db): string {
    $st = $db->prepare('SELECT valor FROM ajustes WHERE clave = "toolbox_version"');
    $st->execute();
    return (string) ($st->fetchColumn() ?: '');
}

function toolboxActivo(PDO $db): bool {
    $st = $db->prepare('SELECT valor FROM ajustes WHERE clave = "toolbox_activo"');
    $st->execute();
    return $st->fetchColumn() !== '0';
}

function rutaToolbox(): ?string {
    $dir = realpath(__DIR__ . '/../descargas');
    if ($dir === false) return null;
    foreach (['retroal_toolbox.rar', 'retoal_toolbox.rar'] as $n) {
        if (is_file($dir . DIRECTORY_SEPARATOR . $n)) return $dir . DIRECTORY_SEPARATOR . $n;
    }
    return null;
}

function archivosDeSeccion(string $seccion): array {
    $dir = carpetaDescargas($seccion);
    if ($dir === null) return [];
    $out = [];
    foreach (scandir($dir) as $f) {
        if ($f[0] !== '.' && is_file($dir . DIRECTORY_SEPARATOR . $f)) $out[] = $f;
    }
    sort($out, SORT_NATURAL | SORT_FLAG_CASE);
    return $out;
}

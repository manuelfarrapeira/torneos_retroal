<?php
// CRUD de ports, scripts, servicios, tutoriales y avisos (requiere sesión).
//   GET  admin.php?seccion=<ports|scripts|servicios|tutoriales|avisos>  -> lista
//   POST admin.php {seccion, accion: "guardar", id?, ...campos}       -> crea o edita
//   POST admin.php {seccion, accion: "borrar", id}                    -> elimina el registro (no el fichero)
require __DIR__ . '/common.php';
requerirLogin();

$db = db();
$b = $_SERVER['REQUEST_METHOD'] === 'POST' ? bodyJson() : [];
$seccion = (string) ($_GET['seccion'] ?? $b['seccion'] ?? '');
// tutoriales y avisos comparten lógica: solo título + enlace de YouTube, cada uno en su tabla
$esTutorial = in_array($seccion, ['tutoriales', 'avisos'], true);

// Descarga directa desde el panel (requiere sesión; funciona aunque el elemento no esté activo).
function enviarFichero(string $ruta): void {
    header_remove('Content-Type');
    header('Content-Type: application/octet-stream');
    header('Content-Disposition: attachment; filename="' . basename($ruta) . '"');
    header('Content-Length: ' . filesize($ruta));
    readfile($ruta);
    exit;
}

if ($seccion === 'toolbox') {
    if (isset($_GET['descargar'])) {
        $ruta = rutaToolbox();
        if ($ruta === null) fail('El fichero no existe en descargas/', 404);
        enviarFichero($ruta);
    }
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        if (($b['accion'] ?? '') === 'activar') {
            $db->prepare('INSERT INTO ajustes (clave, valor) VALUES ("toolbox_activo", ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor')->execute([empty($b['activo']) ? '0' : '1']);
            ok(['ok' => true]);
        }
        if (($b['accion'] ?? '') !== 'guardar') fail('Acción no válida');
        $version = strtoupper(trim((string) ($b['version'] ?? '')));
        if (!preg_match('/^V[0-9]{1,8}$/', $version)) fail('La versión debe ser V seguida de un número (ej. V1)');
        $db->prepare('INSERT INTO ajustes (clave, valor) VALUES ("toolbox_version", ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor')->execute([$version]);
        ok(['ok' => true]);
    }
    $ruta = rutaToolbox();
    ok(['version' => versionToolbox($db), 'activo' => toolboxActivo($db), 'fichero' => $ruta ? basename($ruta) : '', 'existe' => $ruta !== null]);
}

// Copias de la base de datos en data/copias (data/ ya está protegida por .htaccess, la descarga solo se hace por aquí).
if ($seccion === 'copias') {
    date_default_timezone_set('Europe/Madrid');
    $dirCopias = __DIR__ . '/../data/copias';
    $patron = '/^gestor_[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}\.sqlite$/';
    $rutaCopia = function (string $n) use ($dirCopias, $patron): string {
        if (!preg_match($patron, $n) || !is_file($dirCopias . '/' . $n)) fail('La copia no existe', 404);
        return $dirCopias . '/' . $n;
    };
    if (isset($_GET['descargar'])) enviarFichero($rutaCopia((string) $_GET['descargar']));
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $acc = $b['accion'] ?? '';
        if ($acc === 'crear') {
            if (!is_dir($dirCopias) && !mkdir($dirCopias, 0775, true)) fail('No se pudo crear data/copias', 500);
            $destino = $dirCopias . '/gestor_' . date('Y-m-d_H-i-s') . '.sqlite';
            if (is_file($destino)) fail('Ya existe una copia de este segundo, inténtalo de nuevo');
            try {
                $db->exec('VACUUM INTO ' . $db->quote($destino));
            } catch (Throwable $e) {
                if (!copy(__DIR__ . '/../data/gestor.sqlite', $destino)) fail('No se pudo crear la copia', 500);
            }
            ok(['ok' => true, 'fichero' => basename($destino)]);
        }
        if ($acc === 'borrar') {
            if (!unlink($rutaCopia((string) ($b['fichero'] ?? '')))) fail('No se pudo borrar la copia', 500);
            ok(['ok' => true]);
        }
        fail('Acción no válida');
    }
    $items = [];
    foreach (is_dir($dirCopias) ? scandir($dirCopias) : [] as $f) {
        if (!preg_match($patron, $f)) continue;
        $items[] = ['fichero' => $f, 'tamano' => filesize($dirCopias . '/' . $f)];
    }
    usort($items, fn($a, $c) => strcmp($c['fichero'], $a['fichero']));
    ok(['items' => $items]);
}

if (!$esTutorial && !in_array($seccion, SECCIONES, true)) fail('Sección no válida');

if ($_SERVER['REQUEST_METHOD'] === 'GET' && isset($_GET['descargar']) && !$esTutorial) {
    $st = $db->prepare('SELECT fichero FROM elementos WHERE seccion = ? AND id = ?');
    $st->execute([$seccion, (int) $_GET['descargar']]);
    $fichero = $st->fetchColumn();
    $real = $fichero !== false ? resolverFichero($seccion, (string) $fichero) : null;
    if ($real === null) fail('El fichero no existe en descargas/' . $seccion, 404);
    enviarFichero(carpetaDescargas($seccion) . DIRECTORY_SEPARATOR . $real);
}

if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    if ($esTutorial) {
        $extraCol = $seccion === 'avisos' ? ', fecha_aviso, dias_vigencia, bat_desde, bat_hasta' : '';
        $filas = $db->query("SELECT id, titulo, enlace, orden, activo$extraCol FROM $seccion ORDER BY orden, id")->fetchAll();
        ok(['items' => $filas]);
    }
    $st = $db->prepare('SELECT id, titulo, resumen, fichero, version, bat_desde, bat_hasta, orden, activo FROM elementos WHERE seccion = ? ORDER BY orden, id');
    $st->execute([$seccion]);
    $filas = $st->fetchAll();
    foreach ($filas as &$f) {
        $f['existe'] = ficheroExiste($seccion, $f['fichero']);
        $f['resumen_vista'] = resumenParaVista($f['resumen']);
    }
    ok(['items' => $filas, 'archivos' => archivosDeSeccion($seccion)]);
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') fail('Método no permitido', 405);

$accion = $b['accion'] ?? '';
$id = (int) ($b['id'] ?? 0);
$tabla = $esTutorial ? $seccion : 'elementos';
$extra = $esTutorial ? '' : ' AND seccion = ' . $db->quote($seccion);

if ($accion === 'borrar') {
    $db->prepare("DELETE FROM $tabla WHERE id = ?$extra")->execute([$id]);
    ok(['ok' => true]);
}
if ($accion === 'activar') {
    $db->prepare("UPDATE $tabla SET activo = ? WHERE id = ?$extra")->execute([empty($b['activo']) ? 0 : 1, $id]);
    ok(['ok' => true]);
}
if ($accion === 'previsualizar') ok(['html' => resumenParaVista((string) ($b['resumen'] ?? ''))]);
if ($accion !== 'guardar') fail('Acción no válida');

$titulo = trim((string) ($b['titulo'] ?? ''));
$orden = (int) ($b['orden'] ?? 0);
if ($titulo === '' || mb_strlen($titulo) > 120) fail('El título es obligatorio (máx. 120 caracteres)');

$desde = trim((string) ($b['bat_desde'] ?? ''));
$hasta = trim((string) ($b['bat_hasta'] ?? ''));
foreach ([$desde, $hasta] as $v) {
    if ($v !== '' && !preg_match('/^[0-9]{1,3}$/', $v)) fail('Las versiones de Batocera deben ser un número (ej. 41)');
}
if ($desde !== '' && $hasta !== '' && (int) $desde > (int) $hasta) fail('"Desde" no puede ser mayor que "Hasta"');

if ($esTutorial) {
    $enlace = trim((string) ($b['enlace'] ?? ''));
    $u = parse_url($enlace);
    $host = strtolower($u['host'] ?? '');
    $hostsYoutube = ['youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be'];
    if (!in_array($u['scheme'] ?? '', ['http', 'https'], true) || !in_array($host, $hostsYoutube, true)) {
        fail('El enlace debe ser una URL de YouTube (youtube.com o youtu.be)');
    }
    $campos = [$titulo, $enlace, $orden];
    $setExtra = $colExtra = $valExtra = '';
    if ($seccion === 'avisos') {
        $fecha = trim((string) ($b['fecha_aviso'] ?? ''));
        $d = DateTime::createFromFormat('!Y-m-d', $fecha);
        if ($fecha !== '' && (!$d || $d->format('Y-m-d') !== $fecha)) fail('La fecha del aviso no es válida');
        $dias = trim((string) ($b['dias_vigencia'] ?? ''));
        if ($dias !== '' && !preg_match('/^[0-9]{1,4}$/', $dias)) fail('Los días de vigencia deben ser un número entero (vacío = 0)');
        array_push($campos, $fecha, (int) $dias, $desde, $hasta);
        $setExtra = ', fecha_aviso = ?, dias_vigencia = ?, bat_desde = ?, bat_hasta = ?';
        $colExtra = ', fecha_aviso, dias_vigencia, bat_desde, bat_hasta';
        $valExtra = ', ?, ?, ?, ?';
    }
    if ($id) {
        $db->prepare("UPDATE $tabla SET titulo = ?, enlace = ?, orden = ?$setExtra WHERE id = ?")->execute([...$campos, $id]);
    } else {
        $db->prepare("INSERT INTO $tabla (titulo, enlace, orden$colExtra) VALUES (?, ?, ?$valExtra)")->execute($campos);
        $id = (int) $db->lastInsertId();
    }
    ok(['ok' => true, 'id' => $id]);
}

$resumen = trim((string) ($b['resumen'] ?? ''));
if (esHtml($resumen)) $resumen = sanitizarHtml($resumen);
$fichero = trim((string) ($b['fichero'] ?? ''));
$version = strtoupper(trim((string) ($b['version'] ?? '')));
if ($version !== '' && !preg_match('/^V[0-9]{1,8}$/', $version)) fail('La versión debe ser V seguida de un número (ej. V1)');
if (mb_strlen($resumen) > 6000) fail('El resumen es demasiado largo (máx. 6000 caracteres)');
if ($fichero === '') fail('El nombre del fichero es obligatorio');
if (!ficheroSeguro($fichero)) fail('Nombre de fichero no válido (sin rutas ni caracteres raros)');
if (!ficheroExiste($seccion, $fichero)) fail("El fichero '$fichero' no existe en descargas/$seccion (súbelo antes por FTP)");

if ($id) {
    $db->prepare('UPDATE elementos SET titulo = ?, resumen = ?,     fichero = ?, version = ?, bat_desde = ?, bat_hasta = ?, orden = ? WHERE id = ? AND seccion = ?')
           ->execute([$titulo, $resumen, $fichero, $version, $desde, $hasta, $orden, $id, $seccion]);
} else {
        $db->prepare('INSERT INTO elementos (seccion, titulo, resumen, fichero, version, bat_desde, bat_hasta, orden) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
           ->execute([$seccion, $titulo, $resumen, $fichero, $version, $desde, $hasta, $orden]);
    $id = (int) $db->lastInsertId();
}
ok(['ok' => true, 'id' => $id]);

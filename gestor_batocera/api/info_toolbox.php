<?php
// API pública de Retroal ToolBox.
//   GET info_toolbox.php                -> {version, enlace}
//   GET info_toolbox.php?descargar=1    -> descarga retroal_toolbox.rar (carpeta descargas/)
require __DIR__ . '/common.php';

if ($_SERVER['REQUEST_METHOD'] !== 'GET') fail('Método no permitido', 405);

$db = db();
$version = versionToolbox($db);
$ruta = rutaToolbox();
if (!toolboxActivo($db) || $version === '' || $ruta === null) fail('Retroal ToolBox no está publicado', 404);

if (isset($_GET['descargar'])) {
    header_remove('Content-Type');
    header('Content-Type: application/octet-stream');
    header('Content-Disposition: attachment; filename="' . basename($ruta) . '"');
    header('Content-Length: ' . filesize($ruta));
    readfile($ruta);
    exit;
}

$esquema = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http';
ok([
    'version' => $version,
    'enlace' => $esquema . '://' . $_SERVER['HTTP_HOST'] . $_SERVER['SCRIPT_NAME'] . '?descargar=1',
]);

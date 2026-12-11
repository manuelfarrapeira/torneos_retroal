<?php
// Lista los ports de Batocera descargables (JSON) y sirve sus ficheros .rar.
//   GET info_ports.php                 -> [{id, titulo, resumen, enlace}, ...]
//   GET info_ports.php?descargar=<id>  -> descarga el .rar
require __DIR__ . '/helpers.php';

$ports = [
    [
        'id' => 'torneos',
        'titulo' => 'Torneos',
        'resumen' => 'Instala en Batocera las colecciones de torneos de Arcades Retroal: "- WEB TORNEOS -" abre la web de torneos en Firefox modo kiosco (la palanca hace de ratón, con leyenda de botones) y "- ULTIMOS RECORDS -" muestra en pantalla los récords de Torneito, Reto y Supertorneos junto a la clasificación general, con caché y refresco automático cada 10 minutos. Crea la colección "Torneos" en EmulationStation.',
        'fichero' => 'torneos.rar',
    ],
    [
        'id' => 'tutoriales',
        'titulo' => 'Tutoriales',
        'resumen' => 'Port "- TUTORIALES -": muestra la lista de vídeos tutoriales de las arcades con sus miniaturas y los reproduce en streaming (720p máx., sin descargarlos y sin navegador), manejado con el mando. Incluye mpv, yt-dlp y deno, e instalador automático.',
        'fichero' => 'tutoriales.rar',
    ],
    [
        'id' => 'grabaciones',
        'titulo' => 'Grabaciones partidas',
        'resumen' => 'Port "- GRABACIONES -": lista las grabaciones de partidas guardadas en Batocera agrupadas por juego (con su logo y nombre), con una tira de miniaturas con fecha y duración por juego. Permite reproducirlas con mpv y eliminar vídeos con confirmación. Funciona sin internet.',
        'fichero' => 'grabaciones.rar',
    ],
];

// Carpeta con los .rar: junto al API en producción o port/descargas en el repo.
function carpetaDescargas(): ?string {
    foreach ([__DIR__ . '/../descargas', __DIR__ . '/../../port/descargas'] as $c) {
        if (is_dir($c)) return realpath($c);
    }
    return null;
}

$dir = carpetaDescargas();

if (isset($_GET['descargar'])) {
    foreach ($ports as $p) {
        if ($p['id'] === $_GET['descargar']) {
            $ruta = $dir ? $dir . DIRECTORY_SEPARATOR . $p['fichero'] : null;
            if (!$ruta || !is_file($ruta)) fail('Fichero no disponible', 404);
            header_remove('Content-Type');
            header('Content-Type: application/vnd.rar');
            header('Content-Disposition: attachment; filename="' . $p['fichero'] . '"');
            header('Content-Length: ' . filesize($ruta));
            readfile($ruta);
            exit;
        }
    }
    fail('Port no encontrado', 404);
}

$esquema = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http';
$base = $esquema . '://' . $_SERVER['HTTP_HOST'] . rtrim(dirname($_SERVER['SCRIPT_NAME']), '/\\') . '/info_ports.php';

$out = [];
foreach ($ports as $p) {
    $out[] = [
        'id' => $p['id'],
        'titulo' => $p['titulo'],
        'resumen' => $p['resumen'],
        'enlace' => $base . '?descargar=' . $p['id'],
    ];
}
ok($out);

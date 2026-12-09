<?php
// Endpoint de solo lectura con los tutoriales (vídeos de YouTube) de las arcades.
require __DIR__ . '/helpers.php';

// Fuente: https://www.youtube.com/playlist?list=PLRhfxeZllwe8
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

if ($_SERVER['REQUEST_METHOD'] !== 'GET') {
    fail('Método no permitido', 405);
}

success(array_map(
    fn($v) => ['titulo' => $v[1], 'enlace' => 'https://www.youtube.com/watch?v=' . $v[0]],
    $videos
));

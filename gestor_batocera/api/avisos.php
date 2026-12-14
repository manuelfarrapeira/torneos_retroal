<?php
// API pública de solo lectura con los avisos: [{titulo, enlace}, ...]
require __DIR__ . '/common.php';

if ($_SERVER['REQUEST_METHOD'] !== 'GET') fail('Método no permitido', 405);

ok(db()->query('SELECT titulo, enlace FROM avisos WHERE activo = 1 ORDER BY orden, id')->fetchAll());

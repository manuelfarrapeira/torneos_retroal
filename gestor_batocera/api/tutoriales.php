<?php
// API pública de solo lectura con los tutoriales: [{titulo, enlace}, ...]
require __DIR__ . '/common.php';

if ($_SERVER['REQUEST_METHOD'] !== 'GET') fail('Método no permitido', 405);

ok(db()->query('SELECT titulo, enlace FROM tutoriales WHERE activo = 1 ORDER BY orden, id')->fetchAll());

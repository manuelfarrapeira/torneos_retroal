<?php
// Endpoint de solo lectura: todos los juegos con los parámetros de puntuación
// que tiene cada uno y su tipo (numero, tiempo, texto).
// GET /api/juegos_parametros.php            -> todos los juegos
// GET /api/juegos_parametros.php?id=5       -> un solo juego

require __DIR__ . '/helpers.php';

if ($_SERVER['REQUEST_METHOD'] !== 'GET') {
    fail('Método no permitido', 405);
}

try {
    $db = getDb();
    $id = isset($_GET['id']) ? (int) $_GET['id'] : null;

    // URL base pública (la carpeta que contiene /api y /uploads)
    $https = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off')
        || ($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https';
    $base = ($https ? 'https' : 'http') . '://' . ($_SERVER['HTTP_HOST'] ?? 'localhost')
        . rtrim(dirname(dirname($_SERVER['SCRIPT_NAME'] ?? '/api/x.php')), '/\\');

    $stmt = $db->prepare('
        SELECT id, nombre, rom, logo FROM juegos
        WHERE (:id IS NULL OR id = :id2)
        ORDER BY nombre COLLATE NOCASE ASC
    ');
    $stmt->bindValue(':id', $id, $id === null ? PDO::PARAM_NULL : PDO::PARAM_INT);
    $stmt->bindValue(':id2', $id, $id === null ? PDO::PARAM_NULL : PDO::PARAM_INT);
    $stmt->execute();
    $juegos = $stmt->fetchAll();

    if ($id !== null && !$juegos) {
        fail('Juego no encontrado', 404);
    }

    $stmt = $db->query('
        SELECT jp.juego_id, pa.id AS parametro_id, pa.nombre, pa.tipo,
               jp.orden, jp.es_ranking, jp.orden_ranking, jp.direccion
        FROM juego_parametros jp
        JOIN parametros pa ON pa.id = jp.parametro_id
        ORDER BY jp.juego_id, jp.orden, jp.id
    ');
    $porJuego = [];
    foreach ($stmt->fetchAll() as $p) {
        $porJuego[(int) $p['juego_id']][] = [
            'id'            => (int) $p['parametro_id'],
            'nombre'        => $p['nombre'],
            'tipo'          => $p['tipo'],
            'orden'         => (int) $p['orden'],
            'es_ranking'    => (bool) $p['es_ranking'],
            'orden_ranking' => $p['orden_ranking'] === null ? null : (int) $p['orden_ranking'],
            'direccion'     => $p['direccion'],
        ];
    }

    $resultado = array_map(fn($j) => [
        'id'         => (int) $j['id'],
        'nombre'     => $j['nombre'],
        'rom'        => $j['rom'],
        'logo_url'   => $j['logo'] ? $base . '/' . ltrim($j['logo'], '/') : null,
        'parametros' => $porJuego[(int) $j['id']] ?? [],
    ], $juegos);

    success($id !== null ? $resultado[0] : $resultado);
} catch (Throwable $e) {
    fail('Error interno: ' . $e->getMessage(), 500);
}

<?php
// CRUD de encuestas mensuales (juegos del mes). Lectura pública, escritura solo admin.
require __DIR__ . '/helpers.php';

function encuestasDir(): string {
    $dir = __DIR__ . '/../uploads/encuestas';
    if (!is_dir($dir)) {
        mkdir($dir, 0775, true);
    }
    return $dir;
}

function guardarImagenEncuesta(string $dataUrl): string {
    if (!preg_match('/^data:(image\/(png|jpe?g|gif|webp));base64,(.+)$/i', trim($dataUrl), $m)) {
        fail(400, 'Formato no válido (usa PNG, JPG, GIF o WEBP)');
    }
    $ext = strtolower($m[2] === 'jpeg' ? 'jpg' : $m[2]);
    $bin = base64_decode($m[3], true);
    if ($bin === false) {
        fail(400, 'No se pudo decodificar la imagen');
    }
    if (strlen($bin) > 1 * 1024 * 1024) {
        fail(400, 'La imagen supera el tamaño máximo permitido (1MB)');
    }
    $nombre = 'encuesta_' . time() . '_' . uniqid() . '.' . $ext;
    file_put_contents(encuestasDir() . '/' . $nombre, $bin);
    return 'uploads/encuestas/' . $nombre;
}

function borrarImagenEncuesta(?string $ruta): void {
    if (!$ruta) return;
    $abs = __DIR__ . '/../' . $ruta;
    if (is_file($abs)) {
        @unlink($abs);
    }
}

function guardarOpciones(PDO $db, int $encuestaId, $opciones): void {
    if (!is_array($opciones)) {
        $opciones = [];
    }
    $db->prepare('DELETE FROM encuesta_opciones WHERE encuesta_id = :e')->execute([':e' => $encuestaId]);
    $stmt = $db->prepare('INSERT INTO encuesta_opciones (encuesta_id, nombre, votos, orden) VALUES (:e, :n, :v, :o)');
    $orden = 0;
    foreach ($opciones as $op) {
        $nombre = trim((string)($op['nombre'] ?? ''));
        if ($nombre === '') continue;
        $stmt->execute([
            ':e' => $encuestaId,
            ':n' => mb_substr($nombre, 0, 120),
            ':v' => max(0, (int)($op['votos'] ?? 0)),
            ':o' => $orden++,
        ]);
    }
}

function validarAnioMes(array $in): array {
    $anio = (int)($in['anio'] ?? 0);
    $mes = (int)($in['mes'] ?? 0);
    if ($anio < 2000 || $anio > 2100 || $mes < 1 || $mes > 12) {
        fail(400, 'Año o mes no válido');
    }
    return [$anio, $mes];
}

try {
    $db = getDb();
    $method = $_SERVER['REQUEST_METHOD'];

    if ($method === 'GET') {
        $encuestas = $db->query('SELECT id, anio, mes, imagen FROM encuestas ORDER BY anio DESC, mes DESC')->fetchAll();
        $stmt = $db->prepare('SELECT id, nombre, votos FROM encuesta_opciones WHERE encuesta_id = :e ORDER BY orden, id');
        foreach ($encuestas as &$e) {
            $stmt->execute([':e' => $e['id']]);
            $e['opciones'] = $stmt->fetchAll();
        }
        unset($e);
        ok($encuestas);

    } elseif ($method === 'POST' || $method === 'PUT') {
        if (!isAdmin()) {
            fail(403, 'No tienes permisos para gestionar encuestas');
        }
        $in = bodyJson();
        [$anio, $mes] = validarAnioMes($in);
        $imagen = $in['imagen'] ?? null;
        $db->beginTransaction();

        if ($method === 'POST') {
            $stmt = $db->prepare('SELECT id FROM encuestas WHERE anio = :a AND mes = :m');
            $stmt->execute([':a' => $anio, ':m' => $mes]);
            if ($stmt->fetch()) {
                $db->rollBack();
                fail(400, 'Ya existe una encuesta para ese año y mes');
            }
            $rutaImg = (is_string($imagen) && strpos($imagen, 'data:image') === 0) ? guardarImagenEncuesta($imagen) : null;
            $db->prepare('INSERT INTO encuestas (anio, mes, imagen) VALUES (:a, :m, :i)')
               ->execute([':a' => $anio, ':m' => $mes, ':i' => $rutaImg]);
            $id = (int)$db->lastInsertId();
        } else {
            $id = (int)($in['id'] ?? 0);
            $stmt = $db->prepare('SELECT id, imagen FROM encuestas WHERE id = :id');
            $stmt->execute([':id' => $id]);
            $actual = $stmt->fetch();
            if (!$actual) {
                $db->rollBack();
                fail(404, 'Encuesta no encontrada');
            }
            $stmt = $db->prepare('SELECT id FROM encuestas WHERE anio = :a AND mes = :m AND id <> :id');
            $stmt->execute([':a' => $anio, ':m' => $mes, ':id' => $id]);
            if ($stmt->fetch()) {
                $db->rollBack();
                fail(400, 'Ya existe una encuesta para ese año y mes');
            }
            $rutaImg = $actual['imagen'];
            if (is_string($imagen) && strpos($imagen, 'data:image') === 0) {
                $nueva = guardarImagenEncuesta($imagen);
                borrarImagenEncuesta($rutaImg);
                $rutaImg = $nueva;
            } elseif ($imagen === '') {
                borrarImagenEncuesta($rutaImg);
                $rutaImg = null;
            }
            $db->prepare('UPDATE encuestas SET anio = :a, mes = :m, imagen = :i WHERE id = :id')
               ->execute([':a' => $anio, ':m' => $mes, ':i' => $rutaImg, ':id' => $id]);
        }

        guardarOpciones($db, $id, $in['opciones'] ?? []);
        $db->commit();
        ok(['id' => $id]);

    } elseif ($method === 'DELETE') {
        if (!isAdmin()) {
            fail(403, 'No tienes permisos para eliminar encuestas');
        }
        $id = (int)($_GET['id'] ?? 0);
        $stmt = $db->prepare('SELECT imagen FROM encuestas WHERE id = :id');
        $stmt->execute([':id' => $id]);
        $e = $stmt->fetch();
        if (!$e) {
            fail(404, 'Encuesta no encontrada');
        }
        borrarImagenEncuesta($e['imagen']);
        $db->prepare('DELETE FROM encuesta_opciones WHERE encuesta_id = :id')->execute([':id' => $id]);
        $db->prepare('DELETE FROM encuestas WHERE id = :id')->execute([':id' => $id]);
        ok(['ok' => true]);

    } else {
        fail(405, 'Método no permitido');
    }
} catch (Throwable $e) {
    if (isset($db) && $db->inTransaction()) {
        $db->rollBack();
    }
    fail(500, 'Error del servidor: ' . $e->getMessage());
}

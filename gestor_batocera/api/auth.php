<?php
// Login/logout del gestor. POST {accion: "login"|"logout"|"estado", usuario, clave}
require __DIR__ . '/common.php';
iniciarSesion();

$b = bodyJson();
$accion = $b['accion'] ?? 'estado';

if ($accion === 'estado') {
    ok(['autenticado' => !empty($_SESSION['usuario']), 'usuario' => $_SESSION['usuario'] ?? null]);
}

if ($accion === 'logout') {
    $_SESSION = [];
    session_destroy();
    ok(['autenticado' => false]);
}

if ($accion !== 'login') fail('Acción no válida');

$db = db();
$ip = $_SERVER['REMOTE_ADDR'] ?? '?';
$ahora = time();
$db->prepare('DELETE FROM intentos_login WHERE momento < ?')->execute([$ahora - 900]);
$st = $db->prepare('SELECT COUNT(*) FROM intentos_login WHERE ip = ? AND momento >= ?');
$st->execute([$ip, $ahora - 300]);
if ((int) $st->fetchColumn() >= 5) fail('Demasiados intentos. Espera unos minutos.', 429);

$usuario = trim((string) ($b['usuario'] ?? ''));
$clave = (string) ($b['clave'] ?? '');
$st = $db->prepare('SELECT clave_hash FROM usuarios WHERE usuario = ?');
$st->execute([$usuario]);
$hash = $st->fetchColumn();

if ($hash === false || !password_verify($clave, $hash)) {
    $db->prepare('INSERT INTO intentos_login (ip, momento) VALUES (?, ?)')->execute([$ip, $ahora]);
    sleep(1);
    fail('Usuario o clave incorrectos', 401);
}

session_regenerate_id(true);
$_SESSION['usuario'] = $usuario;
$db->prepare('DELETE FROM intentos_login WHERE ip = ?')->execute([$ip]);
ok(['autenticado' => true, 'usuario' => $usuario]);

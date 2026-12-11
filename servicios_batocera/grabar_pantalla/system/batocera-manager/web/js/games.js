import { openImage, openVideo, downloadMedia, confirmAction, showToast } from "./media.js";

const gameName = document.getElementById("gameName");
const playerName = document.getElementById("playerName");
const setup = document.getElementById("gameSetup");
const active = document.getElementById("gameActive");
const resultPanel = document.getElementById("gameResult");
const startButton = document.getElementById("startGameButton");
const finishButton = document.getElementById("finishGameButton");
const saveButton = document.getElementById("saveGameButton");
const message = document.getElementById("gameMessage");
const timer = document.getElementById("gameTimer");
const gamesList = document.getElementById("gamesList");
const gameCount = document.getElementById("gameCount");
const refreshButton = document.getElementById("refreshGames");
const scoreInput = document.getElementById("gameScore");
const phaseInput = document.getElementById("gamePhase");
const catalogList = document.getElementById("gameCatalog");
const combo = document.getElementById("gameCombo");
const comboToggle = document.getElementById("gameComboToggle");
const comboLogo = document.getElementById("gameComboLogo");
const paramsBox = document.getElementById("gameParams");
const defaultFields = document.getElementById("gameDefaultFields");

let currentSession = null;
let busy = false;
let loading = false;
let timerInterval = null;
let catalog = [];
let paramsKey = null;

function findCatalogGame(name) {
    const wanted = name.trim().toLowerCase();
    return catalog.find(game => game.nombre.trim().toLowerCase() === wanted) || null;
}

function renderCombo() {
    const filter = gameName.value.trim().toLowerCase();
    const exact = findCatalogGame(gameName.value);
    const games = catalog.filter(game => !filter || exact || game.nombre.toLowerCase().includes(filter));
    catalogList.replaceChildren();
    if (!games.length) {
        const empty = document.createElement("div");
        empty.className = "combo-empty";
        empty.textContent = "Sin coincidencias: se usará el nombre escrito.";
        catalogList.append(empty);
        return;
    }
    games.forEach(game => {
        const item = document.createElement("button");
        item.type = "button";
        item.className = "combo-item";
        item.setAttribute("role", "option");
        let logo;
        if (game.logo_url) {
            logo = document.createElement("img");
            logo.className = "combo-logo";
            logo.src = game.logo_url;
            logo.alt = "";
            logo.loading = "lazy";
            logo.addEventListener("error", () => { logo.style.visibility = "hidden"; });
        } else {
            logo = document.createElement("span");
            logo.className = "combo-logo-empty";
        }
        const name = document.createElement("span");
        name.className = "combo-name";
        name.textContent = game.nombre;
        item.append(logo, name);
        item.addEventListener("mousedown", event => event.preventDefault());
        item.addEventListener("click", () => {
            gameName.value = game.nombre;
            closeCombo();
            renderSession(currentSession);
        });
        catalogList.append(item);
    });
}

function updateComboLogo() {
    const game = findCatalogGame(gameName.value);
    if (game?.logo_url) {
        if (comboLogo.getAttribute("src") !== game.logo_url) comboLogo.src = game.logo_url;
        comboLogo.hidden = false;
        comboLogo.onerror = () => { comboLogo.hidden = true; combo.classList.remove("has-logo"); };
        combo.classList.add("has-logo");
    } else {
        comboLogo.hidden = true;
        comboLogo.removeAttribute("src");
        combo.classList.remove("has-logo");
    }
}

function openCombo() {
    if (gameName.disabled || !catalog.length) return;
    renderCombo();
    catalogList.hidden = false;
    gameName.setAttribute("aria-expanded", "true");
}

function closeCombo() {
    catalogList.hidden = true;
    gameName.setAttribute("aria-expanded", "false");
}

async function loadCatalog() {
    try {
        const data = await api("/api/games/catalog");
        catalog = (data.games || []).filter(game => game && game.nombre);
        updateComboLogo();
    } catch (error) { catalog = []; }
}

function resultParams() {
    return currentSession?.status === "finishing" ? (currentSession.params || []) : [];
}

function paramInputs() {
    return [...paramsBox.querySelectorAll("input[data-param-id]")];
}

function resultReady() {
    if (!resultParams().length) return Boolean(scoreInput.value.trim());
    return paramInputs().every(input => input.dataset.required !== "1" || input.value.trim());
}

function buildParams() {
    const params = resultParams();
    const key = params.length ? currentSession.started_epoch : null;
    if (key === paramsKey) return;
    paramsKey = key;
    paramsBox.replaceChildren();
    defaultFields.hidden = params.length > 0;
    if (!params.length) return;
    const ranking = params.filter(p => p.es_ranking)
        .sort((a, b) => (a.orden_ranking ?? 99) - (b.orden_ranking ?? 99));
    const requiredIds = new Set((ranking.length ? ranking : params.slice(0, 1)).map(p => p.id));
    params.forEach(param => {
        const group = document.createElement("div");
        group.className = "field-group";
        const label = document.createElement("label");
        const required = requiredIds.has(param.id);
        label.textContent = param.nombre + (required ? "" : " (opcional)");
        const input = document.createElement("input");
        input.className = "text-input";
        input.type = "text";
        input.maxLength = 100;
        input.autocomplete = "off";
        input.dataset.paramId = param.id;
        input.dataset.required = required ? "1" : "0";
        if (param.tipo === "numero") { input.inputMode = "decimal"; input.placeholder = "Número"; }
        else if (param.tipo === "tiempo") { input.placeholder = "mm:ss"; }
        else { input.placeholder = "Texto"; }
        input.addEventListener("input", () => renderSession(currentSession));
        group.append(label, input);
        paramsBox.append(group);
    });
}

function requestOptions(data) {
    return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data || {}) };
}

async function api(url, options = {}) {
    const response = await fetch(url, { cache: "no-store", ...options });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || "Error en la operación.");
    return data;
}

function formatDuration(seconds) {
    seconds = Math.max(0, Math.floor(seconds));
    const h = String(Math.floor(seconds / 3600)).padStart(2, "0");
    const m = String(Math.floor((seconds % 3600) / 60)).padStart(2, "0");
    const s = String(seconds % 60).padStart(2, "0");
    return `${h}:${m}:${s}`;
}

function updateTimer() {
    if (currentSession?.started_epoch) {
        timer.textContent = formatDuration(Date.now() / 1000 - currentSession.started_epoch);
    }
}

function renderSession(session) {
    currentSession = session;
    const hasSession = Boolean(session);
    const isRecording = session?.status === "recording";
    const isFinishing = session?.status === "finishing";

    setup.hidden = hasSession;
    active.hidden = !isRecording;
    resultPanel.hidden = !isFinishing;

    if (isRecording) {
        document.getElementById("activeGameName").textContent = session.game;
        document.getElementById("activePlayerName").textContent = session.player;
        updateTimer();
        if (!timerInterval) timerInterval = setInterval(updateTimer, 1000);
        message.textContent = "La partida se está grabando.";
    } else {
        if (timerInterval) clearInterval(timerInterval);
        timerInterval = null;
        if (isFinishing) message.textContent = "La captura está guardada. Introduce el resultado para finalizar.";
        else if (!session) message.textContent = "Listo para iniciar una partida.";
    }
    buildParams();
    updateComboLogo();
    startButton.disabled = busy || !gameName.value.trim() || !playerName.value.trim();
    finishButton.disabled = busy;
    saveButton.disabled = busy || (currentSession?.status === "finishing" && !resultReady());
    gameName.disabled = hasSession;
    playerName.disabled = hasSession;
}

async function syncSession() {
    try {
        const data = await api("/api/games/session");
        renderSession(data.session);
    } catch (error) {
        message.textContent = "No se pudo consultar el estado de la partida: " + error.message;
    }
}

function setBusy(value) {
    busy = value;
    startButton.disabled = busy || !gameName.value.trim() || !playerName.value.trim();
    finishButton.disabled = busy;
    saveButton.disabled = busy || (currentSession?.status === "finishing" && !resultReady());
}

startButton.addEventListener("click", async () => {
    if (!gameName.value.trim() || !playerName.value.trim() || busy) return;
    setBusy(true);
    message.textContent = "Iniciando grabación...";
    try {
        const data = await api("/api/games/start", requestOptions({ game: gameName.value.trim(), player: playerName.value.trim(), game_id: findCatalogGame(gameName.value)?.id ?? null }));
        renderSession(data.session);
        showToast("Partida iniciada.");
    } catch (error) {
        message.textContent = "No se pudo iniciar: " + error.message;
    } finally {
        setBusy(false);
        renderSession(currentSession);
    }
});

finishButton.addEventListener("click", async () => {
    if (busy || !currentSession) return;
    setBusy(true);
    message.textContent = "Realizando captura final...";
    try {
        const data = await api("/api/games/finish", requestOptions());
        renderSession(data.session);
        showToast("Captura final realizada.");
    } catch (error) {
        message.textContent = "No se pudo terminar la partida: " + error.message;
    } finally {
        setBusy(false);
        renderSession(currentSession);
    }
});

saveButton.addEventListener("click", async () => {
    if (busy) return;
    setBusy(true);
    message.textContent = "Deteniendo grabación y guardando archivos...";
    try {
        const data = await api("/api/games/complete", requestOptions({
            score: scoreInput.value.trim(),
            phase: phaseInput.value.trim(),
            values: Object.fromEntries(paramInputs().map(input => [input.dataset.paramId, input.value.trim()]))
        }));
        renderSession(null);
        gameName.value = "";
        playerName.value = "";
        scoreInput.value = "";
        phaseInput.value = "";
        paramsBox.replaceChildren();
        paramsKey = null;
        message.textContent = data.message;
        showToast("Partida guardada correctamente.");
        await loadGames();
    } catch (error) {
        message.textContent = "No se pudo guardar: " + error.message;
    } finally {
        setBusy(false);
        renderSession(currentSession);
    }
});

document.querySelectorAll(".cancel-game-button").forEach(button => button.addEventListener("click", async () => {
    if (busy || !currentSession) return;
    const confirmed = await confirmAction("¿Cancelar la partida? Se detiene la grabación y se descarta; no se guardará resultado.");
    if (!confirmed) return;
    setBusy(true);
    try {
        const data = await api("/api/games/cancel", requestOptions());
        renderSession(null);
        paramsBox.replaceChildren();
        paramsKey = null;
        scoreInput.value = "";
        phaseInput.value = "";
        message.textContent = data.message;
        showToast("Partida cancelada.");
    } catch (error) {
        message.textContent = "No se pudo cancelar: " + error.message;
    } finally {
        setBusy(false);
        renderSession(currentSession);
    }
}));

function makeButton(symbol, title, callback, danger = false) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action-button" + (danger ? " delete" : "");
    button.textContent = symbol;
    button.title = title;
    button.setAttribute("aria-label", title);
    button.addEventListener("click", callback);
    return button;
}

function createGameCard(game) {
    const card = document.createElement("article");
    card.className = "game-card";

    const imageUrl = "/media/games/" + encodeURIComponent(game.image);
    const videoUrl = "/media/games/" + encodeURIComponent(game.video);
    const image = document.createElement("img");
    image.className = "game-summary-image";
    image.src = imageUrl;
    image.alt = "Resumen " + game.game;
    image.loading = "lazy";
    image.addEventListener("click", () => openImage(imageUrl, game.game + " - " + game.player));

    const details = document.createElement("div");
    details.className = "game-card-details";
    const title = document.createElement("div");
    title.className = "game-card-title";
    title.textContent = game.game;
    const player = document.createElement("div");
    player.className = "game-card-player";
    player.textContent = "Jugador: " + game.player;
    const result = document.createElement("div");
    result.className = "game-card-result";
    const shownParams = (game.params || []).filter(p => p.valor).map(p => p.nombre + ": " + p.valor);
    result.textContent = (shownParams.length
        ? [...shownParams, formatDuration(game.duration_seconds || 0)]
        : [game.score ? "Puntuación: " + game.score : "Sin puntuación", game.phase ? "Fase: " + game.phase : "", formatDuration(game.duration_seconds || 0)]
    ).filter(Boolean).join(" · ");
    details.append(title, player, result);

    const actions = document.createElement("div");
    actions.className = "game-card-actions";
    actions.append(
        makeButton("▶", "Reproducir vídeo", () => openVideo(videoUrl, game.video)),
        makeButton("↓", "Descargar vídeo", () => downloadMedia(videoUrl, game.video)),
        makeButton("▧", "Ver imagen resumen", () => openImage(imageUrl, game.image)),
        makeButton("⇩", "Descargar imagen", () => downloadMedia(imageUrl, game.image)),
        makeButton("🗑", "Eliminar partida", async () => {
            const confirmed = await confirmAction("¿Quieres eliminar la partida " + game.game + " de " + game.player + "? Se eliminarán el vídeo y la imagen resumen.");
            if (!confirmed) return;
            try {
                await api("/api/games/" + encodeURIComponent(game.id), { method: "DELETE" });
                showToast("Partida eliminada.");
                await loadGames();
            } catch (error) { showToast("Error eliminando la partida: " + error.message); }
        }, true)
    );
    card.append(image, details, actions);
    return card;
}

export async function loadGames() {
    if (loading) return;
    loading = true;
    try {
        const data = await api("/api/games");
        gamesList.replaceChildren();
        gameCount.textContent = data.games.length + (data.games.length === 1 ? " partida" : " partidas");
        if (!data.games.length) {
            const empty = document.createElement("div");
            empty.className = "empty-state";
            empty.textContent = "Todavía no has guardado ninguna partida.";
            gamesList.append(empty);
        } else {
            data.games.forEach(game => gamesList.append(createGameCard(game)));
        }
    } catch (error) {
        gameCount.textContent = "Error";
        gamesList.textContent = "No se pudieron cargar las partidas.";
    } finally { loading = false; }
}

export function initGames() {
    gameName.addEventListener("input", () => renderSession(currentSession));
    playerName.addEventListener("input", () => renderSession(currentSession));
    scoreInput.addEventListener("input", () => renderSession(currentSession));
    refreshButton.addEventListener("click", loadGames);
    loadCatalog();
    gameName.addEventListener("focus", openCombo);
    gameName.addEventListener("input", openCombo);
    gameName.addEventListener("keydown", event => { if (event.key === "Escape") closeCombo(); });
    comboToggle.addEventListener("click", () => { if (catalogList.hidden) { gameName.focus(); openCombo(); } else closeCombo(); });
    document.addEventListener("click", event => { if (!combo.contains(event.target)) closeCombo(); });
    syncSession();
    loadGames();
}

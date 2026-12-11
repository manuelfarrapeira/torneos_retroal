
import {
    openVideo,
    downloadMedia,
    confirmAction,
    showToast
} from "./media.js";


const startButton = document.getElementById("startButton");
const stopButton = document.getElementById("stopButton");

const recordIndicator = document.getElementById("recordIndicator");
const recordStatus = document.getElementById("recordStatus");
const recordMessage = document.getElementById("recordMessage");

const recordingsList = document.getElementById("recordingsList");
const recordingCount = document.getElementById("recordingCount");

const refreshButton = document.getElementById("refreshRecordings");

let currentStatus = "unknown";
let operationInProgress = false;
let loading = false;


function formatSize(bytes) {

    if (bytes < 1024 * 1024) {
        return (bytes / 1024).toFixed(1) + " KB";
    }

    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}


function updateInterface(status) {

    currentStatus = status;

    recordIndicator.className = "record-indicator";

    if (status === "recording") {

        recordIndicator.classList.add("recording");

        recordStatus.textContent = "● GRABANDO";

        startButton.disabled = true;
        stopButton.disabled = operationInProgress;

    } else if (status === "stopped") {

        recordIndicator.classList.add("stopped");

        recordStatus.textContent = "DETENIDO";

        startButton.disabled = operationInProgress;
        stopButton.disabled = true;

    } else {

        recordIndicator.classList.add("unknown");

        recordStatus.textContent = "ESTADO DESCONOCIDO";

        startButton.disabled = true;
        stopButton.disabled = true;

    }

}


async function checkStatus() {

    if (operationInProgress) {
        return;
    }

    try {

        const response = await fetch("/api/record/status", {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("Error consultando estado.");
        }

        const result = await response.json();

        updateInterface(result.status);

    } catch (error) {

        updateInterface("unknown");

        recordMessage.textContent =
        "No se puede consultar Batocera.";

    }

}


async function recordAction(action) {

    if (operationInProgress) {
        return;
    }

    operationInProgress = true;

    updateInterface(currentStatus);

    startButton.disabled = true;
    stopButton.disabled = true;

    recordMessage.textContent =
    action === "start"
    ? "Iniciando grabación..."
    : "Deteniendo grabación...";

    try {

        const response = await fetch(
            "/api/record/" + action,
            { method: "POST" }
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.message);
        }

        recordMessage.textContent = result.message;

        showToast(result.message);

    } catch (error) {

        recordMessage.textContent =
        "Error: " + error.message;

    } finally {

        operationInProgress = false;

        await checkStatus();

    }

}


startButton.addEventListener("click", () => {
    recordAction("start");
});


stopButton.addEventListener("click", () => {
    recordAction("stop");
});


function createRecordingCard(file) {

    const url = "/media/recordings/" +
    encodeURIComponent(file.name);

    const card = document.createElement("article");

    card.className = "recording-card";

    const icon = document.createElement("div");

    icon.className = "recording-icon";
    icon.textContent = "🎬";

    const details = document.createElement("div");

    details.className = "recording-details";

    const name = document.createElement("div");

    name.className = "file-name";
    name.textContent = file.name;

    const size = document.createElement("div");

    size.className = "file-size";
    size.textContent = formatSize(file.size);

    details.append(name, size);

    const actions = document.createElement("div");

    actions.className = "recording-actions";

    const play = createButton("▶", "Reproducir");
    const download = createButton("↓", "Descargar");
    const remove = createButton("🗑", "Eliminar");

    remove.classList.add("delete");

    play.addEventListener("click", () => {
        openVideo(url, file.name);
    });

    download.addEventListener("click", () => {
        downloadMedia(url, file.name);
    });

    remove.addEventListener("click", async () => {

        const confirmed = await confirmAction(
            "¿Quieres eliminar la grabación " + file.name + "?"
        );

        if (!confirmed) {
            return;
        }

        try {

            const response = await fetch(
                "/api/recordings/" + encodeURIComponent(file.name),
                                         { method: "DELETE" }
            );

            const result = await response.json();

            if (!response.ok) {
                throw new Error(result.message);
            }

            showToast("Grabación eliminada.");

            loadRecordings();

        } catch (error) {

            showToast("Error eliminando la grabación.");

        }

    });

    actions.append(play, download, remove);

    card.append(icon, details, actions);

    return card;
}


function createButton(symbol, label) {

    const button = document.createElement("button");

    button.type = "button";
    button.className = "action-button";
    button.textContent = symbol;
    button.title = label;
    button.setAttribute("aria-label", label);

    return button;
}


export async function loadRecordings() {

    if (loading) {
        return;
    }

    loading = true;

    try {

        const response = await fetch("/api/recordings", {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("Error consultando grabaciones.");
        }

        const result = await response.json();

        recordingsList.replaceChildren();

        recordingCount.textContent =
        result.files.length + " grabaciones";

        if (result.files.length === 0) {

            recordingsList.innerHTML =
            '<div class="empty-state">Todavía no tienes grabaciones.</div>';

            return;
        }

        result.files.forEach(file => {

            recordingsList.append(
                createRecordingCard(file)
            );

        });

    } catch (error) {

        recordingCount.textContent = "Error";

        recordingsList.textContent =
        "No se pudieron cargar las grabaciones.";

    } finally {

        loading = false;

    }

}


refreshButton.addEventListener(
    "click",
    loadRecordings
);


export function initRecordings() {

    checkStatus();

    setInterval(() => {

        if (!document.hidden) {
            checkStatus();
        }

    }, 2000);

    loadRecordings();

    setInterval(() => {

        if (!document.hidden) {
            loadRecordings();
        }

    }, 5000);

}

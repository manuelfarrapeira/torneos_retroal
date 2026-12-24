
import {
    openImage,
    downloadMedia,
    confirmAction,
    showToast
} from "./media.js";


const captureButton = document.getElementById("captureButton");
const captureStatus = document.getElementById("captureStatus");

const screenshotsList = document.getElementById("screenshotsList");
const screenshotCount = document.getElementById("screenshotCount");

const refreshButton = document.getElementById("refreshScreenshots");

let loading = false;


function formatSize(bytes) {

    if (bytes < 1024) {
        return bytes + " B";
    }

    if (bytes < 1024 * 1024) {
        return (bytes / 1024).toFixed(1) + " KB";
    }

    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}


function createScreenshotCard(file) {

    const url = "/media/screenshots/" +
    encodeURIComponent(file.name);

    const card = document.createElement("article");

    card.className = "screenshot-card";

    const image = document.createElement("img");

    image.className = "screenshot-preview";
    image.src = url;
    image.alt = file.name;
    image.loading = "lazy";

    image.addEventListener("click", () => {
        openImage(url, file.name);
    });

    const info = document.createElement("div");

    info.className = "screenshot-info";

    const name = document.createElement("div");

    name.className = "file-name";
    name.textContent = file.name;

    const size = document.createElement("div");

    size.className = "file-size";
    size.textContent = formatSize(file.size);

    const actions = document.createElement("div");

    actions.className = "file-actions";

    const previewButton = createButton("👁", "Ver imagen");
    const downloadButton = createButton("↓", "Descargar");
    const deleteButton = createButton("🗑", "Eliminar");

    deleteButton.classList.add("delete");

    previewButton.addEventListener("click", () => {
        openImage(url, file.name);
    });

    downloadButton.addEventListener("click", () => {
        downloadMedia(url, file.name);
    });

    deleteButton.addEventListener("click", async () => {

        const confirmed = await confirmAction(
            "¿Quieres eliminar la captura " + file.name + "?"
        );

        if (!confirmed) {
            return;
        }

        try {

            const response = await fetch(
                "/api/screenshots/" + encodeURIComponent(file.name),
                                         { method: "DELETE" }
            );

            const result = await response.json();

            if (!response.ok) {
                throw new Error(result.message);
            }

            showToast("Captura eliminada.");

            loadScreenshots();

        } catch (error) {

            showToast("Error eliminando la captura.");

        }

    });

    actions.append(
        previewButton,
        downloadButton,
        deleteButton
    );

    info.append(name, size, actions);

    card.append(image, info);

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


export async function loadScreenshots() {

    if (loading) {
        return;
    }

    loading = true;

    try {

        const response = await fetch("/api/screenshots", {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("Error consultando capturas.");
        }

        const result = await response.json();

        screenshotsList.replaceChildren();

        screenshotCount.textContent =
        result.files.length + " capturas";

        if (result.files.length === 0) {

            screenshotsList.innerHTML =
            '<div class="empty-state">Todavía no tienes capturas.</div>';

            return;
        }

        result.files.forEach(file => {

            screenshotsList.append(
                createScreenshotCard(file)
            );

        });

    } catch (error) {

        screenshotCount.textContent = "Error";

        screenshotsList.textContent =
        "No se pudieron cargar las capturas.";

    } finally {

        loading = false;

    }
}


captureButton.addEventListener("click", async () => {

    captureButton.disabled = true;

    captureStatus.textContent = "Realizando captura...";

    try {

        const response = await fetch("/api/screenshot", {
            method: "POST"
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.message);
        }

        captureStatus.textContent =
        "✓ " + result.message;

        showToast("Captura realizada.");

        await loadScreenshots();

    } catch (error) {

        captureStatus.textContent =
        "Error: " + error.message;

    } finally {

        captureButton.disabled = false;

    }

});


refreshButton.addEventListener(
    "click",
    loadScreenshots
);


loadScreenshots();

setInterval(() => {

    if (!document.hidden) {
        loadScreenshots();
    }

}, 5000);

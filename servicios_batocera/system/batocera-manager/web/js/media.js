
const viewer = document.getElementById("viewer");
const viewerImage = document.getElementById("viewerImage");
const viewerVideo = document.getElementById("viewerVideo");
const viewerTitle = document.getElementById("viewerTitle");

const confirmDialog = document.getElementById("confirmDialog");
const confirmMessage = document.getElementById("confirmMessage");
const confirmButton = document.getElementById("confirmDelete");
const cancelButton = document.getElementById("cancelDelete");

const toastElement = document.getElementById("toast");

viewerVideo.addEventListener("error", () => {

    showToast(
        "Este vídeo no es compatible con el navegador. Descárgalo y ábrelo con VLC."
    );

});

let confirmResolver = null;
let toastTimer = null;


export function showToast(message) {

    toastElement.textContent = message;
    toastElement.classList.add("visible");

    clearTimeout(toastTimer);

    toastTimer = setTimeout(() => {
        toastElement.classList.remove("visible");
    }, 2800);
}


export function openImage(url, name) {

    viewerVideo.pause();
    viewerVideo.removeAttribute("src");
    viewerVideo.load();
    viewerVideo.hidden = true;

    viewerImage.src = url;
    viewerImage.hidden = false;

    viewerTitle.textContent = name;

    viewer.hidden = false;
}


export function openVideo(url, name) {

    viewerImage.removeAttribute("src");
    viewerImage.hidden = true;

    viewerVideo.src = url;
    viewerVideo.hidden = false;

    viewerTitle.textContent = name;

    viewer.hidden = false;
}


export function closeViewer() {

    viewerVideo.pause();
    viewerVideo.removeAttribute("src");
    viewerVideo.load();

    viewerImage.removeAttribute("src");

    viewer.hidden = true;
}


export function downloadMedia(url, filename) {

    const link = document.createElement("a");

    link.href = url + "?download=1";
    link.download = filename;

    document.body.appendChild(link);

    link.click();

    link.remove();
}

export function confirmAction(message) {

    if (confirmResolver) {
        confirmResolver(false);
        confirmResolver = null;
    }

    confirmMessage.textContent = message;
    confirmDialog.hidden = false;

    return new Promise(resolve => {
        confirmResolver = resolve;
    });
}


function resolveConfirmation(result) {

    confirmDialog.hidden = true;

    if (confirmResolver) {

        const resolver = confirmResolver;

        confirmResolver = null;

        resolver(result);
    }
}


confirmButton.addEventListener("click", () => {
    resolveConfirmation(true);
});


cancelButton.addEventListener("click", () => {
    resolveConfirmation(false);
});


document.getElementById("closeViewer")
.addEventListener("click", closeViewer);


viewer.addEventListener("click", event => {

    if (event.target === viewer) {
        closeViewer();
    }

});


document.addEventListener("keydown", event => {

    if (event.key === "Escape") {

        if (!viewer.hidden) {
            closeViewer();
        }

        if (!confirmDialog.hidden) {
            resolveConfirmation(false);
        }
    }

});

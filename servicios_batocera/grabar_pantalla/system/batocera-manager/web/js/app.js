import "./media.js";
import { loadScreenshots } from "./screenshots.js";
import { initRecordings, loadRecordings } from "./recordings.js";
import { initGames, loadGames } from "./games.js";

const tabs = document.querySelectorAll(".tab");
const panels = {
    screenshots: document.getElementById("screenshotsPanel"),
    recordings: document.getElementById("recordingsPanel"),
    games: document.getElementById("gamesPanel")
};

function changeTab(name) {
    tabs.forEach(tab => tab.classList.toggle("active", tab.dataset.tab === name));
    Object.entries(panels).forEach(([key, panel]) => panel.classList.toggle("active", key === name));
    if (name === "screenshots") loadScreenshots();
    if (name === "recordings") loadRecordings();
    if (name === "games") loadGames();
}

tabs.forEach(tab => tab.addEventListener("click", () => changeTab(tab.dataset.tab)));
initRecordings();
initGames();

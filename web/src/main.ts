import { ProgressBar } from './ProgressBar.js';
import { PyodideEngine } from './PyodideEngine.js';
import type { FactLabelResult, ProgressCallback } from './PyodideEngine.js';
import { readEventStream } from './EventStream.js';
import { handleFMSubmission, handleJSONSubmission } from './FormHandlers.js';
import { FMFactLabel } from './FMFactLabel.js';

// GLOBAL DECLARATIONS
declare global {
    interface Window {
        FM_NAME: string;
        TXT_CHARACTERIZATION: string | null;
        JSON_CHARACTERIZATION: any | null;
        drawFMFactLabel: (data: any) => void;
    }
}

interface AppConfig {
    version: string;
    is_flask: boolean;
}
let CONFIG: AppConfig;

// GLOBAL CONSTANTS
export const engine = new PyodideEngine();
const loader = new ProgressBar("progress-anchor", { isModal: false, title: "Initializing FM Fact Label", color: "#000000" });
const processBar = new ProgressBar(null, { isModal: true, title: "Generating Fact Label", color: "#007bff" });

document.addEventListener("DOMContentLoaded", async () => {
    await loadConfiguration();

    // 1. Primero configuramos los formularios para que sean interactivos
    setupFormObservers(); 
    
    // 2. Lanzamos la carga de Pyodide sin bloquear el hilo principal
    // No usamos 'await' aquí inmediatamente si queremos que el código siga
    initializeApp().then(() => {
        // 3. Cuando Pyodide esté listo, chequeamos la URL
        requestAnimationFrame(() => {
            requestAnimationFrame(() => {
                loadFileFromURL(); 
            });
        });
    });
    setupCopyrightYear();
});

async function loadConfiguration() {
    const response = await fetch('./config.json');
    CONFIG = await response.json();
    (window as any).CONFIG = CONFIG; // Exponemos la configuración globalmente por si es necesaria en otros módulos
    
    // Update version in the UI
    const versionSpan = document.getElementById("app-version");
    if (versionSpan) {
        versionSpan.textContent = CONFIG.version;
    }
}

// INITIALIZATION
async function initializeApp() {
    if (!CONFIG.is_flask) {
        try {
            loader.show();
            await engine.initialize((p, msg, detail) => loader.update(p, msg, detail));
            //(window as any).pyodideInstance = (engine as any).instance;
            loader.setState("success");
            loader.update(100, "FM Fact Label Ready!", "Pyodide loaded successfully");
            loader.hide(1500);
        } catch (e) {
            loader.setState("error");
            loader.update(100, "Error", "Failed to initialize Pyodide");
            console.error("Error loading Pyodide", e);
        }
    } else {
        loader.hide();
    }
}

// FORM HANDLERS
function setupFormObservers() {
    const attach = () => {
        const fmForm = document.getElementById("fmForm") as HTMLFormElement;
        const jsonForm = document.getElementById("jsonForm") as HTMLFormElement;

        if (fmForm && !fmForm.dataset.listenerAttached) {
            fmForm.onsubmit = (e) => {
                e.preventDefault();
                onFMFormSubmit(fmForm);
                return false;
            };
            fmForm.dataset.listenerAttached = "true";
        }

        if (jsonForm && !jsonForm.dataset.listenerAttached) {
            jsonForm.onsubmit = (e) => {
                e.preventDefault();
                onJSONFormSubmit(jsonForm);
                return false;
            };
            jsonForm.dataset.listenerAttached = "true";
        }
    };

    attach();

    const observer = new MutationObserver(() => {
        attach();
        const fmForm = document.getElementById("fmForm");
        const jsonForm = document.getElementById("jsonForm");
        if (fmForm?.dataset.listenerAttached && jsonForm?.dataset.listenerAttached) {
            observer.disconnect();
        }
    });

    observer.observe(document.body, { childList: true, subtree: true });
}

// EVENT FORM SUBMISSION HANDLERS
async function onFMFormSubmit(form: HTMLFormElement) {
    await generate("submitButtonFM", "Analysis completed!", async (onProgress) => CONFIG.is_flask
        ? readEventStream(await fetch('/', { method: 'POST', body: new FormData(form) }), onProgress)
        : handleFMSubmission(form, engine, onProgress));
}

async function onJSONFormSubmit(form: HTMLFormElement) {
    await generate("submitButtonJSON", "Characterization reconstructed!", async (onProgress) => CONFIG.is_flask
        ? readEventStream(await fetch('/uploadJSON', { method: 'POST', body: new FormData(form) }), onProgress)
        : handleJSONSubmission(form, engine, onProgress));
}

async function loadFileFromURL() {
    const url = new URLSearchParams(window.location.search).get('file');
    if (!url) return;
    await generate("submitButtonFM", "Analysis completed!", async (onProgress) => CONFIG.is_flask
        ? readEventStream(await fetch('/fromURL', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url })
        }), onProgress)
        : engine.processFromURL(url, onProgress));
}

// AUXILIARY FUNCTIONS
/** Runs a request, in the server or in Pyodide, showing its progress, its result or its error. */
async function generate(buttonId: string, doneMessage: string, request: (onProgress: ProgressCallback) => Promise<FactLabelResult>) {
    const btn = document.getElementById(buttonId) as HTMLButtonElement | null;
    if (btn) btn.disabled = true;
    processBar.show();
    processBar.setState("loading");
    processBar.update(0, "Preparing request...", "Initializing connection");
    try {
        const result = await request((p, msg, detail) => processBar.update(p, msg, detail ?? ""));
        window.JSON_CHARACTERIZATION = result.JSON_CHARACTERIZATION;
        window.TXT_CHARACTERIZATION = result.TXT_CHARACTERIZATION;
        window.FM_NAME = result.FM_NAME;
        createFMFactLabel(result.JSON_CHARACTERIZATION);
        processBar.update(100, "Fact Label generated!", doneMessage);
        processBar.setState("success");
        processBar.hide(1500);
    } catch (err: any) {
        console.error("Error generating the fact label:", err);
        processBar.setState("error");
        processBar.update(100, "Error", err.message);
        processBar.hide(5000);
    } finally {
        if (btn) btn.disabled = false;
    }
}

function createFMFactLabel(data: any) {
    // show the options and export panels
    const optionsPanel = document.getElementById("optionsPanel");
    const exportDropdown = document.getElementById("exportDropdown");
    if (exportDropdown) {
        exportDropdown.classList.remove("d-none");
    }
    if (optionsPanel) {
        optionsPanel.classList.remove("d-none");
    }

    const chartContainer = document.getElementById("FMFactLabelChart");
    if (chartContainer) {
        chartContainer.replaceChildren();

        const options = {
            zeroValuesSelector: "#collapseZeroValues",
            subPropertiesSelector: "#collapseSubProperties",
            zebraStripingSelector: "#checkZebraStriping",
            showRatioBarSelector: "#checkRatioBar",
            showPercentagesSelector: "#checkShowPercentages",
            metricsSelectorContainer: "#metricsSelectorContainer"
        };

        const factLabel = new FMFactLabel("#FMFactLabelChart", data, options);
        setupPersistenceButtons(factLabel);
    }
}

function setupPersistenceButtons(factLabel: FMFactLabel) {
    const buttons = [
        { id: "saveSVG", format: "svg", type: "export" },
        { id: "savePNG", format: "png", type: "export" },
        { id: "savePDF", format: "pdf", type: "export" },
        { id: "saveJSON", format: "json", type: "source" },
        { id: "saveTXT", format: "txt", type: "source" }
    ];

    buttons.forEach(btnInfo => {
        const btn = document.getElementById(btnInfo.id);
        if (btn) {
            // Eliminamos listeners previos para evitar duplicados si se llama varias veces
            const newBtn = btn.cloneNode(true) as HTMLButtonElement;
            btn.parentNode?.replaceChild(newBtn, btn);

            newBtn.addEventListener("click", (e) => {
                e.preventDefault();
                
                if (btnInfo.type === "export") {
                    factLabel.export(btnInfo.format as 'svg' | 'png' | 'pdf');
                } else {
                    factLabel.downloadSource(btnInfo.format as 'json' | 'txt');
                }
            });
        }
    });
}

function setupCopyrightYear(): void {
    const yearElement = document.getElementById("current-year");
    if (yearElement) {
        yearElement.textContent = new Date().getFullYear().toString();
    }
    // Set the maximum year for the input field to current year + 1
    const inputYear = document.getElementById("inputYear") as HTMLInputElement;
    if (inputYear) {
        const maxYear = new Date().getFullYear() + 1;
        inputYear.max = maxYear.toString();
    }
}
import { PYTHON_CODE } from './PythonScripts.js';

// Declaración para que TS no se queje de la librería externa
declare const loadPyodide: any;

export type ProgressCallback = (percent: number, message: string, detail?: string) => void;

/** What the Flask server sends in its final event, and Pyodide returns. */
export interface FactLabelResult {
    FM_NAME: string;
    JSON_CHARACTERIZATION: any;
    TXT_CHARACTERIZATION: string;
}

export class PyodideEngine {
    private instance: any;
    private isReady: boolean = false;

    async initialize(onProgress: (p: number, msg: string, detail?: string) => void): Promise<any> {
        if (this.isReady && this.instance) {
            onProgress(100, "FM Fact Label ready!", "Cached Pyodide instance");
            return this.instance;
        }

        onProgress(5, "Loading Pyodide core...");
        this.instance = await loadPyodide();
        
        onProgress(15, "Preparing environment...", "Loading Micropip & python-sat");
        await this.instance.loadPackage(["micropip", "python-sat"]);
        
        const packages = [
            "flamapy/pyodide_http-0.2.2-py3-none-any.whl",
            "flamapy/ply-3.11-py2.py3-none-any.whl",
            "flamapy/antlr4_python3_runtime-4.13.1-py3-none-any.whl",
            "flamapy/dd-0.6.0-py3-none-any.whl",
            "flamapy/graphviz-0.20.3-py3-none-any.whl",
            "flamapy/z3_solver-4.13.4.0-py3-none-pyodide_2024_0_wasm32.whl",
            "flamapy/astutils-0.0.6-py3-none-any.whl",
            "flamapy/afmparser-1.0.3-py3-none-any.whl",           
            "flamapy/uvlparser-2.5.0-py3-none-any.whl",
            "flamapy/flamapy_fw-3.0.0.dev3-py3-none-any.whl",
            "flamapy/flamapy_fm-3.0.0.dev3-py3-none-any.whl",
            "flamapy/flamapy_sat-3.0.0.dev3-py3-none-any.whl",
            "flamapy/flamapy_z3-3.0.0.dev3-py3-none-any.whl",
            "flamapy/flamapy_bdd-3.0.0.dev3-py3-none-any.whl",
            "flamapy/fmfactlabel-1.9.0-py3-none-any.whl"
        ];

        for (let i = 0; i < packages.length; i++) {
            const wheelUrl = packages[i]!;
            const wheelName = wheelUrl.split('/').pop()?.split('-').slice(0, 2).join('-') || wheelUrl;
            onProgress(15 + (70 * i / packages.length), "Installing dependencies...", `(${i + 1}/${packages.length}) ${wheelName}`);
            this.instance.globals.set("wheel_url", wheelUrl);
            try {
                // Ejecutamos la instalación desde dentro de Python
                // Esto es lo que evita el error de dependencias
                await this.instance.runPythonAsync(`
                    import micropip
                    await micropip.install(wheel_url, deps=False)
                `);
            } catch (e: any) {
                console.error(`Error installing ${wheelName}:`, e);
                onProgress(100, "Error", `Failed to install ${wheelName}`);
                throw new Error(`Failed to install ${wheelName}: ${e.message}`);
                // Si falla, podrías lanzar un error o intentar un reintento como el código de ejemplo
            }
        }
        this.isReady = true;
        onProgress(100, "Pyodide ready", "All dependencies installed");
        return this.instance;
    }

    writeFile(name: string, data: Uint8Array) {
        this.instance.FS.writeFile(name, data);
    }

    /** Characterizes a feature model file (UVL, AFM, ...) already written with writeFile. */
    async processFM(fileName: string, form: Record<string, string>, isLight: boolean, onProgress: ProgressCallback): Promise<FactLabelResult> {
        return this.run(PYTHON_CODE.PROCESS_FM, { file: fileName, form, light: isLight }, onProgress);
    }

    /** Loads a fact label that was saved as JSON. */
    async processJSON(fileName: string, onProgress: ProgressCallback): Promise<FactLabelResult> {
        return this.run(PYTHON_CODE.PROCESS_JSON, { file: fileName }, onProgress);
    }

    /** Characterizes the feature model of a URL, downloaded by the browser. */
    async processFromURL(url: string, onProgress: ProgressCallback): Promise<FactLabelResult> {
        return this.run(PYTHON_CODE.PROCESS_URL, { url }, onProgress);
    }

    private async run(code: string, request: object, onProgress: ProgressCallback): Promise<FactLabelResult> {
        (globalThis as any).py_progress_callback = onProgress;
        this.instance.globals.set("request", JSON.stringify(request));
        return JSON.parse(await this.instance.runPythonAsync(code));
    }
}

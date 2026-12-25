import type { FactLabelResult, ProgressCallback, PyodideEngine } from './PyodideEngine.js';

async function writeInputFile(form: HTMLFormElement, selector: string, engine: PyodideEngine): Promise<string> {
    const file = (form.querySelector(selector) as HTMLInputElement).files?.[0];
    if (!file) throw new Error("Please, select a file.");
    engine.writeFile(file.name, new Uint8Array(await file.arrayBuffer()));
    return file.name;
}

export async function handleFMSubmission(form: HTMLFormElement, engine: PyodideEngine, onProgress: ProgressCallback): Promise<FactLabelResult> {
    onProgress(5, "Processing feature model...", "Preparing virtual file system");
    const fileName = await writeInputFile(form, '#inputFM', engine);
    const fields: Record<string, string> = {};
    new FormData(form).forEach((value, key) => {
        if (typeof value === "string") fields[key] = value;
    });
    return engine.processFM(fileName, fields, fields["lightFactLabel"] === "on", onProgress);
}

export async function handleJSONSubmission(form: HTMLFormElement, engine: PyodideEngine, onProgress: ProgressCallback): Promise<FactLabelResult> {
    onProgress(5, "Reading JSON into memory...", "");
    return engine.processJSON(await writeInputFile(form, '#inputCharacterization', engine), onProgress);
}

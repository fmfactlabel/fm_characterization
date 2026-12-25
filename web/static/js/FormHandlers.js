async function writeInputFile(form, selector, engine) {
    const file = form.querySelector(selector).files?.[0];
    if (!file)
        throw new Error("Please, select a file.");
    engine.writeFile(file.name, new Uint8Array(await file.arrayBuffer()));
    return file.name;
}
export async function handleFMSubmission(form, engine, onProgress) {
    onProgress(5, "Processing feature model...", "Preparing virtual file system");
    const fileName = await writeInputFile(form, '#inputFM', engine);
    const fields = {};
    new FormData(form).forEach((value, key) => {
        if (typeof value === "string")
            fields[key] = value;
    });
    return engine.processFM(fileName, fields, fields["lightFactLabel"] === "on", onProgress);
}
export async function handleJSONSubmission(form, engine, onProgress) {
    onProgress(5, "Reading JSON into memory...", "");
    return engine.processJSON(await writeInputFile(form, '#inputCharacterization', engine), onProgress);
}
//# sourceMappingURL=FormHandlers.js.map
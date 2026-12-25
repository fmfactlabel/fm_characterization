// The request arrives in the global `request`, never inside the code: the names and the metadata
// that the user writes may have quotes or anything else.
const RUN = (call) => `
import json
import js
from fmfactlabel import service

def on_progress(percentage, message, detail=""):
    js.py_progress_callback(percentage, message, detail)

_request = json.loads(request)
json.dumps(${call}, ensure_ascii=False)
`;
export const PYTHON_CODE = {
    PROCESS_FM: RUN(`await service.characterize_file(
    _request["file"], _request["form"], _request["light"], on_progress)`),
    PROCESS_JSON: RUN(`service.load_characterization(
    json.load(open(_request["file"], encoding="utf-8")))`),
    PROCESS_URL: `
import pyodide_http
pyodide_http.patch_all()  # urllib uses the fetch of the browser
` + RUN(`await service.characterize_url(_request["url"], on_progress)`),
};
//# sourceMappingURL=PythonScripts.js.map
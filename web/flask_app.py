import asyncio
import json
import logging
import os
import pathlib
import queue
import tempfile
import threading

import flask
from flask_cors import CORS
from werkzeug.utils import secure_filename

from fmfactlabel import service


STATIC_DIR = '../web'
MAX_UPLOAD_BYTES = 50 * 2**20


app = flask.Flask(__name__,
                  static_url_path='',
                  static_folder=STATIC_DIR,
                  template_folder=STATIC_DIR)
app.config['MAX_CONTENT_LENGTH'] = MAX_UPLOAD_BYTES
CORS(app)


@app.route('/', methods=['GET'])
def index():
    return flask.render_template('index.html', data={})


@app.route('/', methods=['POST'])
def upload_fm():
    fm_file = flask.request.files.get('inputFM')
    if not fm_file or not fm_file.filename:
        return flask.jsonify({'error': 'Feature model not provided.'}), 400
    # The request is not available in the thread that does the work.
    content = fm_file.read()
    filename = fm_file.filename
    form = flask.request.form.to_dict()
    light_fact_label = 'lightFactLabel' in form

    async def characterize(on_progress):
        # The name comes from the client: it must not choose the folder, and two users may
        # upload files with the same name at the same time.
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / (secure_filename(filename) or 'model.uvl')
            path.write_bytes(content)
            return await service.characterize_file(str(path), form, light_fact_label, on_progress)

    return stream(characterize)


@app.route('/uploadJSON', methods=['POST'])
def upload_json():
    json_file = flask.request.files.get('inputCharacterization')
    if not json_file:
        return flask.jsonify({'error': 'Characterization not provided.'}), 400
    content = json_file.read()

    async def load(on_progress):
        on_progress(20, "Reading JSON file...")
        return service.load_characterization(json.loads(content))

    return stream(load)


@app.route('/fromURL', methods=['POST'])
def from_url():
    url = (flask.request.get_json(silent=True) or {}).get('url')
    if not url:
        return flask.jsonify({'error': 'URL not provided.'}), 400
    return stream(lambda on_progress: service.characterize_url(url, on_progress))


def stream(task):
    """Run ``task(on_progress)`` in a thread and send its progress and its result as
    server-sent events."""
    events = queue.Queue()

    def on_progress(percentage, message, detail=None):
        events.put({'type': 'progress', 'p': percentage, 'm': str(message), 'd': str(detail or '')})

    def work():
        try:
            events.put({'type': 'final', 'data': asyncio.run(task(on_progress))})
        except Exception as error:
            app.logger.exception('The fact label could not be generated')
            events.put({'type': 'error', 'msg': str(error)})
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def generate():
        while (event := events.get()) is not None:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    # Without X-Accel-Buffering, nginx keeps the events until the end.
    return flask.Response(generate(), mimetype='text/event-stream',
                          headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


if __name__ == '__main__':
    # For development. In production: gunicorn (see the deployment guide). The debugger lets anyone who
    # reaches the server run code in it, so it has to be asked for and only listens locally.
    logging.basicConfig(level=logging.INFO)
    debug = os.environ.get('FLASK_DEBUG') == '1'
    app.run(host='127.0.0.1' if debug else os.environ.get('HOST', '127.0.0.1'),
            port=int(os.environ.get('PORT', '5000')), debug=debug)

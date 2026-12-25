import functools
import http.server
import json
import pathlib
import sys
import threading

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'web'))

from fmfactlabel import FMCharacterization, service  # noqa: E402
from conftest import MODELS  # noqa: E402

flask_app = pytest.importorskip('flask_app')


@pytest.fixture
def client():
    return flask_app.app.test_client()


@pytest.fixture
def models_url():
    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(
        ('127.0.0.1', 0), functools.partial(Handler, directory=str(MODELS)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}'
    server.shutdown()


def events(response):
    lines = response.get_data(as_text=True).splitlines()
    return [json.loads(line[len('data: '):]) for line in lines if line.startswith('data: ')]


def upload(client, filename, **form):
    with open(MODELS / 'Pizzas.uvl', 'rb') as file:
        return events(client.post('/', data={'inputFM': (file, filename), **form}))


def test_upload_reports_progress_and_result(client):
    received = upload(client, 'Pizzas.uvl', inputAuthor='Ada', inputYear='2026')
    percentages = [e['p'] for e in received if e['type'] == 'progress']
    assert percentages == sorted(percentages) and len(percentages) > 4
    data = received[-1]['data']
    metadata = {p['name']: p['value'] for p in data['JSON_CHARACTERIZATION']['metadata']}
    assert received[-1]['type'] == 'final'
    assert (data['FM_NAME'], metadata['Author'], metadata['Year']) == ('Pizzas', 'Ada', '2026')


@pytest.mark.parametrize('filename', ['../../escaped.uvl', '/tmp/escaped.uvl'])
def test_upload_does_not_choose_the_folder(client, filename):
    before = set(pathlib.Path.cwd().iterdir())
    assert upload(client, filename)[-1]['type'] == 'final'
    assert set(pathlib.Path.cwd().iterdir()) == before
    assert not pathlib.Path('/tmp/escaped.uvl').exists()
    assert not (pathlib.Path.cwd() / '../../escaped.uvl').exists()


def test_errors_are_sent(client):
    received = upload(client, 'Pizzas.txt')
    assert received[-1]['type'] == 'error' and 'Unsupported' in received[-1]['msg']
    assert client.post('/').status_code == 400
    assert client.post('/fromURL', json={}).status_code == 400


def test_saved_label_can_be_loaded_again(client, tmp_path):
    data = FMCharacterization.from_path(str(MODELS / 'Pizzas.uvl')).to_json()
    path = tmp_path / 'label.json'
    path.write_text(json.dumps(data), encoding='utf-8')
    with open(path, 'rb') as file:
        received = events(client.post('/uploadJSON', data={'inputCharacterization': (file, 'l.json')}))
    assert received[-1]['data']['JSON_CHARACTERIZATION'] == data
    with pytest.raises(ValueError):
        service.load_characterization([1, 2])


def test_from_url(client, models_url):
    received = events(client.post('/fromURL', json={'url': f'{models_url}/Pizzas.uvl?token=x'}))
    assert received[-1]['type'] == 'final'
    assert received[-1]['data']['FM_NAME'] == 'Pizzas'
    assert FMCharacterization.from_url(f'{models_url}/Truck.uvl').metadata.name == 'Truck'


def test_local_files_cannot_be_read_by_url(client):
    received = events(client.post('/fromURL', json={'url': (MODELS / 'Pizzas.uvl').as_uri()}))
    assert received[-1]['type'] == 'error'

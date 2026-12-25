import pathlib

import pytest

from fmfactlabel import FMCharacterization

MODELS = pathlib.Path(__file__).parent / 'models'


@pytest.fixture(scope='session')
def label():
    """label('Pizzas') -> {property name: its entry in the JSON}, computed once per model."""
    cache = {}

    def get(name, light=False):
        if (name, light) not in cache:
            data = FMCharacterization.from_path(str(MODELS / f'{name}.uvl'), light).to_json()
            cache[name, light] = {p['name']: p for section in data.values() for p in section}
        return cache[name, light]
    return get

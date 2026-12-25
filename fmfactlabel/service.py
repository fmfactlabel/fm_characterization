"""What the web application asks for, the same for the Flask server and for Pyodide.

Both only have to carry the request here and the progress and the result back.
"""
from typing import Any, Callable, Optional

from fmfactlabel import FMCharacterization


# Field of the web form -> attribute of the metadata
FORM_FIELDS = {
    'inputName': 'name',
    'inputDescription': 'description',
    'inputAuthor': 'author',
    'inputReference': 'reference',
    'inputKeywords': 'tags',
    'inputDomain': 'domains',
    'inputYear': 'year',
}


async def characterize_file(filepath: str, form: Optional[dict[str, str]] = None,
                            light_fact_label: bool = False,
                            on_progress: Optional[Callable] = None) -> dict[str, Any]:
    """The fact label of a feature model file. The metadata of the form, if any, prevail."""
    characterization = await FMCharacterization.from_path_async(
        filepath, light_fact_label, on_progress)
    for field, attribute in FORM_FIELDS.items():
        value = ' '.join(((form or {}).get(field) or '').split())
        if value:
            setattr(characterization.metadata, attribute, value)
    return _result(characterization)


async def characterize_url(url: str, on_progress: Optional[Callable] = None) -> dict[str, Any]:
    """The fact label of the feature model in a URL."""
    return _result(await FMCharacterization.from_url_async(url, on_progress=on_progress))


def load_characterization(data: Any) -> dict[str, Any]:
    """The fact label of a characterization that was saved as JSON."""
    try:
        name = next((p['value'] for p in data['metadata'] if p['name'] == 'Name'), None)
        text = FMCharacterization.json_to_text(data)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError('The file is not a fact label saved as JSON.') from error
    return {'FM_NAME': name or 'Unnamed',
            'JSON_CHARACTERIZATION': data,
            'TXT_CHARACTERIZATION': text}


def _result(characterization: FMCharacterization) -> dict[str, Any]:
    return {'FM_NAME': characterization.metadata.name,
            'JSON_CHARACTERIZATION': characterization.to_json(),
            'TXT_CHARACTERIZATION': str(characterization)}

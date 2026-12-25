import json
import tempfile
from urllib.parse import unquote, urlparse
import pathlib
from typing import Any
import urllib.request
import asyncio

from flamapy.core.exceptions import FlamaException
from flamapy.metamodels.fm_metamodel.models import FeatureModel

from fmfactlabel import FMProperty, FMAnalysis, FMMetadata, FMMetrics
from .fm_utils import read_fm_file


SPACE = ' '
INDENT_MULTIPLIER = 1  # change to 2 if you need more indentation
DOWNLOAD_TIMEOUT = 30  # seconds
MAX_DOWNLOAD_BYTES = 50 * 2**20


class FMCharacterization():
    
    def __init__(self, model: FeatureModel, light_fact_label: bool = False) -> None:
        self.model = model
        self.light_fact_label = light_fact_label
        self.metadata = None
        self.metrics = None
        self.analysis = None
    
    async def generate(self, on_progress: callable = None) -> None:
        if on_progress: 
            on_progress(20, "Generating metadata...")
            await asyncio.sleep(0) # <--- CRUCIAL para Pyodide
        self.metadata = FMMetadata(self.model)

        if on_progress: 
            on_progress(30, "Obtaining structural metrics...")
            await asyncio.sleep(0)
        self.metrics = FMMetrics(self.model)
        await self.metrics.calculate_metrics(on_progress)

        if on_progress: 
            on_progress(40, "Obtaining analytical metrics...")
            await asyncio.sleep(0)
        self.analysis = FMAnalysis(self.model, self.metrics, self.light_fact_label)
        await self.analysis.calculate_analysis(on_progress)

    @staticmethod
    async def from_path_async(fm_filepath: str, light_fact_label: bool = False, on_progress: callable = None) -> 'FMCharacterization':
        """Load characterization from a feature model file."""
        if on_progress: 
            on_progress(10, "Reading feature model...")
            await asyncio.sleep(0)
        fm_model = read_fm_file(fm_filepath)
        characterization = FMCharacterization(fm_model, light_fact_label)
        await characterization.generate(on_progress)
        characterization.metadata.name = get_model_name(fm_filepath)
        return characterization

    @staticmethod
    async def from_url_async(fm_url_filepath: str, light_fact_label: bool = False, on_progress: callable = None) -> 'FMCharacterization':
        """Load characterization from a feature model URL."""
        if on_progress: 
            on_progress(5, "Downloading feature model...")
            await asyncio.sleep(0)
        with tempfile.TemporaryDirectory() as folder:
            fm_filepath = download_file(fm_url_filepath, folder)
            return await FMCharacterization.from_path_async(fm_filepath, light_fact_label, on_progress)
    
    @staticmethod
    def from_path(fm_filepath: str, light_fact_label: bool = False) -> 'FMCharacterization':
        """Load characterization from a feature model file."""
        return asyncio.run(FMCharacterization.from_path_async(fm_filepath, light_fact_label))

    @staticmethod
    def from_url(fm_url_filepath: str, light_fact_label: bool = False) -> 'FMCharacterization':
        """Load characterization from a feature model URL."""
        return asyncio.run(FMCharacterization.from_url_async(fm_url_filepath, light_fact_label))

    def __str__(self) -> str:
        lines = ['METADATA']
        for property in self.metadata.get_metadata():
            name = property.property.name
            value = str(property.value)
            lines.append(f'{name}: {value}')    

        lines.append('METRICS')
        for property in self.metrics.get_metrics():
            indentation = SPACE * get_parents_numbers(property.property)
            name = property.property.name
            value = str(property.value) if property.size is None else str(property.size)
            ratio = f' ({str(property.ratio*100)}%)' if property.ratio is not None else ''
            lines.append(f'{indentation}{name}: {value}{ratio}')    
        
        lines.append('ANALYSIS')
        for property in self.analysis.get_analysis():
            indentation = SPACE * get_parents_numbers(property.property)
            name = property.property.name
            value = str(property.value) if property.size is None else str(property.size)
            ratio = f' ({str(property.ratio*100)}%)' if property.ratio is not None else ''
            lines.append(f'{indentation}{name}: {value}{ratio}')    
        return '\n'.join(lines)

    @staticmethod
    def json_to_text(data: dict) -> str:
        lines = ['METADATA']
        for prop in data.get("metadata", []):
            name = prop.get("name")
            value = str(prop.get("value", "None"))
            lines.append(f"{name}: {value}")

        lines.append('METRICS')
        for prop in data.get("metrics", []):
            indentation = SPACE * (prop.get("level", 0) * INDENT_MULTIPLIER)
            name = prop.get("name")
            value = str(prop["size"]) if prop.get("size") is not None else str(prop.get("value"))
            ratio = prop.get("ratio")
            ratio_str = f" ({round(ratio * 100, 2)}%)" if ratio is not None else ""
            lines.append(f"{indentation}{name}: {value}{ratio_str}")

        lines.append('ANALYSIS')
        for prop in data.get("analysis", []):
            indentation = SPACE * (prop.get("level", 0) * INDENT_MULTIPLIER)
            name = prop.get("name")
            value = str(prop["size"]) if prop.get("size") is not None else str(prop.get("value"))
            ratio = prop.get("ratio")
            ratio_str = f" ({round(ratio * 100, 2)}%)" if ratio is not None else ""
            lines.append(f"{indentation}{name}: {value}{ratio_str}")

        return "\n".join(lines)

    def to_json(self) -> dict[Any]:
        metadata = []
        metrics = []
        analysis = []

        for property in self.metadata.get_metadata():
            metadata.append(property.to_dict())

        for property in self.metrics.get_metrics():
            metrics.append(property.to_dict())

        for property in self.analysis.get_analysis():
            analysis.append(property.to_dict())

        result = {}
        result['metadata'] = metadata
        result['metrics'] = metrics
        result['analysis'] = analysis
        return result

    def to_json_str(self) -> str:
        result = self.to_json()
        return json.dumps(result, indent=4, ensure_ascii=False)

    def to_json_file(self, filepath: str = None) -> None:
        result = self.to_json()
        with open(filepath, 'w', encoding='utf-8') as output_file:
            json.dump(result, output_file, indent=4, ensure_ascii=False)


def get_parents_numbers(property: FMProperty) -> int:
    if property.parent is None:
        return 1
    return 1 + get_parents_numbers(property.parent)


def get_model_name(filepath: str) -> str:
    """The file name without its folders and extensions: models/pizzas.gfm.json -> pizzas"""
    return pathlib.PurePath(filepath).name.split('.')[0]


def download_file(url: str, folder: str) -> str:
    """Download the file of a URL into the folder, with its own name, and return its path.

    Only http(s): urllib would also open the files of this machine (file://).
    """
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https'):
        raise FlamaException(f'Only http and https URLs are supported: {url}')
    filename = pathlib.PurePosixPath(unquote(parsed.path)).name
    if not filename:
        raise FlamaException(f'The URL does not name a file: {url}')
    filepath = pathlib.Path(folder) / filename
    with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT) as response:
        content = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(content) > MAX_DOWNLOAD_BYTES:
        raise FlamaException(f'The file is larger than {MAX_DOWNLOAD_BYTES // 2**20} MiB: {url}')
    filepath.write_bytes(content)
    return str(filepath)

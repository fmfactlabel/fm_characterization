import pathlib
import re
from decimal import Decimal
from typing import Collection

from flamapy.core.exceptions import FlamaException, MalformedModelError
from flamapy.metamodels.fm_metamodel.models import FeatureModel
from flamapy.metamodels.fm_metamodel.transformations import (
    UVLReader, 
    FeatureIDEReader, 
    GlencoeReader,
    AFMReader,
    JSONReader
)


def int_to_scientific_notation(n: int, precision: int = 2) -> str:
    """Convert a large int into scientific notation.
    
    It is required for large numbers that Python cannot convert to float,
    solving the error `OverflowError: int too large to convert to float`.
    """
    # Decimal has no limit of digits, unlike str (sys.set_int_max_str_digits).
    str_n = ''.join(map(str, Decimal(n).as_tuple().digits))
    decimal = str_n[1:precision+1]
    exponent = str(len(str_n) - 1)
    return str_n[0] + '.' + decimal + 'e' + exponent


def get_nof_configuration_as_str(nof_configurations: int, aproximation: str = None) -> str:
    """Return the number of configurations as a string, using scientific notation if the number is large.
    """
    approximation_str = f"{aproximation} " if aproximation is not None else ""
    return f"{approximation_str}{int_to_scientific_notation(nof_configurations) if nof_configurations > 1e6 else nof_configurations}"


def get_ratio(collection1: Collection, collection2: Collection, precision: int = 2) -> float:
    return 0.0 if not collection2 else round(len(collection1) / len(collection2), precision)


def get_percentage_str(value: int | float, precision: int = 4) -> str:
        if value == 0:
            return str(value)
        percentage = value * 100
        format_percentage = '{:.pe}'
        format_percentage = format_percentage.replace('p', str(precision))
        percentage_value = round(percentage, precision)
        return str(percentage_value) if percentage_value > 0 else format_percentage.format(percentage)


def read_fm_file(filename: str) -> FeatureModel:
    try:
        if filename.endswith(".uvl"):
            return UVLReader(filename).transform()
        elif filename.endswith(".xml") or filename.endswith(".fide"):
            return FeatureIDEReader(filename).transform()
        elif filename.endswith(".gfm.json"):
            return GlencoeReader(filename).transform()
        elif filename.endswith(".afm"):
            return AFMReader(filename).transform()
        elif filename.endswith(".json"):
            return JSONReader(filename).transform()
        else:
            raise FlamaException("Unsupported file format")
    except MalformedModelError as e:
        raise FlamaException(f"Error reading feature model from {pathlib.PurePath(filename).name}: {explain_malformed_model(str(e))}") from e
    except Exception as e:
        raise FlamaException(f"Error reading feature model from {pathlib.PurePath(filename).name}: {e}") from e


def explain_malformed_model(message: str) -> str:
    """The problems of the model, for who uses the application and not the library.

    A text without quotes is the usual cause of a name that is not declared: flamapy lost the
    quotes when it exported a model to UVL, at least in 2.5 and 2.6.
    """
    problems = message.split('. Correct the model, or pass')[0] + '.'
    undeclared = re.search(r"'([^']+)', which is not declared", problems)
    if undeclared:
        name = undeclared.group(1)
        problems += (f" There is no feature or attribute called {name}. If it is a text value, "
                     f"write it between single quotes in the model: '{name}'")
    return problems

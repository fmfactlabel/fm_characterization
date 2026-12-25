import asyncio
import logging
import os
import time
from typing import Any, Callable, Optional

from flamapy.core.exceptions import FlamaException
from flamapy.core.isolation import IsolatedCall, processes_available
from flamapy.core.models.language_level import MajorLevel
from flamapy.metamodels.bdd_metamodel import MANIFEST as BDD_MANIFEST
from flamapy.metamodels.bdd_metamodel import operations as bdd_operations
from flamapy.metamodels.bdd_metamodel.transformations import FmToBDD
from flamapy.metamodels.fm_metamodel import operations as fm_operations
from flamapy.metamodels.fm_metamodel.models import FeatureModel, FeatureType
from flamapy.metamodels.pysat_metamodel import operations as sat_operations
from flamapy.metamodels.pysat_metamodel.transformations import FmToPysat
from flamapy.metamodels.z3_metamodel import operations as z3_operations
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3

from fmfactlabel import FMProperties, FMPropertyMeasure, FMMetrics
from .fm_utils import get_ratio, get_nof_configuration_as_str, get_percentage_str


LOGGER = logging.getLogger(__name__)

# Seconds that each expensive step (the BDD, counting with Z3) may take before the label is
# completed without it.
DEFAULT_TIMEOUT = 30.0
# Configurations are only enumerated one by one when there are at most this many.
MAX_SAT_ENUMERATION = 1_000
MAX_Z3_ENUMERATION = 100_000  # stopped at the time limit
MAX_Z3_ENUMERATION_IN_BROWSER = 1_000  # nothing can stop it

ANALYSIS_MESSAGE = "Obtaining analytical metrics..."


class FMAnalysis():
    """The semantic metrics of a feature model.

    The cheap solver goes first: one SAT model answers satisfiability and the core, dead, variant
    and false-optional features in well under a second even on models with thousands of features.
    Compiling a BDD, needed for counting and for the distribution of the configurations, may
    never end, so it is done once for all the metrics that need it, in a process with a time
    limit. Z3 is only used for models beyond the Boolean level.
    """

    def __init__(self,
                 model: FeatureModel,
                 metrics: FMMetrics,
                 light_fact_label: bool = False,
                 timeout: Optional[float] = None) -> None:
        self.fm = model
        self.metrics = metrics
        self.light_fact_label = light_fact_label
        self.timeout = timeout if timeout is not None else default_timeout()

    async def calculate_analysis(self, on_progress: Optional[Callable] = None) -> None:
        self._features = self.metrics.metrics[FMProperties.FEATURES.value]
        self._is_boolean = self.fm.language_level().major == MajorLevel.BOOLEAN
        self._bdd: Optional[dict[str, Any]] = None  # the metrics that need a BDD
        self._z3_analyzed = False
        self._unbounded_features: list[str] = []

        await _report(on_progress, 40, "SAT analysis")
        sat_model = FmToPysat(self.fm).transform()
        self._valid = sat_operations.PySATSatisfiable().execute(sat_model).get_result()
        self._set_backbone(sat_operations.PySATBackbone().execute(sat_model).get_result())
        self._false_optional_features = (
            sat_operations.PySATFalseOptionalFeatures().execute(sat_model).get_result())
        self._boolean_variant_features = self._variant_features

        if self._valid and not self.light_fact_label:
            await _report(on_progress, 50, "BDD analysis")
            self._bdd = await self._run_bdd(on_progress)

        self._count_boolean_configurations(sat_model)
        self._configurations = self._boolean_configurations
        self._approximation = self._boolean_approximation
        if not self._is_boolean:
            await self._analyze_non_boolean(on_progress)
        await _report(on_progress, 95, "Finishing analysis")

    def _set_backbone(self, backbone: dict[str, list[str]]) -> None:
        self._core_features = backbone['core']
        self._dead_features = backbone['dead']
        fixed = set(self._core_features) | set(self._dead_features)
        self._variant_features = [f for f in self._features if f not in fixed]

    async def _run_bdd(self, on_progress: Optional[Callable]) -> Optional[dict[str, Any]]:
        if not processes_available():
            # Nothing can stop the compilation in a browser: do not start one that may not end.
            estimated_ms = BDD_MANIFEST.transformation_cost_at(len(self._features))
            if estimated_ms > self.timeout * 1000:
                LOGGER.warning('The feature model is too large to build its BDD in the browser.')
                return None
        try:
            return await _run_limited(bdd_metrics, self.fm, timeout=self.timeout,
                                      on_progress=on_progress, percentage=50,
                                      detail="BDD analysis")
        except Exception as error:  # the label is completed without these metrics
            LOGGER.warning('No BDD metrics: %s: %s', type(error).__name__, error)
            return None

    def _count_boolean_configurations(self, sat_model: Any) -> None:
        self._boolean_approximation = None
        if not self._valid:
            self._boolean_configurations = 0
        elif self._bdd is not None:
            self._boolean_configurations = self._bdd['configurations']
        else:
            estimation = fm_operations.FMEstimatedConfigurationsNumber().execute(self.fm)
            self._boolean_configurations = estimation.get_result()
            if self.fm.get_constraints():
                if self._boolean_configurations <= MAX_SAT_ENUMERATION:
                    self._boolean_configurations = (
                        sat_operations.PySATConfigurationsNumber().execute(sat_model).get_result())
                else:
                    # The estimation ignores the constraints, but not even without them there
                    # are more configurations than combinations of the variant features.
                    self._boolean_configurations = min(
                        self._boolean_configurations, 2 ** len(self._boolean_variant_features))
                    self._boolean_approximation = '≤'

    async def _analyze_non_boolean(self, on_progress: Optional[Callable]) -> None:
        """Repeat with Z3 what depends on the types and the arithmetic constraints."""
        unbounded = [f.name for f in self.fm.get_features()
                     if f.is_multifeature() and -1 in (f.feature_cardinality.min,
                                                       f.feature_cardinality.max)]
        self._approximation = '≈'
        if not self.light_fact_label:
            await _report(on_progress, 80, "SMT transformation")
            z3_model = FmToZ3(self.fm).transform()
            await _report(on_progress, 85, "SMT analysis")
            self._z3_analyzed = True
            self._valid = z3_operations.Z3Satisfiable().execute(z3_model).get_result()
            self._set_backbone(z3_operations.Z3Backbone().execute(z3_model).get_result())
            self._false_optional_features = (
                z3_operations.Z3FalseOptionalFeatures().execute(z3_model).get_result())
            if not self._valid:
                self._configurations = 0
                self._approximation = None
                return
            bounds = z3_operations.Z3AllFeatureBounds().execute(z3_model).get_result()
            unbounded += [f for f, b in bounds.items() if not b['bounded'] and f not in unbounded]
            if not unbounded:
                await self._count_configurations(z3_model, bounds, on_progress)
        self._unbounded_features = unbounded
        if unbounded:
            self._configurations = float('inf')
            self._approximation = None

    async def _count_configurations(self, z3_model: Any, bounds: dict[str, dict[str, Any]],
                                    on_progress: Optional[Callable]) -> None:
        """The exact number if there are few configurations, else an estimate from the domains.

        The estimate looks at the values of the types and not only at the Boolean configurations:
        a model with a single Boolean configuration may have millions of values to enumerate.
        """
        self._configurations = estimate_configurations(self._boolean_configurations, bounds)
        only_integers = all(b['feature_type'] == FeatureType.INTEGER.name
                            for b in bounds.values())
        limit = MAX_Z3_ENUMERATION if processes_available() else MAX_Z3_ENUMERATION_IN_BROWSER
        if self._configurations > limit:
            return
        if not only_integers and not processes_available():
            return  # the domains of the other types may be infinite, and nothing could stop it
        try:
            self._configurations = await _run_limited(
                count_with_z3, z3_model, timeout=self.timeout, on_progress=on_progress,
                percentage=90, detail="Counting configurations")
            self._approximation = None
        except FlamaException as error:
            LOGGER.warning('The number of configurations is an estimation: %s', error)

    def get_analysis(self) -> list[FMPropertyMeasure]:
        result = []
        result.append(self.fm_valid())
        result.append(self.fm_core_features())
        result.append(self.fm_false_optional_features())
        result.append(self.fm_dead_features())
        result.append(self.fm_variant_features())
        if self._bdd is not None:
            result.append(self.fm_unique_features())
            result.append(self.fm_pure_optional_features())
        result.append(self.fm_configurations_number())
        if not self._is_boolean:
            result.append(self.fm_boolean_configurations_number())
            if self._z3_analyzed:
                result.append(self.fm_unbounded_features())
        result.append(self.fm_total_variability())
        result.append(self.fm_partial_variability())
        if self._bdd is not None:
            result.append(self.fm_homogeneity())
            result.append(self.fm_product_distribution())
            result.append(self.fm_mean_pd())
            result.append(self.fm_std_pd())
            result.append(self.fm_median_pd())
            result.append(self.fm_mad_pd())
            result.append(self.fm_mode_pd())
            result.append(self.fm_min_pd())
            result.append(self.fm_max_pd())
            result.append(self.fm_range_pd())
        return result

    def _features_measure(self, property: FMProperties, features: list[str]) -> FMPropertyMeasure:
        """A set of features, with its ratio to all the features of the model."""
        return FMPropertyMeasure(property.value, features, len(features),
                                 get_ratio(features, self._features))

    def fm_valid(self) -> FMPropertyMeasure:
        return FMPropertyMeasure(FMProperties.VALID.value, 'Yes' if self._valid else 'No')

    def fm_core_features(self) -> FMPropertyMeasure:
        return self._features_measure(FMProperties.CORE_FEATURES, self._core_features)

    def fm_dead_features(self) -> FMPropertyMeasure:
        return self._features_measure(FMProperties.DEAD_FEATURES, self._dead_features)

    def fm_variant_features(self) -> FMPropertyMeasure:
        return self._features_measure(FMProperties.VARIANT_FEATURES, self._variant_features)

    def fm_unique_features(self) -> FMPropertyMeasure:
        return self._features_measure(FMProperties.UNIQUE_FEATURES, self._bdd['unique'])

    def fm_pure_optional_features(self) -> FMPropertyMeasure:
        return self._features_measure(FMProperties.PURE_OPTIONAL_FEATURES,
                                      self._bdd['pure_optional'])

    def fm_false_optional_features(self) -> FMPropertyMeasure:
        return self._features_measure(FMProperties.FALSE_OPTIONAL_FEATURES,
                                      self._false_optional_features)

    def fm_unbounded_features(self) -> FMPropertyMeasure:
        return self._features_measure(FMProperties.UNBOUNDED_FEATURES, self._unbounded_features)

    def fm_configurations_number(self) -> FMPropertyMeasure:
        if self._configurations == float('inf'):
            _configurations_str = '∞ (inf)'
        else:
            _configurations_str = get_nof_configuration_as_str(self._configurations,
                                                               self._approximation)
        return FMPropertyMeasure(FMProperties.CONFIGURATIONS.value, _configurations_str)

    def fm_boolean_configurations_number(self) -> FMPropertyMeasure:
        _boolean_configurations = get_nof_configuration_as_str(self._boolean_configurations,
                                                               self._boolean_approximation)
        return FMPropertyMeasure(FMProperties.BOOLEAN_CONFIGURATIONS.value,
                                 _boolean_configurations)

    def _variability(self, combinations: int) -> str:
        """The share of the combinations of features that are configurations.

        The combinations do not consider the values of the typed features, so neither do the
        configurations: otherwise the result could be of millions."""
        configurations = self._boolean_configurations if self._valid else 0
        return get_percentage_str(configurations / combinations, 2) + "%"

    def fm_total_variability(self) -> FMPropertyMeasure:
        # Without the empty combination: the root is in every configuration.
        return FMPropertyMeasure(FMProperties.TOTAL_VARIABILITY.value,
                                 self._variability(2 ** len(self._features) - 1))

    def fm_partial_variability(self) -> FMPropertyMeasure:
        # FLAME also defines it over 2^n - 1, but here the empty combination counts: a
        # configuration may have no variant feature, only the core ones. Without it, n free
        # features would give more than 100%.
        n_variant = len(self._boolean_variant_features)
        value = self._variability(2 ** n_variant) if n_variant else '0%'
        return FMPropertyMeasure(FMProperties.PARTIAL_VARIABILITY.value, value)

    def fm_homogeneity(self) -> FMPropertyMeasure:
        return FMPropertyMeasure(FMProperties.HOMOGENEITY.value,
                                 get_percentage_str(self._bdd['homogeneity'], 2) + "%")

    def fm_product_distribution(self) -> FMPropertyMeasure:
        return FMPropertyMeasure(FMProperties.PRODUCT_DISTRIBUTION.value, None)

    def _distribution_measure(self, property: FMProperties, statistic: str) -> FMPropertyMeasure:
        value = round(self._bdd['statistics'][statistic], 2)
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return FMPropertyMeasure(property.value, value)

    def fm_mean_pd(self) -> FMPropertyMeasure:
        return self._distribution_measure(FMProperties.PD_MEAN, 'Mean')

    def fm_std_pd(self) -> FMPropertyMeasure:
        return self._distribution_measure(FMProperties.PD_STD, 'Standard deviation')

    def fm_median_pd(self) -> FMPropertyMeasure:
        return self._distribution_measure(FMProperties.PD_MEDIAN, 'Median')

    def fm_mad_pd(self) -> FMPropertyMeasure:
        return self._distribution_measure(FMProperties.PD_MAD, 'Median absolute deviation')

    def fm_mode_pd(self) -> FMPropertyMeasure:
        return self._distribution_measure(FMProperties.PD_MODE, 'Mode')

    def fm_min_pd(self) -> FMPropertyMeasure:
        return self._distribution_measure(FMProperties.PD_MIN, 'Min')

    def fm_max_pd(self) -> FMPropertyMeasure:
        return self._distribution_measure(FMProperties.PD_MAX, 'Max')

    def fm_range_pd(self) -> FMPropertyMeasure:
        return self._distribution_measure(FMProperties.PD_RANGE, 'Range')


def default_timeout() -> float:
    """The FMFACTLABEL_TIMEOUT environment variable, in seconds, or DEFAULT_TIMEOUT."""
    return float(os.environ.get('FMFACTLABEL_TIMEOUT', DEFAULT_TIMEOUT))


def bdd_metrics(model: FeatureModel) -> dict[str, Any]:
    """Every metric that needs a BDD, compiled once. Only plain data, to cross processes."""
    bdd_model = FmToBDD(model).transform()
    probabilities = (
        bdd_operations.BDDFeatureInclusionProbability().execute(bdd_model).get_result())
    distribution = bdd_operations.BDDProductDistribution().execute(bdd_model)
    return {
        'configurations': (
            bdd_operations.BDDConfigurationsNumber().execute(bdd_model).get_result()),
        'unique': list(bdd_operations.BDDUniqueFeatures().execute(bdd_model).get_result()),
        'pure_optional': [f for f, probability in probabilities.items() if probability == 0.5],
        'homogeneity': bdd_operations.BDDHomogeneity().execute(bdd_model).get_result(),
        'statistics': distribution.descriptive_statistics(),
    }


def count_with_z3(z3_model: Any) -> int:
    return z3_operations.Z3ConfigurationsNumber().execute(z3_model).get_result()


def estimate_configurations(boolean_configurations: int,
                            bounds: dict[str, dict[str, Any]]) -> int:
    """Every Boolean configuration with every value of the integer features."""
    total = boolean_configurations
    for bound in bounds.values():
        if bound['feature_type'] == FeatureType.INTEGER.name:
            total *= int(bound['max']) - int(bound['min']) + 1
    return total


async def _run_limited(task: Callable[..., Any], *args: Any, timeout: float,
                       on_progress: Optional[Callable], percentage: int, detail: str) -> Any:
    """Run the task in a process that is stopped at the time limit, reporting that it goes on.

    In a browser there are no processes: the task runs here, without limit.
    """
    if not processes_available():
        return task(*args)
    call = IsolatedCall(task, *args, timeout=timeout, label=detail)
    start = time.monotonic()
    reported = 0
    try:
        while not call.poll(0.02):
            elapsed = int(time.monotonic() - start)
            if elapsed > reported:
                reported = elapsed
                await _report(on_progress, percentage,
                              f"{detail} ({elapsed} s, at most {timeout:g} s)")
        return call.result()
    finally:
        call.kill()


async def _report(on_progress: Optional[Callable], percentage: int, detail: str) -> None:
    if on_progress:
        on_progress(percentage, ANALYSIS_MESSAGE, detail)
        await asyncio.sleep(0)  # lets the browser repaint

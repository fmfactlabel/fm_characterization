import json
import time

import pytest

from flamapy.core.exceptions import FlamaException
from fmfactlabel import FMProperties, FMCharacterization, fm_analysis
from fmfactlabel.fm_utils import get_nof_configuration_as_str
from conftest import MODELS

BOOLEAN = ['JHipster', 'MobilePhone', 'Pizzas', 'Truck', 'mixed_relations']
TYPED = ['Electricity', 'Pizza_z3']


@pytest.mark.parametrize('model', BOOLEAN + TYPED)
def test_every_feature_is_root_solitary_or_grouped(label, model):
    p = label(model)
    parts = [p[name]['value'] for name in ('Root feature', 'Solitary features', 'Grouped features')]
    assert sorted(sum(parts, [])) == sorted(p['Features']['value'])
    solitary = p['Mandatory features']['value'] + p['Optional features']['value']
    assert sorted(solitary) == sorted(p['Solitary features']['value'])


def test_mandatory_lists_the_features_and_not_their_parents(label):
    p = label('Pizzas')
    assert p['Mandatory features']['value'] == ['Topping', 'Size', 'Dough']
    assert p['Optional features']['value'] == ['CheesyCrust']


def test_mandatory_and_optional_ratios_are_over_solitary_features(label):
    p = label('JHipster')
    assert (p['Mandatory features']['size'], p['Mandatory features']['ratio']) == (8, 0.44)
    assert (p['Optional features']['size'], p['Optional features']['ratio']) == (10, 0.56)


def test_solitary_features_whose_parent_also_has_a_group(label):
    p = label('mixed_relations')
    assert p['Solitary features']['value'] == ['A', 'B']
    assert p['Grouped features']['value'] == ['C', 'D']


@pytest.mark.parametrize('model', BOOLEAN + TYPED + ['void'])
def test_ratios_are_shares(label, model):
    assert all(0 <= p['ratio'] <= 1 for p in label(model).values() if p['ratio'] is not None)


@pytest.mark.parametrize('model, configurations', [
    ('JHipster', '26256'), ('MobilePhone', '14'), ('Pizzas', '42'), ('mixed_relations', '4')])
def test_number_of_configurations(label, model, configurations):
    assert label(model)['Configurations']['value'] == configurations


def test_median_absolute_deviation_is_a_median(label):
    # The mean of the deviations, which was reported before, is 1.55.
    assert label('JHipster')['Median absolute deviation']['value'] == 1


def test_large_model_is_complete_or_falls_back(label):
    p = label('busybox_simple')
    assert (p['Core features']['size'], p['Dead features']['size'],
            p['Variant features']['size']) == (119, 0, 989)
    assert p['Configurations']['value'] in ('3.92e196',) or p['Configurations']['value'][0] == '≤'


def test_the_label_is_completed_without_the_bdd(monkeypatch):
    monkeypatch.setenv('FMFACTLABEL_TIMEOUT', '0.2')
    monkeypatch.setattr(fm_analysis, 'bdd_metrics', lambda model: time.sleep(60))
    start = time.monotonic()
    data = FMCharacterization.from_path(str(MODELS / 'Truck.uvl')).to_json()
    assert time.monotonic() - start < 10
    p = {entry['name']: entry for entry in data['analysis']}
    assert p['Satisfiable (valid)']['value'] == 'Yes'
    assert p['Core features']['size'] > 0
    assert p['Configurations']['value'].startswith('≤')
    assert 'Homogeneity' not in p


def test_light_label_has_no_bdd_metrics(label):
    light, full = label('Truck', light=True), label('Truck')
    assert 'Homogeneity' in full and 'Homogeneity' not in light
    for name in ('Core features', 'Dead features', 'False-optional features', 'Variant features'):
        assert light[name] == full[name]


def test_model_without_configurations(label):
    p = label('void')
    assert p['Satisfiable (valid)']['value'] == 'No'
    assert p['Configurations']['value'] == '0'


def test_typed_model_with_large_domains_is_not_enumerated(label):
    p = label('Electricity')
    assert p['Configurations']['value'].startswith('≈')
    assert p['Boolean configurations']['value'] == '32'


def test_typed_model_is_counted_exactly_when_it_is_small(label):
    assert label('Pizzas_z3_groupcardinality')['Configurations']['value'] == '3531'


@pytest.mark.parametrize('light', [False, True])
@pytest.mark.parametrize('model', BOOLEAN + TYPED + ['void'])
def test_variability_is_at_most_100(label, model, light):
    p = label(model, light)
    for name in ('Total variability', 'Partial variability'):
        assert 0 <= float(p[name]['value'].rstrip('%')) <= 100


def test_partial_variability_of_free_features_is_100(tmp_path):
    path = tmp_path / 'free.uvl'
    path.write_text('features\n    Root\n        optional\n            A\n            B\n')
    data = FMCharacterization.from_path(str(path)).to_json()
    p = {entry['name']: entry['value'] for entry in data['analysis']}
    assert (p['Configurations'], p['Partial variability']) == ('4', '100.0%')


def test_partial_variability_of_typed_models_is_about_boolean_configurations(label):
    # Z3 finds 5 variant features, but the 32 Boolean configurations are over 6 of them.
    assert label('Electricity')['Partial variability']['value'] == '50.0%'


def test_estimated_configurations_do_not_exceed_the_variant_combinations(tmp_path):
    # 20 optional features, 19 of them forbidden: 2 configurations, structural estimation 2^20
    names = [f'F{i}' for i in range(20)]
    path = tmp_path / 'dead.uvl'
    path.write_text('features\n    Root\n        optional\n'
                    + ''.join(f'            {n}\n' for n in names)
                    + 'constraints\n' + ''.join(f'    !{n}\n' for n in names[1:]))
    data = FMCharacterization.from_path(str(path), light_fact_label=True).to_json()
    p = {entry['name']: entry['value'] for entry in data['analysis']}
    assert (p['Configurations'], p['Partial variability']) == ('≤ 2', '100.0%')


def test_text_without_quotes_is_explained(tmp_path):
    path = tmp_path / 'unquoted.uvl'
    path.write_text((MODELS / 'Pizza_z3.uvl').read_text().replace("'Margherita'", 'Margherita'))
    with pytest.raises(FlamaException) as error:
        FMCharacterization.from_path(str(path))
    message = str(error.value)
    assert "(line 26)" in message and "between single quotes in the model: 'Margherita'" in message
    assert 'allow_malformed_model' not in message


def test_huge_numbers_have_no_digit_limit():
    assert get_nof_configuration_as_str(123 * 10 ** 9998) == '1.23e10000'


@pytest.mark.parametrize('model', BOOLEAN + TYPED + ['void'])
def test_the_result_is_strict_json(model):
    data = FMCharacterization.from_path(str(MODELS / f'{model}.uvl')).to_json()
    json.dumps(data, allow_nan=False)
    names = [p['name'] for section in data.values() for p in section]
    assert len(names) == len(set(names))
    assert set(names) <= {p.value.name for p in FMProperties}


def test_an_attribute_in_a_constraint_involves_its_feature(label):
    involved = label('Pizza_z3')['Features in constraints']
    assert involved['value'] == ['Big', 'CheesyCrust', 'Ham', 'Name', 'Neapolitan', 'Salami',
                                 'Sicilian', 'SpicyLvl']
    assert involved['ratio'] <= 1
    assert label('Pizza_z3')['Max features per constraint']['value'] == 3

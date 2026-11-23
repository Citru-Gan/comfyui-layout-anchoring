#!/usr/bin/env python3
"""Reproduce paired statistics from the supplied confirmed outcome data.

Python 3.10+ and the standard library are sufficient. Paths are relative to this
package, including a relative --output-dir. Expected results are loaded only
after the statistics and eligibility decisions have been recalculated.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import csv
import hashlib
from itertools import product
import json
import math
from pathlib import Path
from statistics import NormalDist
import sys

ROOT = Path(__file__).resolve().parent.parent
Z = NormalDist().inv_cdf(0.975)
MODELS = ['Illustrious XL v0.1', 'WAI v17', 'Hassaku XL v3.4', 'JANKU v7.77']
SYNTAXES = ['Baseline', 'COUPLE', 'MASK', 'AREA']
ENDPOINTS = ['composition_failure', 'attribute', 'spatial', 'leak_xy', 'leak_yx', 'leak_any']
ENDPOINT_MAP = {'composition_failure': 'composition_failure', 'strict_attribute': 'attribute',
                'spatial_separation': 'spatial', 'any_direction_leakage': 'leak_any'}
STATES = ['confirmed_success', 'confirmed_failure', 'uncertain', 'data_or_technical_missing']
TOLERANCES = {'percentage_points': 1e-10, 'probabilities': 1e-12, 'other_floats': 1e-12}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames is not None and len(reader.fieldnames) == len(set(reader.fieldnames)),
                'CSV header must contain unique field names')
        rows = list(reader)
        require(all(None not in row and all(v is not None for v in row.values()) for row in rows),
                'CSV rows must match the header width')
        return rows


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                    encoding='utf-8')


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Audit:
    """Record scalar comparisons, their tolerances, and every discrepancy."""

    def __init__(self):
        self.checked = 0
        self.differences = []
        self.sections = {}
        self.max_absolute_error = dict.fromkeys(TOLERANCES, 0.0)
        self.max_error_location = dict.fromkeys(TOLERANCES, None)

    def compare(self, actual, expected, location):
        section = location.split('/', 1)[0]
        summary = self.sections.setdefault(section, {'checks': 0, 'differences': 0})
        if isinstance(actual, dict) and isinstance(expected, dict):
            self.compare(sorted(actual), sorted(expected), location + '/keys')
            for key in sorted(set(actual) & set(expected)):
                self.compare(actual[key], expected[key], location + '/' + str(key))
            return
        if isinstance(actual, list) and isinstance(expected, list):
            self.compare(len(actual), len(expected), location + '/length')
            for index, (a, e) in enumerate(zip(actual, expected)):
                self.compare(a, e, location + '/' + str(index))
            return
        self.checked += 1
        summary['checks'] += 1
        detail = {'location': location, 'computed': actual, 'reference': expected}
        if type(actual) in (int, float) and type(expected) in (int, float):
            if isinstance(actual, int) and isinstance(expected, int):
                okay = actual == expected
            else:
                category = ('percentage_points' if '_pp' in location else
                            'probabilities' if any('/' + p in location for p in
                                                   ('p_raw', 'p_exact', 'p_holm')) else 'other_floats')
                error = abs(actual - expected)
                tolerance = TOLERANCES[category]
                okay = math.isfinite(actual) and math.isfinite(expected) and error <= tolerance
                if math.isfinite(error) and error > self.max_absolute_error[category]:
                    self.max_absolute_error[category] = error
                    self.max_error_location[category] = location
                detail.update(absolute_error=error if math.isfinite(error) else None,
                              absolute_tolerance=tolerance, relative_tolerance=0.0)
        else:
            okay = type(actual) is type(expected) and actual == expected
        if not okay:
            summary['differences'] += 1
            self.differences.append(detail)

    def report(self):
        return dict(scalar_checks=self.checked, difference_count=len(self.differences),
                    absolute_tolerances=TOLERANCES, relative_tolerance=0.0,
                    max_absolute_error=self.max_absolute_error,
                    max_error_location=self.max_error_location,
                    sections=self.sections, differences=self.differences)


def exact_mcnemar(b, c):
    require(type(b) is int and type(c) is int and b >= 0 and c >= 0,
            'Discordant counts must be nonnegative integers')
    total = b + c
    if total == 0:
        return 1.0
    tail = min(Fraction(1), 2 * Fraction(sum(math.comb(total, k)
                                            for k in range(min(b, c) + 1)), 2 ** total))
    observed_mass = math.comb(total, b)
    mass_sum = Fraction(sum(math.comb(total, k) for k in range(total + 1)
                            if math.comb(total, k) <= observed_mass), 2 ** total)
    require(tail == mass_sum, 'The exact binomial tail and probability-mass calculations differ')
    return float(tail)


def bp_parts(n, benefit, harm):
    require(n > 0 and 0 <= benefit + harm <= n, 'Invalid Bonett-Price counts')
    center = (benefit - harm) / (n + 2)
    se = math.sqrt(benefit + harm + 2 - (benefit - harm) ** 2 / (n + 2)) / (n + 2)
    x, y = (benefit + 1) / (n + 2), (harm + 1) / (n + 2)
    independent_se = math.sqrt((x + y - (x - y) ** 2) / (n + 2))
    require(math.isclose(se, independent_se, rel_tol=0, abs_tol=1e-14),
            'Equivalent Bonett-Price variance calculations differ')
    return center, se


def bp_a(n, b, c):
    center, se = bp_parts(n, b, c)
    raw = [center - Z * se, center + Z * se]
    return dict(adjusted_center=center, standard_error=se, raw_interval=raw,
                display_interval=[max(-1.0, raw[0]), min(1.0, raw[1])],
                confidence_level=0.95, multiplicity_adjusted=False)


def bp_method(n, benefit, harm):
    center, se = bp_parts(n, benefit, harm)
    low, high = 100 * (center - Z * se), 100 * (center + Z * se)
    return dict(adjusted_center_pp=100 * center, standard_error_pp=100 * se,
                ci95_raw_low_pp=low, ci95_raw_high_pp=high,
                ci95_low_pp=max(-100.0, low), ci95_high_pp=min(100.0, high))


def c1_paired(n, b, c):
    bp_parts(n, b, c)
    center = (b - c) / (n + 2)
    variance = (b + c + 2 - (b - c) ** 2 / (n + 2)) / (n + 2) ** 2
    margin = Z * math.sqrt(variance)
    return dict(difference_pp=100 * (b - c) / n, adjusted_center_pp=100 * center,
                ci95_raw_pp=[100 * (center - margin), 100 * (center + margin)],
                ci95_display_pp=[100 * max(-1, center - margin), 100 * min(1, center + margin)],
                p_exact_two_sided=exact_mcnemar(b, c))


def holm(rows, p_key, id_key, family_name):
    ordered = sorted(rows, key=lambda row: (row[p_key] if row[p_key] is not None else 1.0,
                                           row[id_key]))
    running = 0.0
    trace = []
    for index, row in enumerate(ordered):
        internal = row[p_key] if row[p_key] is not None else 1.0
        multiplier = len(rows) - index
        running = max(running, min(1.0, multiplier * internal))
        independent = min(1.0, max((len(rows) - j) *
                                  (ordered[j][p_key] if ordered[j][p_key] is not None else 1.0)
                                  for j in range(index + 1)))
        require(running == independent, 'Holm step-down and maximum-formula calculations differ')
        trace.append(dict(family=family_name, comparison=row[id_key], rank=index + 1,
                          internal_p=internal, placeholder=row[p_key] is None,
                          multiplier=multiplier, adjusted_internal=running))
        if row[p_key] is not None:
            row.update(p_holm=running, holm_rank=index + 1, family_size=len(rows))
    return trace


def compute_a(pairs, audit):
    require(len(pairs) == 600, 'Experiment A requires 600 pair decisions')
    grouped = defaultdict(list)
    images = {}
    image_groups = defaultdict(dict)
    ledger = []
    for index, pair in enumerate(pairs):
        require(pair['model'] in MODELS and pair['first'] == 'COUPLE'
                and pair['second'] in ['Baseline', 'MASK', 'AREA'], 'Unexpected experiment A comparison')
        expected_id = pair['model'] + ':COUPLE-minus-' + pair['second']
        family = 'A_family_1' if pair['second'] == 'Baseline' else 'A_family_2'
        audit.compare(pair['comparison_id'], expected_id, 'A_input/' + str(index) + '/comparison_id')
        audit.compare(pair['family'], family, 'A_input/' + str(index) + '/family')
        reasons = []
        first, second = pair['first_record'], pair['second_record']
        for label, record in [('COUPLE', first), (pair['second'], second)]:
            require(record['composition_status'] in ('valid', 'invalid', 'uncertain'),
                    'Unexpected experiment A composition state')
            require(type(record['seed_list_item']) is int, 'Experiment A item must be an integer')
            require(record['seed_list_item'] == pair['seed_list_item'] and record['seed'] == pair['seed'],
                    'Experiment A image and pair seed identifiers differ')
            image_id = record['image_id']
            if image_id in images:
                audit.compare(record, images[image_id], 'A_image_reuse/' + image_id)
            else:
                images[image_id] = record
            key = (pair['model'], label)
            item = record['seed_list_item']
            if item in image_groups[key]:
                audit.compare(record, image_groups[key][item], 'A_group_reuse/' + image_id)
            else:
                image_groups[key][item] = record
            if record['composition_status'] != 'valid':
                reasons.append(label + ':composition_' + record['composition_status'])
            elif type(record['attribute_success']) is not int:
                reasons.append(label + ':attribute_' + str(record['attribute_success']))
            else:
                require(record['attribute_success'] in (0, 1), 'Invalid experiment A binary endpoint')
        included = not reasons
        cell = 'n' + str(first['attribute_success']) + str(second['attribute_success']) if included else None
        for field, value in [('included', included), ('exclusion_reasons', reasons), ('cell', cell)]:
            audit.compare(value, pair[field], 'A_input/' + str(index) + '/' + field)
        derived = dict(comparison_id=expected_id, family=family, model=pair['model'], first='COUPLE',
                       second=pair['second'], seed_list_item=pair['seed_list_item'], seed=pair['seed'],
                       included=included, exclusion_reasons=reasons, cell=cell,
                       first_image_id=first['image_id'], second_image_id=second['image_id'],
                       first_composition=first['composition_status'], second_composition=second['composition_status'],
                       first_attribute=first['attribute_success'], second_attribute=second['attribute_success'])
        ledger.append(derived)
        grouped[(pair['model'], pair['second'])].append(derived)
    require(len(images) == 800 and len(image_groups) == 16 and len(grouped) == 12,
            'Experiment A image or condition coverage differs from the design')
    condition_rows = []
    reference_seeds = None
    for model in MODELS:
        for syntax in SYNTAXES:
            group = image_groups[(model, syntax)]
            require(set(group) == set(range(1, 51)), 'Experiment A condition items are not 1 to 50')
            seeds = {item: row['seed'] for item, row in group.items()}
            require(len(set(seeds.values())) == 50, 'Experiment A condition contains duplicate seeds')
            if reference_seeds is None:
                reference_seeds = seeds
            else:
                audit.compare(seeds, reference_seeds, 'A_seed_sets/' + model + '/' + syntax)
            rows = list(group.values())
            require(len({row['condition_id'] for row in rows}) == 1, 'Mixed experiment A condition identifiers')
            comp = Counter(row['composition_status'] for row in rows)
            attrs = Counter(str(row['attribute_success']) for row in rows if row['composition_status'] == 'valid')
            condition_rows.append(dict(model=model, group=syntax, condition=rows[0]['condition_id'], N=len(rows),
                                       composition_valid=comp['valid'], composition_invalid=comp['invalid'],
                                       composition_uncertain=comp['uncertain'], attribute_success=attrs['1'],
                                       attribute_failure=attrs['0'], attribute_uncertain=attrs['uncertain'],
                                       D_attr=attrs['1'] + attrs['0']))
    comparisons = []
    for model in MODELS:
        for second in ['Baseline', 'MASK', 'AREA']:
            rows = sorted(grouped[(model, second)], key=lambda row: row['seed_list_item'])
            require(len(rows) == 50 and {row['seed_list_item'] for row in rows} == set(range(1, 51)),
                    'Experiment A comparison must contain each of the 50 items once')
            cells = Counter(row['cell'] for row in rows if row['included'])
            included = [row['seed_list_item'] for row in rows if row['included']]
            excluded = [row['seed_list_item'] for row in rows if not row['included']]
            reasons = Counter(';'.join(row['exclusion_reasons']) for row in rows if not row['included'])
            n = len(included)
            require(n > 0 and sum(cells.values()) == n, 'Experiment A comparison has no eligible pairs')
            n11, b, c, n00 = (cells[key] for key in ('n11', 'n10', 'n01', 'n00'))
            comparisons.append(dict(comparison_id=rows[0]['comparison_id'], family=rows[0]['family'],
                                    model=model, first='COUPLE', second=second, N_matched=50,
                                    N_paired_eligible=n, N_excluded=50 - n, n11=n11, n10=b, n01=c, n00=n00,
                                    first_success=n11 + b, second_success=n11 + c,
                                    risk_difference=(b - c) / n, risk_difference_pp=100 * (b - c) / n,
                                    bp95=bp_a(n, b, c), p_exact=exact_mcnemar(b, c),
                                    included_seed_list_items=included, excluded_seed_list_items=excluded,
                                    mutually_exclusive_exclusion_reason_counts=dict(reasons)))
    trace = []
    for family, count in [('A_family_1', 4), ('A_family_2', 8)]:
        selected = [row for row in comparisons if row['family'] == family]
        require(len(selected) == count, 'Incorrect experiment A comparison family size')
        trace.extend(holm(selected, 'p_exact', 'comparison_id', family))
    return dict(comparisons=comparisons, condition_summary_reconciliation=condition_rows), ledger, trace


def compute_c1(outcomes, audit):
    require(len(outcomes) == 100 and len({row['image_id'] for row in outcomes}) == 100,
            'Experiment C1 requires 100 unique image outcomes')
    ledger = []
    for index, row in enumerate(outcomes):
        require(row['condition'] in ('COUPLE', 'MASK') and row['composition'] in ('valid', 'invalid', 'uncertain'),
                'Unexpected experiment C1 condition or composition')
        for field in ('attribute', 'spatial'):
            require(row[field] is None or (type(row[field]) is int and row[field] in (0, 1)),
                    'Invalid experiment C1 endpoint')
        included = row['composition'] == 'valid' and row['attribute'] is not None and row['spatial'] is not None
        reason = (None if included else 'composition_' + row['composition']
                  if row['composition'] != 'valid' else 'endpoint_uncertain')
        audit.compare(included, row['included'], 'C1_input/' + str(index) + '/included')
        audit.compare(reason, row['exclusion_reason'], 'C1_input/' + str(index) + '/exclusion_reason')
        ledger.append({**row, 'included': included, 'exclusion_reason': reason,
                       'cell': 'n' + str(row['attribute']) + str(row['spatial']) if included else None})
    results = []
    for condition in ('COUPLE', 'MASK'):
        rows = [row for row in ledger if row['condition'] == condition]
        require(len(rows) == 50 and {row['seed_list_item'] for row in rows} == set(range(1, 51)),
                'Experiment C1 condition must contain each of the 50 items once')
        valid = [row for row in rows if row['composition'] == 'valid']
        determinate = [row for row in rows if row['included']]
        counts = Counter(row['cell'] for row in determinate)
        cells = {key: counts[key] for key in ('n11', 'n10', 'n01', 'n00')}
        lower, upper = [], []
        for row in valid:
            possible = [a - s for a, s in product([0, 1] if row['attribute'] is None else [row['attribute']],
                                                 [0, 1] if row['spatial'] is None else [row['spatial']])]
            lower.append(min(possible))
            upper.append(max(possible))
        results.append(dict(condition=condition, N_total=50, V=len(valid), D=len(determinate), cells=cells,
                            composition=dict(Counter(row['composition'] for row in rows)),
                            attribute_success=cells['n11'] + cells['n10'],
                            spatial_success=cells['n11'] + cells['n01'],
                            attribute_uncertain_V=sum(row['attribute'] is None for row in valid),
                            spatial_uncertain_V=sum(row['spatial'] is None for row in valid),
                            fixed_V_sensitivity_pp=[100 * sum(bound) / len(valid) for bound in (lower, upper)],
                            **c1_paired(len(determinate), cells['n10'], cells['n01'])))
    trace = holm(results, 'p_exact_two_sided', 'condition', 'C1_within_condition_endpoints')
    for row in results:
        row['family'] = 'C1_within_condition_endpoints'
        del row['holm_rank']
    return dict(conditions=results), ledger, trace


def binary(value):
    return int(value) if value in ('0', '1') else None


def available(row):
    return row['technical_available'] == row['structure_available'] == '1'


def applicable(condition, endpoint):
    return (endpoint in ('composition_failure', 'attribute')
            or endpoint == 'spatial' and condition.startswith('C1')
            or endpoint.startswith('leak_') and condition.startswith('C2'))


def endpoint_value(row, endpoint):
    if not available(row) or not applicable(row['condition'], endpoint):
        return None
    if endpoint == 'composition_failure':
        return {'valid': 0, 'invalid': 1}.get(row['composition_status'])
    return binary(row[endpoint + '_value']) if row['composition_status'] == 'valid' else None


def exclusion_reason(row, endpoint):
    if not applicable(row['condition'], endpoint):
        return 'not_measured'
    if row['technical_available'] != '1':
        return 'technical_unavailable'
    if row['structure_available'] != '1':
        return 'structure_unavailable'
    if endpoint != 'composition_failure' and row['composition_status'] != 'valid':
        return 'composition_' + row['composition_status']
    if endpoint_value(row, endpoint) is None:
        return 'endpoint_uncertain'
    return 'eligible'


def composite(row):
    if not available(row):
        return STATES[3]
    if row['composition_status'] == 'invalid':
        return STATES[1]
    if row['composition_status'] == 'uncertain':
        return STATES[2]
    if row['attribute_value'] == '1':
        return STATES[0]
    if row['attribute_value'] == '0':
        return STATES[1]
    require(row['attribute_status'] == 'uncertain', 'Unexpected valid-image attribute state')
    return STATES[2]


def rebuild_method_pairs(master, supplied, audit):
    require(len(master) == 1400 and len(supplied) == 700, 'Expected 1400 images and 700 method pairs')
    require(len({row['image_key'] for row in master}) == 1400, 'Duplicate master image key')
    require(len({row['eval_id'] for row in master}) == 1400, 'Duplicate master evaluation identifier')
    joined = defaultdict(dict)
    for row in master:
        key = (row['condition'], row['seed'])
        require(row['side'] in ('method', 'native') and row['side'] not in joined[key],
                'Master contains duplicate side for condition and seed')
        require(row['composition_status'] in ('valid', 'invalid', 'uncertain'), 'Invalid composition state')
        require(row['technical_available'] in ('0', '1') and row['structure_available'] in ('0', '1'),
                'Invalid technical or structure availability')
        observed = int(row['observed_persons']) if row['observed_persons'] else None
        expected = int(row['expected_persons'])
        foreign = row['foreign_figure']
        derived_composition = ('invalid' if (observed is not None and observed != expected) or foreign == 'yes'
                               else 'valid' if observed == expected and foreign == 'no' else 'uncertain')
        audit.compare(derived_composition, row['composition_status'],
                      'method_master/' + row['image_key'] + '/composition_status')
        audit.compare({'valid': 0, 'invalid': 1}.get(derived_composition), binary(row['composition_failure_value']),
                      'method_master/' + row['image_key'] + '/composition_failure_value')
        joined[key][row['side']] = row
    require(len(joined) == 700 and all(set(sides) == {'method', 'native'} for sides in joined.values()),
            'Condition and seed join does not yield 700 complete pairs')
    require(len({row['pair_id'] for row in supplied}) == 700, 'Duplicate supplied pair identifier')
    require(len({(row['condition'], row['seed']) for row in supplied}) == 700, 'Duplicate supplied condition and seed')
    rebuilt = []
    # Preserve supplied row order only; all pairing and outcomes come from the master.
    for supplied_pair in supplied:
        key = (supplied_pair['condition'], supplied_pair['seed'])
        require(key in joined, 'Supplied pair has no master condition and seed match')
        method, native = joined[key]['method'], joined[key]['native']
        require(method['item'] == native['item'] and method['pair_id'] == native['pair_id'],
                'Same-seed pair has inconsistent item or pair identifier')
        pair = dict(pair_id=method['pair_id'], condition=method['condition'], item=method['item'], seed=method['seed'])
        for side, row in [('native', native), ('method', method)]:
            pair.update({side + '_image_key': row['image_key'], side + '_eval_id': row['eval_id'],
                         side + '_composition': row['composition_status']})
        for endpoint in ENDPOINTS:
            mv, nv = endpoint_value(method, endpoint), endpoint_value(native, endpoint)
            eligible = mv is not None and nv is not None
            pair[endpoint + '_method'] = method[endpoint + '_value']
            pair[endpoint + '_native'] = native[endpoint + '_value']
            pair[endpoint + '_eligible'] = str(int(eligible))
            pair[endpoint + '_cell'] = str(mv) + str(nv) if eligible else ''
            pair[endpoint + '_exclusion'] = ('' if eligible else 'method:' + exclusion_reason(method, endpoint)
                                              + ';native:' + exclusion_reason(native, endpoint))
        for endpoint in ('spatial', 'leak_any'):
            pair['attribute_' + endpoint + '_joint_eligible'] = str(int(
                pair['attribute_eligible'] == pair[endpoint + '_eligible'] == '1'))
        audit.compare(pair, supplied_pair, 'method_pairs/' + pair['pair_id'])
        rebuilt.append(pair)
    conditions = {row['condition'] for row in master}
    require(len(conditions) == 14, 'Method comparison design requires 14 conditions')
    for condition in conditions:
        for side in ('native', 'method'):
            rows = [row for row in master if row['condition'] == condition and row['side'] == side]
            require(len(rows) == 50 and {int(row['item']) for row in rows} == set(range(1, 51)),
                    'Method condition and side must contain each of the 50 items once')
    return rebuilt, joined


def compute_method(master, pairs, plan, audit):
    comparisons = plan['inference']['comparisons']
    require(plan['inference']['family_size'] == len(comparisons) == 32, 'Method family must retain all 32 comparisons')
    require([row['id'] for row in comparisons] == list(range(1, 33)), 'Method comparison identifiers must be 1 to 32')
    require(Counter(row['endpoint'] for row in comparisons) ==
            {'composition_failure': 14, 'strict_attribute': 14, 'spatial_separation': 1, 'any_direction_leakage': 3},
            'Unexpected method endpoint family composition')
    require(plan['preregistered'] is False, 'The supplied plan is not preregistered')
    rebuilt, joined = rebuild_method_pairs(master, pairs, audit)
    results, ledger = [], []
    for comparison in comparisons:
        endpoint = ENDPOINT_MAP[comparison['endpoint']]
        require(comparison['preferred_difference'] in ('native_minus_method', 'method_minus_native'),
                'Unexpected comparison direction')
        rows = [row for row in rebuilt if row['condition'] == comparison['condition']]
        require(len(rows) == 50, 'Every method comparison must have 50 planned pairs')
        cells, reasons = Counter(), Counter()
        for pair in rows:
            sides = joined[(pair['condition'], pair['seed'])]
            method, native = sides['method'], sides['native']
            mv, nv = endpoint_value(method, endpoint), endpoint_value(native, endpoint)
            eligible = mv is not None and nv is not None
            cell = str(mv) + str(nv) if eligible else ''
            reason = pair[endpoint + '_exclusion']
            if eligible:
                cells[cell] += 1
            else:
                reasons[reason] += 1
            ledger.append(dict(comparison_id=comparison['id'], condition=comparison['condition'],
                               endpoint=comparison['endpoint'], pair_id=pair['pair_id'], item=pair['item'],
                               seed=pair['seed'], method_image_key=method['image_key'], native_image_key=native['image_key'],
                               method_composition=method['composition_status'], native_composition=native['composition_status'],
                               method_value=mv, native_value=nv, eligible=int(eligible), cell=cell, exclusion=reason))
        n = sum(cells.values())
        down = comparison['preferred_difference'] == 'native_minus_method'
        benefit, harm = (cells['01'], cells['10']) if down else (cells['10'], cells['01'])
        interval = bp_method(n, benefit, harm) if n else dict.fromkeys(
            ['adjusted_center_pp', 'standard_error_pp', 'ci95_raw_low_pp', 'ci95_raw_high_pp', 'ci95_low_pp', 'ci95_high_pp'])
        results.append(dict(id=comparison['id'], condition=comparison['condition'], endpoint=comparison['endpoint'],
                            planned_pairs=50, eligible_pairs=n, excluded_pairs=50 - n,
                            n11=cells['11'], n10=cells['10'], n01=cells['01'], n00=cells['00'],
                            method_event_1=cells['11'] + cells['10'], native_event_1=cells['11'] + cells['01'],
                            method_event_1_pct=100 * (cells['11'] + cells['10']) / n if n else None,
                            native_event_1_pct=100 * (cells['11'] + cells['01']) / n if n else None,
                            benefit_pairs=benefit, harm_pairs=harm, direction=comparison['preferred_difference'],
                            event_meaning='failure_or_leakage' if down else 'success',
                            improvement_pp=100 * (benefit - harm) / n if n else None, **interval,
                            p_raw=exact_mcnemar(cells['10'], cells['01']) if n else None, p_holm=None,
                            holm_rank=None, family_size=32, significant_holm=None,
                            status='estimable' if n else 'not_estimable', result=None,
                            exclusion_counts=json.dumps(dict(reasons), ensure_ascii=False, sort_keys=True)))
    trace = holm(results, 'p_raw', 'id', 'method_comparisons_32')
    for row in results:
        if row['p_raw'] is None:
            row['result'] = 'not_estimable'
        else:
            row['significant_holm'] = row['p_holm'] < 0.05
            row['result'] = (('significant_improvement' if row['improvement_pp'] > 0 else 'significant_deterioration')
                             if row['significant_holm'] else 'not_significant')
    require(len(ledger) == 1600, 'Expected 1600 method eligibility decisions')
    return results, ledger, trace, rebuilt


def compute_full50(master, pairs, comparisons):
    conditions = [row['condition'] for row in comparisons[:14]]
    require(len(set(conditions)) == 14, 'Expected 14 distinct full-50 conditions')
    image_fields = ('image_key', 'eval_id', 'pair_id', 'condition', 'side', 'item', 'seed',
                    'composition_status', 'attribute_status', 'attribute_value')
    images = [{**{key: row[key] for key in image_fields}, 'composite_state': composite(row)} for row in master]
    states = {row['image_key']: row['composite_state'] for row in images}
    pair_rows = [{**{key: pair[key] for key in ('pair_id', 'condition', 'item', 'seed', 'method_image_key', 'native_image_key')},
                  'method_state': states[pair['method_image_key']], 'native_state': states[pair['native_image_key']]}
                 for pair in pairs]
    summaries, transitions = [], []
    for condition in conditions:
        for side in ('native', 'method'):
            selected = [row for row in images if row['condition'] == condition and row['side'] == side]
            counts = Counter(row['composite_state'] for row in selected)
            require(len(selected) == sum(counts.values()) == 50, 'Full-50 side denominator differs from 50')
            missing = counts[STATES[3]]
            summaries.append(dict(condition=condition, side=side, planned_N=50, **{s: counts[s] for s in STATES},
                                  confirmed_success_pct=counts[STATES[0]] * 2.0,
                                  possible_low_pct=counts[STATES[0]] * 2.0 if not missing else None,
                                  possible_high_pct=(counts[STATES[0]] + counts[STATES[2]]) * 2.0 if not missing else None,
                                  bound_type='logical_range_not_CI' if not missing else 'not_reported_with_missing'))
        counts = Counter((row['method_state'], row['native_state']) for row in pair_rows if row['condition'] == condition)
        require(sum(counts.values()) == 50, 'Full-50 transition denominator differs from 50')
        transitions.append(dict(condition=condition, planned_pairs=50,
                                **{'M_' + m + '__N_' + n: counts[(m, n)] for m in STATES for n in STATES}))
    return dict(full50_image_states_1400=images, full50_paired_states_700=pair_rows,
                full50_side_summary_28=summaries, full50_transition_tables_14=transitions)


def write_table(directory, name, rows):
    write_json(directory / (name + '.json'), rows)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with (directory / (name + '.csv')).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False, allow_nan=False)
                             if isinstance(value, (list, dict)) else value for key, value in row.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', default='results', help='Output directory; relative paths start at the package root')
    args = parser.parse_args()
    output = Path(args.output_dir)
    if not output.is_absolute():
        output = ROOT / output
    output = output.resolve()
    for protected in (ROOT, ROOT / 'data', ROOT / 'expected', ROOT / 'scripts'):
        require(output != protected and (protected == ROOT or protected not in output.parents),
                'Output directory must not overwrite the package root, data, expected results, or scripts')
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / 'validation_report.json'
    write_json(report_path, dict(status='running'))
    audit = Audit()
    try:
        input_files = [ROOT / 'data' / name for name in (
            'experiment_a_pairs.json', 'experiment_c1_outcomes.json', 'evaluation_master.csv',
            'method_pairs.csv', 'analysis_plan.json')]
        input_hashes = {path.relative_to(ROOT).as_posix(): sha256(path) for path in input_files}
        a, a_ledger, a_trace = compute_a(read_json(input_files[0]), audit)
        c1, c1_ledger, c1_trace = compute_c1(read_json(input_files[1]), audit)
        master, supplied_pairs, plan = read_csv(input_files[2]), read_csv(input_files[3]), read_json(input_files[4])
        method, method_ledger, method_trace, rebuilt_pairs = compute_method(master, supplied_pairs, plan, audit)
        full50 = compute_full50(master, rebuilt_pairs, plan['inference']['comparisons'])
        computed = dict(experiment_a_statistics=a, experiment_c1_statistics=c1,
                        method_comparisons_32=method, **full50)
        # Reference files are used only here, after every result is calculated.
        reference_hashes = {}
        for name, result in computed.items():
            path = ROOT / 'expected' / (name + '.json')
            reference_hashes[path.relative_to(ROOT).as_posix()] = sha256(path)
            audit.compare(result, read_json(path), name)
        for name, digest in {**input_hashes, **reference_hashes}.items():
            audit.compare(sha256(ROOT / name), digest, 'file_integrity/' + name)
        summary = dict(experiment_a_comparisons=len(a['comparisons']), experiment_a_unique_images=800,
                       experiment_a_pair_decisions=len(a_ledger), experiment_c1_comparisons=len(c1['conditions']),
                       experiment_c1_images=len(c1_ledger), method_images=len(master), method_pairs=len(rebuilt_pairs),
                       method_comparisons=len(method), method_estimable=sum(row['eligible_pairs'] > 0 for row in method),
                       method_not_estimable=sum(row['eligible_pairs'] == 0 for row in method),
                       method_pair_decisions=len(method_ledger), family_sizes=[4, 8, 2, 32],
                       full50_image_states=len(full50['full50_image_states_1400']),
                       full50_paired_states=len(full50['full50_paired_states_700']),
                       full50_side_summaries=len(full50['full50_side_summary_28']),
                       full50_transition_tables=len(full50['full50_transition_tables_14']))
        report = dict(status='failed' if audit.differences else 'passed', summary=summary,
                      input_sha256=input_hashes, reference_sha256=reference_hashes,
                      script_sha256=sha256(Path(__file__)), **audit.report())
        if audit.differences:
            write_json(report_path, report)
            print(json.dumps(dict(status='failed', differences=len(audit.differences)), ensure_ascii=False))
            return 1
        for name, result in computed.items():
            if isinstance(result, list):
                write_table(output, name, result)
            else:
                write_json(output / (name + '.json'), result)
        write_table(output, 'experiment_a_comparisons_12', a['comparisons'])
        write_table(output, 'experiment_a_condition_summary_16', a['condition_summary_reconciliation'])
        write_table(output, 'experiment_a_pair_eligibility_600', a_ledger)
        write_table(output, 'experiment_c1_conditions_2', c1['conditions'])
        write_table(output, 'experiment_c1_image_eligibility_100', c1_ledger)
        write_table(output, 'method_pair_eligibility_1600', method_ledger)
        write_table(output, 'method_pairs_reconstructed_700', rebuilt_pairs)
        write_table(output, 'holm_correction_trace_46', a_trace + c1_trace + method_trace)
        write_json(output / 'statistical_conventions.json', dict(
            confidence_level=0.95, normal_quantile=Z, interval='Bonett-Price adjusted-Wald',
            interval_multiplicity_adjusted=False, difference_units='percentage points for fields ending in _pp',
            experiment_a_bp95_units='proportion; multiply raw_interval and display_interval by 100 for percentage points',
            experiment_a_direction='COUPLE success minus comparator success',
            experiment_c1_direction='attribute success minus spatial success within the same image',
            method_cell_order='method_native', method_direction='preferred_difference in analysis_plan.json',
            mcnemar='exact two-sided binomial conditional on discordant pairs',
            zero_eligible='not estimable; effect, interval, raw p and adjusted p remain null',
            positive_eligible_zero_discordant='exact p = 1',
            holm_families=[4, 8, 2, 32],
            holm_missing='p = 1 placeholders only within the correction trace; the family remains 32',
            full50='Four distinct states; logical uncertainty ranges are not confidence intervals',
            plan_timing=plan['timing'], preregistered=plan['preregistered']))
        report['output_sha256'] = {path.name: sha256(path) for path in sorted(output.iterdir())
                                   if path.is_file() and path != report_path}
        write_json(report_path, report)
        print(json.dumps(dict(status='passed', **summary,
                              max_absolute_error=audit.max_absolute_error), ensure_ascii=False, indent=2))
        return 0
    except Exception as error:
        write_json(report_path, dict(status='failed',
                                    error_type=type(error).__name__, error=str(error), **audit.report()))
        print(json.dumps(dict(status='failed', error_type=type(error).__name__, error=str(error)),
                         ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())

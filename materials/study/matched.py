"""Match 13-week historical periods on calendar, workload and national supply.

The two primary contrasts and matching rules are defined before outcomes enter
the comparison. --self-test uses synthetic inputs."""
import argparse
import csv
import hashlib
import json
from itertools import combinations
from pathlib import Path

import networkx as nx
import numpy as np


YEARS = tuple(range(1951, 2026))
HUBS = ('京津冀', '内蒙古', '甘肃', '宁夏', '成渝', '贵州', '长三角', '粤港澳')
HUB_PAIRS = tuple(combinations(range(8), 2))
HUB_RATES = ['weak_fraction_' + str(i + 1) for i in range(8)]
EXPOSURES = ('synchrony', 'persistence')
ARMS = ('local_now', 'pool_now', 'local_d1', 'pool_d1', 'local_d2', 'pool_d2')
CALIPER = 0.05
SOURCE = Path('data/climate/weekly_supply_1951_2025.npy')
PRIMARY_FORMULAS = {'synchrony': 'pool_now - local_now', 'persistence': 'pool_d2 - pool_now'}
SEED = 340075


def csv_read(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def csv_write(path, rows, empty_columns=()):
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else list(empty_columns))
        writer.writeheader()
        writer.writerows(rows)


def put_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')


def period_features(energy, years):
    """Weak = strictly below the fixed retrospective site/week pooled-year median."""
    energy = np.asarray(energy, dtype=float)
    if energy.shape != (len(years), 52, 8) or not np.isfinite(energy).all() or (energy < 0).any():
        raise ValueError('Expected finite nonnegative year x 52 x 8 available green energy.')
    weak = energy < np.median(energy, axis=0)
    rows = []
    for y, year in enumerate(years):
        for q in range(4):
            segment = slice(q * 13, (q + 1) * 13)
            flags = weak[y, segment]
            counts = flags.sum(axis=0)
            rates = counts / 13.0
            count_per_week = flags.sum(axis=1)
            common_pairs = int(np.sum(count_per_week * (count_per_week - 1) // 2))
            independent_pairs = sum(int(counts[i] * counts[j]) for i, j in HUB_PAIRS)
            observed_sync = common_pairs / (28 * 13)
            expected_sync = independent_pairs / (28 * 13**2)
            common_edges = int(np.count_nonzero(flags[:-1] & flags[1:]))
            independent_edges = int(np.sum(counts * (counts-1)))
            observed_persist = common_edges / (8 * 12)
            expected_persist = independent_edges / (8 * 13 * 12)
            # Compute score numerators exactly so mathematical ties remain ties at tertile cutoffs.
            row = dict(year=int(year), quarter=q + 1, supply=float(energy[y, segment].sum()),
                       synchrony=(13 * common_pairs - independent_pairs) / (28 * 13**2),
                       persistence=(13 * common_edges - independent_edges) / (8 * 13 * 12),
                       observed_synchrony=float(observed_sync), expected_synchrony=float(expected_sync),
                       observed_persistence=float(observed_persist), expected_persistence=float(expected_persist),
                       weak_fraction=float(rates.mean()))
            row.update(zip(HUB_RATES, map(float, rates)))
            rows.append(row)
    return rows


def read_contract(rows, periods):
    """Check complete issue-cohort coverage, contract scale, and feasible delivery counts."""
    expected = {(r['year'], r['quarter']): r for r in periods}
    by_period = {}
    for raw in rows:
        key = (int(raw['year']), int(raw['quarter']))
        if key not in expected or key in by_period:
            raise ValueError('Unexpected or duplicate contract period %s' % (key,))
        row = {col: float(raw[col]) for col in ('supply', 'issued', *ARMS)}
        if not np.isfinite(list(row.values())).all() or row['issued'] <= 0:
            raise ValueError('Invalid issue cohort %s' % (key,))
        if not np.isclose(row['supply'], expected[key]['supply'], rtol=2e-8, atol=1e-6):
            raise ValueError('Contract supply disagrees with the meteorological archive in %s' % (key,))
        tol = max(1e-6, 1e-8 * row['issued'])
        if min(row[c] for c in ARMS) < -tol or max(row[c] for c in ARMS) > row['issued'] + tol:
            raise ValueError('Impossible completed quantity %s' % (key,))
        # Enabling delay can shift which release cohort is served when supplies compete.
        # Scenario ordering is checked by the settlement engine at its full-year horizon.
        by_period[key] = row
    if set(by_period) != set(expected):
        raise ValueError('Contract coverage does not equal complete supply coverage.')
    return by_period


def label_periods(periods):
    """Freeze same-quarter thresholds on the full sample for all omission analyses."""
    cuts = []
    for q in range(1, 5):
        group = [r for r in periods if r['quarter'] == q]
        for exposure in EXPOSURES:
            low, high = np.quantile([r[exposure] for r in group], [1/3, 2/3])
            cuts.append(dict(quarter=q, exposure=exposure, low=float(low), high=float(high)))
            for row in group:
                score = row[exposure]
                if low == high and score == low:
                    label = 'middle_tie'
                elif score <= low:
                    label = 'low'
                elif score >= high:
                    label = 'high'
                else:
                    label = 'middle'
                row[exposure + '_group'] = label
    return cuts


def candidate_edges(periods, exposure):
    edges = []
    for quarter in range(1, 5):
        group = [r for r in periods if r['quarter'] == quarter]
        high = [r for r in group if r[exposure + '_group'] == 'high']
        low = [r for r in group if r[exposure + '_group'] == 'low']
        for a in high:
            for b in low:
                if not np.isclose(a['issued'], b['issued'], rtol=1e-12, atol=1e-8):
                    continue
                denom = (a['supply'] + b['supply']) / 2
                diff = (a['supply'] - b['supply']) / denom if denom else 0.0
                if abs(diff) <= CALIPER + 1e-14:
                    edges.append((a, b, diff))
    return sorted(edges, key=lambda e: (e[0]['year'], e[1]['year'], e[0]['quarter']))


def match(edges, included):
    """A graph vertex is a year. Even two periods in different quarters cannot reuse a year."""
    admissible = [e for e in edges if e[0]['year'] in included and e[1]['year'] in included]
    best = {}
    for a, b, diff in admissible:
        key = tuple(sorted((a['year'], b['year'])))
        priority = (round(abs(diff) * 1e12), a['quarter'], a['year'])
        if key not in best or priority < best[key][0]:
            best[key] = (priority, (a, b, diff))
    graph = nx.Graph()
    graph.add_nodes_from(sorted(included))
    # At fixed cardinality a unit of rounded gap dominates the total possible tie costs.
    tie_scale = (len(included) // 2 + 1) * (len(best) + 1)
    for rank, key in enumerate(sorted(best)):
        gap = best[key][0][0]
        graph.add_edge(*key, weight=-(gap * tie_scale + rank))
    matching = nx.max_weight_matching(graph, maxcardinality=True, weight='weight')
    selected = [best[tuple(sorted(pair))][1] for pair in matching]
    selected.sort(key=lambda e: (e[0]['quarter'], e[0]['year'], e[1]['year']))
    return admissible, selected


def contributions(row, exposure, deadline=2):
    """Ordered, nonoverlapping increments. Descriptive Shapley averages both orders."""
    now = row['pool_now'] - row['local_now']
    delay_after_pool = row['pool_d%d' % deadline] - row['pool_now']
    delay_alone = row['local_d%d' % deadline] - row['local_now']
    space_after_delay = row['pool_d%d' % deadline] - row['local_d%d' % deadline]
    if exposure == 'synchrony':
        return now, (now + space_after_delay) / 2.0
    return delay_after_pool, (delay_after_pool + delay_alone) / 2.0


def evaluate_pairs(pairs, sample, exposure, with_reserve):
    results = []
    for a, b, diff in pairs:
        volume = a['issued']
        scale = 10000.0 / volume
        ka, kb = (a['year'], a['quarter']), (b['year'], b['quarter'])
        primary_a, shapley_a = contributions(a, exposure)
        primary_b, shapley_b = contributions(b, exposure)
        d1_a = contributions(a, exposure, 1)[0]
        d1_b = contributions(b, exposure, 1)[0]
        res_a = contributions(with_reserve[ka], exposure)[0]
        res_b = contributions(with_reserve[kb], exposure)[0]
        row = dict(sample=sample, exposure=exposure, quarter=a['quarter'], high_year=a['year'],
                   low_year=b['year'], issued=volume, high_exposure=a[exposure], low_exposure=b[exposure],
                   high_supply=a['supply'], low_supply=b['supply'], supply_gap_pct=100 * diff,
                   delta_weak_fraction_pp=100 * (a['weak_fraction'] - b['weak_fraction']),
                   high_rescue_per10k=primary_a * scale, low_rescue_per10k=primary_b * scale,
                   delta_per10k=(primary_a - primary_b) * scale,
                   d1_delta_per10k=(d1_a - d1_b) * scale, reserve_delta_per10k=(res_a - res_b) * scale,
                   shapley_delta_per10k=(shapley_a - shapley_b) * scale,
                   delta_local_delay_per10k=((a['local_d2']-a['local_now'])-(b['local_d2']-b['local_now'])) * scale)
        results.append(row)
    return results


def inference(differences, weights, seed):
    """Sign-flip tests use paired contributions; bootstrap resamples entire pairs."""
    n = len(differences)
    if n < 2:
        return None, None, None, 'insufficient_pairs'
    rng = np.random.default_rng(seed)
    weighted = differences * weights
    replicates = rng.integers(0, n, size=(20000, n))
    boot = weighted[replicates].sum(axis=1) / weights[replicates].sum(axis=1)
    left, right = np.quantile(boot, [0.025, 0.975])
    # Both tails at equal absolute distance. Allow just floating-point roundoff at ties.
    target = abs(weighted.sum()) - 32 * np.finfo(float).eps * np.sum(np.abs(weighted))
    upper_count = 0
    if n <= 16:
        reps = 1 << n
        for start in range(0, reps, 2048):
            idx = np.arange(start, min(start+2048, reps), dtype=np.int64)[:, None]
            signs = 2 * ((idx >> np.arange(n)) & 1) - 1
            upper_count += int(np.count_nonzero(np.abs(np.sum(signs * weighted, axis=1)) >= target))
        p = upper_count / reps
        method = 'exact_pair_sign_flip'
    else:
        reps = 99999
        for start in range(0, reps, 2048):
            signs = 2 * rng.integers(0, 2, size=(min(2048, reps-start), n)) - 1
            upper_count += int(np.count_nonzero(np.abs(np.sum(signs * weighted, axis=1)) >= target))
        p = (upper_count + 1) / (reps + 1)
        method = 'monte_carlo_pair_sign_flip_99999'
    return float(left), float(right), float(p), method


def summarize(rows, sample, exposure):
    weights = np.array([r['issued'] for r in rows], dtype=float)
    def average(col):
        return float(np.average([r[col] for r in rows], weights=weights)) if rows else None
    effect = average('delta_per10k')
    reserve_effect = average('reserve_delta_per10k')
    metrics = dict(sample=sample, exposure=exposure, n_pairs=len(rows), n_years=2 * len(rows),
                   total_issued_per_group=float(weights.sum()), high_rescue_per10k=average('high_rescue_per10k'),
                   low_rescue_per10k=average('low_rescue_per10k'), effect_per10k=effect,
                   ci_low=None, ci_high=None, p_two_sided=None, p_holm=None,
                   inference_method='descriptive_rematch', d1_effect_per10k=average('d1_delta_per10k'),
                   reserve_effect_per10k=reserve_effect,
                   reserve_direction_agrees=None if effect is None else bool(np.sign(reserve_effect) == np.sign(effect)),
                   shapley_effect_per10k=average('shapley_delta_per10k'),
                   local_delay_effect_per10k=average('delta_local_delay_per10k'),
                   positive_pairs=sum(r['delta_per10k'] > 0 for r in rows),
                   negative_pairs=sum(r['delta_per10k'] < 0 for r in rows),
                   zero_pairs=sum(r['delta_per10k'] == 0 for r in rows))
    if sample == 'all':
        diffs = np.array([r['delta_per10k'] for r in rows])
        ci_lo, ci_hi, p, method = inference(diffs, weights, SEED + EXPOSURES.index(exposure))
        metrics.update(ci_low=ci_lo, ci_high=ci_hi, p_two_sided=p, inference_method=method)
    return metrics


def holm_two(primary):
    # The planned family always contains two tests, including unestimable ones.
    ordered = sorted(primary, key=lambda r: r['p_two_sided'] if r['p_two_sided'] is not None else 1.0)
    running = 0.0
    for i, row in enumerate(ordered):
        if row['p_two_sided'] is not None:
            running = max(running, min(1.0, (2-i) * row['p_two_sided']))
            row['p_holm'] = running


def coverage_rows(sample, exposure, periods, candidates, pairs):
    degree = {}
    for a, b, _ in candidates:
        for r in (a, b):
            key = (r['year'], r['quarter'])
            degree[key] = degree.get(key, 0) + 1
    used = {(r['year'], r['quarter']) for a, b, _ in pairs for r in (a, b)}
    out = []
    for r in periods:
        key = (r['year'], r['quarter'])
        group = r[exposure + '_group']
        if key in used:
            status = 'matched'
        elif group not in ('high', 'low'):
            status = 'middle_or_tie'
        elif degree.get(key, 0):
            status = 'eligible_unselected_year_exclusivity_or_minimum_gap'
        else:
            status = 'no_equal_task_opposite_group_within_caliper'
        out.append(dict(sample=sample, exposure=exposure, year=key[0], quarter=key[1],
                        group=group, n_eligible_partners=degree.get(key, 0), status=status))
    return out


def balance_rows(sample, exposure, pairs):
    if not pairs:
        return []
    weights = [a['issued'] for a, _, _ in pairs]
    out = []
    for metric in ['supply', 'issued', *EXPOSURES, 'weak_fraction', *HUB_RATES]:
        a = np.array([hi[metric] for hi, _, _ in pairs])
        b = np.array([lo[metric] for _, lo, _ in pairs])
        out.append(dict(sample=sample, exposure=exposure, metric=metric,
                        hub=HUBS[HUB_RATES.index(metric)] if metric in HUB_RATES else '',
                        weighted_mean_high=float(np.average(a, weights=weights)),
                        weighted_mean_low=float(np.average(b, weights=weights)),
                        weighted_mean_high_minus_low=float(np.average(a-b, weights=weights)),
                        weighted_mean_absolute_pair_difference=float(np.average(abs(a-b), weights=weights)),
                        maximum_absolute_pair_difference=float(max(abs(a-b)))))
    diffs = np.array([100.0 * diff for _, _, diff in pairs])
    out.append(dict(sample=sample, exposure=exposure, metric='symmetric_national_energy_gap_pct', hub='',
                    weighted_mean_high=None, weighted_mean_low=None,
                    weighted_mean_high_minus_low=float(np.average(diffs, weights=weights)),
                    weighted_mean_absolute_pair_difference=float(np.average(abs(diffs), weights=weights)),
                    maximum_absolute_pair_difference=float(max(abs(diffs)))))
    return out


def sample_sets(years):
    all_years = set(years)
    midpoint = years[(len(years)-1) // 2]
    out = [('all', all_years), ('drop_2011', all_years - {2011}),
           ('drop_2024', all_years - {2024}), ('drop_2011_2024', all_years - {2011, 2024}),
           ('early', {y for y in years if y <= midpoint}), ('late', {y for y in years if y > midpoint})]
    for start in range(0, len(years), 5):
        omitted = years[start:start+5]
        out.append(('drop_block_%d_%d' % (omitted[0], omitted[-1]), all_years - set(omitted)))
    return out


def analyze(energy, years, zero_rows, reserve_rows):
    periods = period_features(energy, years)
    zero = read_contract(zero_rows, periods)
    reserve = read_contract(reserve_rows, periods)
    for r in periods:
        key = (r['year'], r['quarter'])
        if not np.isclose(zero[key]['issued'], reserve[key]['issued'], rtol=1e-12, atol=1e-8):
            raise ValueError('Reserves changed the issue cohort %s' % (key,))
        r.update({col: zero[key][col] for col in ('issued', *ARMS)})
    cuts = label_periods(periods)
    effects, pair_details, coverage, balance = [], [], [], []
    edges = {x: candidate_edges(periods, x) for x in EXPOSURES}
    for sample, included in sample_sets(years):
        subset = [r for r in periods if r['year'] in included]
        for exposure in EXPOSURES:
            eligible, selected = match(edges[exposure], included)
            pair_rows = evaluate_pairs(selected, sample, exposure, reserve)
            summary = summarize(pair_rows, sample, exposure)
            summary['first_eligible_year'] = min(included) if included else None
            summary['last_eligible_year'] = max(included) if included else None
            summary['first_matched_year'] = min((r['year'] for a,b,_ in selected for r in (a,b)), default=None)
            summary['last_matched_year'] = max((r['year'] for a,b,_ in selected for r in (a,b)), default=None)
            effects.append(summary)
            pair_details.extend(pair_rows)
            coverage.extend(coverage_rows(sample, exposure, subset, eligible, selected))
            balance.extend(balance_rows(sample, exposure, selected))
    primary = [r for r in effects if r['sample'] == 'all']
    holm_two(primary)
    summary = dict(period_start=years[0], period_end=years[-1], caliper_pct=100 * CALIPER,
                   independent_unit='A year can occur at most once per exposure-specific comparison.',
                   primary=primary, sensitivity=[r for r in effects if r['sample'] not in ('all',) and not r['sample'].startswith('drop_block_')],
                   five_year_deletion=[r for r in effects if r['sample'].startswith('drop_block_')])
    return dict(periods=periods, pairs=pair_details, effects=effects, coverage=coverage,
                balance=balance, cuts=cuts, summary=summary)


def self_test():
    # Hand-checked extreme: all eight sites weak simultaneously in the first 6 weeks.
    energy = np.full((3, 52, 8), 2.0)
    energy[2] = 3.0
    energy[0] = 4.0
    energy[0, :6] = 1.0
    first = period_features(energy, [1, 2, 3])[0]
    assert np.isclose(first['synchrony'], 6/13 - (6/13)**2)
    assert np.isclose(first['persistence'], 5/12 - 6*5/(13*12))
    # No weak observations anywhere for a flat climatology; ties cannot manufacture a pair.
    tied = period_features(np.ones_like(energy), [1, 2, 3])
    label_periods(tied)
    assert all(r['synchrony_group'] == 'middle_tie' for r in tied)
    assert not candidate_edges(tied, 'synchrony')
    # Global matching must choose two disjoint pairs over a single very close pair.
    node = lambda y: dict(year=y, quarter=1)
    sample_edges = [(node(1), node(2), .001), (node(2), node(3), .009), (node(1), node(4), .011)]
    _, selected = match(sample_edges, {1, 2, 3, 4})
    assert {(a['year'], b['year']) for a, b, _ in selected} == {(2,3), (1,4)}
    # Two-sided exact sign flip and Holm correction including a null family member.
    assert inference(np.ones(5), np.ones(5), 1)[2] == 2/32
    assert inference(np.zeros(5), np.ones(5), 1)[2] == 1.0
    correction = [dict(p_two_sided=.04), dict(p_two_sided=.03)]
    holm_two(correction)
    assert [r['p_holm'] for r in correction] == [.06, .06]
    years = tuple(range(1990, 2020))
    rng = np.random.default_rng(1)
    archive = rng.uniform(8.0, 12.0, size=(len(years), 52, 8))
    toy = period_features(archive, years)
    zero, reserve = [], []
    for r in toy:
        local = 600 + r['quarter']
        space = 25 + 100*r['synchrony']
        delay = 25 + 100*r['persistence']
        row = dict(year=r['year'], quarter=r['quarter'], issued=1000.0, supply=r['supply'],
                   local_now=local, pool_now=local + space, local_d1=local+delay/2,
                   local_d2=local+delay, pool_d1=local+space+delay/2, pool_d2=local+space+delay)
        zero.append(row)
        reserve.append(dict(row, **{arm: row[arm]+20 for arm in ARMS}))
    output = analyze(archive, years, zero, reserve)
    for effect in output['summary']['primary']:
        x = effect['exposure']
        details = [r for r in output['pairs'] if r['sample'] == 'all' and r['exposure'] == x]
        used = [y for r in details for y in (r['high_year'],r['low_year'])]
        assert len(used) == len(set(used)) and len(details) >= 2
        assert max(abs(r['supply_gap_pct']) for r in details) <= 5.0 + 1e-12
        assert all(r['high_exposure'] > r['low_exposure'] for r in details)
        assert np.isclose(effect['effect_per10k'], np.mean([1000*(r['high_exposure']-r['low_exposure']) for r in details]))
        assert effect['reserve_direction_agrees'] and np.isclose(effect['reserve_effect_per10k'], effect['effect_per10k'])
        assert np.isclose(effect['d1_effect_per10k'], effect['effect_per10k'] * (1 if x == 'synchrony' else .5))
    # Change all outcomes while preserving exposures; all selected year pairs must be identical.
    original = [(r['sample'],r['exposure'],r['high_year'],r['low_year'],r['quarter']) for r in output['pairs']]
    neutral = [dict(r, **dict.fromkeys(ARMS, 500.0)) for r in zero]
    other = analyze(archive, years, neutral, neutral)
    assert original == [(r['sample'],r['exposure'],r['high_year'],r['low_year'],r['quarter']) for r in other['pairs']]
    assert all(r['effect_per10k'] == 0.0 and r['p_holm'] == 1.0 for r in other['summary']['primary'])
    print('Synthetic exposure, year matching, task attribution, inference, reserve, and masking checks passed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.root is None or args.out is None:
        parser.error('--root and --out required for historical analysis')
    source = args.root / SOURCE
    zero = args.out / 'contract_quarters.csv'
    reserve = args.out / 'contract_quarters_reserve.csv'
    full = np.load(source, allow_pickle=False, mmap_mode='r')
    if full.shape != (len(YEARS), 52, 8, 3) or not np.isfinite(full).all() or (full < 0).any():
        raise ValueError('Historical archive must have complete finite nonnegative 75 x 52 x 8 x 3 supply.')
    result = analyze(full.sum(axis=3, dtype=np.float64), YEARS, csv_read(zero), csv_read(reserve))
    for table in ('periods', 'pairs', 'effects', 'coverage', 'balance'):
        # Header must also identify an empty matched series.
        empty = {'pairs': ('sample','exposure','quarter','high_year','low_year','issued','high_exposure','low_exposure','high_supply','low_supply','supply_gap_pct','delta_weak_fraction_pp','high_rescue_per10k','low_rescue_per10k','delta_per10k','d1_delta_per10k','reserve_delta_per10k','shapley_delta_per10k','delta_local_delay_per10k'),
                 'balance': ('sample','exposure','metric','hub','weighted_mean_high','weighted_mean_low','weighted_mean_high_minus_low','weighted_mean_absolute_pair_difference','maximum_absolute_pair_difference')}
        csv_write(args.out / ('matched_' + table + '.csv'), result[table], empty.get(table, ()))
    put_json(args.out / 'matched_summary.json', result['summary'])
    method = dict(analysis='Actual co-occurring historical sequences, fixed issue cohorts, retrospective association.',
                  years=[YEARS[0], YEARS[-1]], quarter_week_ranges=[[1,13],[14,26],[27,39],[40,52]],
                  hub_order=list(HUBS), caliper_pct=5, national_gap='100*(high-low)/((high+low)/2)',
                  primary_formulas=PRIMARY_FORMULAS,
                  weak='Strictly below the retrospective 75-year median of the same site and annual week, on source-weighted available green energy in original units. This is an energy reconstruction, not an atmospheric circulation label or a forecast.',
                  synchrony='Mean fraction of the 28 site pairs weak in the same week minus mean over pairs of the product of their observed 13-week weak frequencies.',
                  persistence='Mean fraction of the 12 adjacent-week edges weak at both ends, averaged over sites, minus mean k*(k-1)/(13*12), where each site has k weak weeks inside this period. The 12 internal edges alone enter the exposure. Contracts retain inter-period delivery.',
                  groups='Upper/lower same-quarter empirical tertiles, NumPy linear quantiles; include boundary ties if cutoffs distinct. If cutoffs coincide, exclude tied score, retain strictly lower/higher. Fixed across all omission analyses. Full sample climatology also fixed.',
                  thresholds=result['cuts'], match='Separate maximum-cardinality nonbipartite matching for each primary exposure, then minimize sum absolute symmetric energy differences rounded to 1e-12; deterministic secondary sorted-year rank. Each historical year appears at most once per comparison across all four quarter positions. Same fixed issue contract and total required. Outcomes never enter matching. Different endpoints may use different year pairs.',
                  effect='High minus low increment in delivered units per 10000 issued. Pool matched numerators and divide by pooled issued units per arm. Zero reserve primary. D1 and frozen nonzero reserve use exactly the D2 zero-reserve pairs. Shapley descriptive estimates average the two orders of adding spatial and temporal permissions.',
                  inference='Percentile interval of 20000 paired bootstrap samples. Two-sided paired-label sign flip tests use entire weighted paired differences at zero, exact through 16 pairs, otherwise 99999 draws with plus-one correction; seed 340075 for synchrony, 340076 for persistence. The working null assumes independent sign-exchangeability of matched residual contrasts. Exposure labels are observational, not randomized. Holm family = two prespecified primary hypotheses. Repeated years across hypotheses are permitted by Holm.',
                  stability='Drop 2011, drop 2024, drop both, restrict to 1951–1988/1989–2025, and successively delete each whole disjoint five-year block, then rematch. These are descriptive sensitivity analyses, without new significance tests. Five-year deletion does not guarantee serial correlation is eliminated.',
                  limitations='Unmatched periods and zero/negative effects are retained in audit tables. Caliper controls period-level national totals, not weekly paths, regional magnitudes, other exposure, or unmeasured multi-year changes. Period-specific contrasts are associational. Precision treats selected pairs as fixed and may be optimistic under serial dependence. The paired groups represent matched support only.',
                  inputs={str(path.name): hashlib.sha256(path.read_bytes()).hexdigest() for path in (source,zero,reserve)},
                  networkx_version=nx.__version__, numpy_version=np.__version__)
    put_json(args.out / 'matched_method.json', method)
    print(json.dumps(result['summary']['primary'], ensure_ascii=True, allow_nan=False))


if __name__ == '__main__':
    main()

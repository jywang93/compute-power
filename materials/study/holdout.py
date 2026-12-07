"""Reserve selection under five 15-year historical evaluation blocks.

Run through materials/reproduce.py or provide --root and --out."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np


B = 23.81695468849901
YEARS = np.arange(1951, 2026)
RULES = ("K10", "K11")
REGIONS = ((0, 1), (2, 3), (4, 5), (6,), (7,))
K_EPS = 1e-8
LATE_EPS = 1e-8
MIN_K_STEP = 1e-6
FINGERPRINT = "cdc69b8ceb2b44999199db568e6e7787c56c76b358d93bf0a8b875ed17bec75e"
REAL = "climate/"
PERM = "randomization/"
PLAN = "reference/"
PINS = {
    REAL + "annual_reserve_requirements.npy": "ae98081bdb93980d4be9a8961da25524afb13a6179448de9b368ae8fac46716b",
    REAL + "weekly_supply_1951_2025.npy": "292562c570d89fc7bb92116b0829e8ef1b8d36de2d1b3eefea1e0ed33959f92e",
    PERM + "annual_reserves.npz": "6526ec008ac70ad0241a1980e38c62f03beb415247123be447769f6fca7037b8",
    PERM + "donor_years.npz": "2e504e6c89a736309bb165ad7561537ae74f72933d6db305da5234fd0710ddbc",
    PLAN + "task_plan.json": "ca0c96ba41c7e528d117e9ca5a9a547ebd7e4a86da5f27f89f5275798bc74e3c",
}


def finite_nonnegative(values, shape, label):
    if values.shape != shape or not np.all(np.isfinite(values)) or np.any(values < 0):
        raise ValueError("Invalid shape or values for " + label)


def late_volume(rule, plan, supply, budget):
    """National pool; old missed work can only use surplus after all eligible work."""
    supply = np.asarray(supply, dtype=float)
    capacity = supply + np.broadcast_to(budget, (len(supply),))[:, None]
    if rule == "K10":
        return np.maximum(plan - capacity, 0).sum(axis=1)
    if rule != "K11":
        raise ValueError("Unknown dispatch rule " + rule)
    # In week w, today's rigid tasks have priority, then w-2, w-1, w flexible cohorts.
    late = np.zeros(len(supply))
    due = np.zeros_like(late)
    next_due = np.zeros_like(late)
    for week, issued in enumerate(plan):
        available = capacity[:, week]
        rigid = issued * 0.75
        late += np.maximum(rigid - available, 0)
        available = np.maximum(available - rigid, 0)
        late += np.maximum(due - available, 0)
        available = np.maximum(available - due, 0)
        due = np.maximum(next_due - available, 0)
        available = np.maximum(available - next_due, 0)
        next_due = np.maximum(issued * 0.25 - available, 0)
    if np.any(due) or np.any(next_due):
        raise ValueError("Plan needs two zero-issue settlement weeks")
    return late


def certify_annual_K(rule, plan, weekly, kval):
    """Verify the saved budget is feasible and our independent replay fails just below it."""
    target = plan.sum() * 0.001
    late_at = late_volume(rule, plan, weekly, kval)
    if (late_at > target + LATE_EPS).any():
        raise ValueError("Cached " + rule + " is infeasible under this plan / donor mapping")
    positive = kval > MIN_K_STEP
    if np.any(positive):
        lower = late_volume(rule, plan, weekly[positive], kval[positive] - MIN_K_STEP)
        if (lower <= target + LATE_EPS).any():
            raise ValueError("Cached " + rule + " is too high under this plan / donor mapping")


def validate_donors(donors):
    if donors.ndim != 3 or donors.shape[1:] != (5, 75) or donors.dtype.kind not in "iu":
        raise ValueError("Donor archive must hold round × five regions × 75 year indices")
    for start in range(0, 75, 15):
        ids = np.arange(start, start + 15)
        if not np.all(np.sort(donors[:, :, ids], axis=2) == ids):
            raise ValueError("A region's block is not a permutation of its fifteen source years")


def read_inputs(root):
    archive = root / "data"
    hashes = {name: hashlib.sha256((archive / name).read_bytes()).hexdigest() for name in PINS}
    if hashes != PINS:
        raise ValueError("Source fingerprint differs: " + str([k for k in PINS if PINS[k] != hashes[k]]))
    contract = json.loads((archive / (PLAN + "task_plan.json")).read_text(encoding="utf-8-sig"))
    plan = np.asarray(contract["Lv"], dtype=float)
    finite_nonnegative(plan, (52,), "weekly issue plan")
    if (contract["plan_fingerprint_from_previous"] != FINGERPRINT or np.any(plan[50:])
            or np.min(plan[:50]) <= 0 or abs(plan.sum() - 50 * B) > 1e-8):
        raise ValueError("Contract or 50B annual denominator differs")
    supply = np.load(archive / (REAL + "weekly_supply_1951_2025.npy"), allow_pickle=False).astype(float)
    kvals = np.load(archive / (REAL + "annual_reserve_requirements.npy"), allow_pickle=False)
    finite_nonnegative(supply, (75, 52, 8, 3), "real weekly supply")
    finite_nonnegative(kvals, (75, 4), "real annual reserves")
    real = dict(K10=kvals[:, 1], K11=kvals[:, 3])
    with np.load(archive / (PERM + "annual_reserves.npz"), allow_pickle=False) as z:
        mixed = {rule: z[rule.lower() + "_I"] for rule in RULES}
    with np.load(archive / (PERM + "donor_years.npz"), allow_pickle=False) as z:
        donors = z["don_I"]
    validate_donors(donors)
    if len(donors) != 512:
        raise ValueError("Expected 512 recorded draws")
    pool = supply.sum(axis=(2, 3))
    regions = [supply[:, :, list(hubs), :].sum(axis=(2, 3)) for hubs in REGIONS]
    for rule in RULES:
        finite_nonnegative(mixed[rule], (512, 75), "wrong-year " + rule)
        certify_annual_K(rule, plan, pool, real[rule])
    for start in range(0, len(donors), 32):
        batch = donors[start:start + 32]
        weekly = sum(series[batch[:, r]] for r, series in enumerate(regions)).reshape(-1, 52)
        for rule in RULES:
            certify_annual_K(rule, plan, weekly, mixed[rule][start:start + len(batch)].ravel())
    return plan, pool, real, mixed, donors, hashes


def budgets(real, mixed, train):
    # Rank within each surviving 60-year library BEFORE taking the median over rounds.
    rank = (9 * len(train) + 9) // 10
    original = np.sort(real[train])[rank - 1]
    draws = np.sort(mixed[:, train], axis=1)[:, rank - 1]
    return float(original), float(np.median(draws)), draws


def audited_late(rule, plan, pool, budget, required):
    annual = plan.sum()
    raw = late_volume(rule, plan, pool, budget)
    edge = annual * 0.001
    # Original K was solved to about 1e-9 units. Check annual K against replay,
    # allowing the maximum effect on 52 weekly supplies at a budget tie.
    in_k_band = np.abs(required - budget) <= K_EPS
    near_service = np.abs(raw - edge) <= LATE_EPS
    at_boundary = near_service | (in_k_band & (np.abs(raw - edge) <= 52 * K_EPS + LATE_EPS))
    clean = np.where(at_boundary, edge, np.where(raw <= LATE_EPS, 0., raw))
    passed = clean <= edge
    if np.any(passed != (required <= budget + K_EPS)):
        raise ValueError("Replay disagrees with the archived minimum annual K beyond tolerance")
    return clean, passed, at_boundary


def yearly_results(rule, fold, test, plan, pool, required, ko, ki):
    late_o, pass_o, edge_o = audited_late(rule, plan, pool[test], ko, required[test])
    late_i, pass_i, edge_i = audited_late(rule, plan, pool[test], ki, required[test])
    # For either common budget, both planning histories dispatch identically.
    common_k = np.array([ko, ki])
    max_common = 0.0
    for budget in common_k:
        control = late_volume(rule, plan, pool[test], np.full(len(test), budget))
        replay = late_volume(rule, plan, pool[test], float(budget))
        max_common = max(max_common, float(np.max(np.abs(control - replay))))
    if max_common > LATE_EPS:
        raise ValueError("Equal-budget identity failed")
    common = max_common * 1e4 / plan.sum()
    volume_scale = 1e4 / plan.sum()
    rows = []
    for i, year_index in enumerate(test):
        po, pi = int(pass_o[i]), int(pass_i[i])
        flip = {(1, 1): "both_pass", (0, 0): "both_fail", (1, 0): "O_only", (0, 1): "I_only"}[po, pi]
        delta = float(late_i[i] - late_o[i])
        if abs(delta) <= LATE_EPS:
            delta = 0.
        rows.append(dict(rule=rule, fold=fold, year=int(YEARS[year_index]),
                         K_required=float(required[year_index]), K_O=ko, K_I=ki,
                         pass_O=po, pass_I=pi, flip=flip,
                         service_boundary_O=int(edge_o[i]), service_boundary_I=int(edge_i[i]),
                         late_O=float(late_o[i]), late_I=float(late_i[i]),
                         late_O_per10k=float(late_o[i] * volume_scale),
                         late_I_per10k=float(late_i[i] * volume_scale),
                         late_I_minus_O_per10k=delta * volume_scale, same_budget_gain_per10k=common))
    return rows


def summarize_rows(rows):
    def mean(key):
        return float(np.mean([r[key] for r in rows]))

    late_delta = np.array([r["late_I_minus_O_per10k"] for r in rows])
    reserve_delta = np.array([r["K_O"] - r["K_I"] for r in rows])
    return dict(n_years=len(rows), pass_O=sum(r["pass_O"] for r in rows), pass_I=sum(r["pass_I"] for r in rows),
                O_only=sum(r["flip"] == "O_only" for r in rows), I_only=sum(r["flip"] == "I_only" for r in rows),
                late_O_per10k=mean("late_O_per10k"), late_I_per10k=mean("late_I_per10k"),
                late_I_minus_O_per10k=float(late_delta.mean()),
                O_gross_avoided_late_per10k=float(np.maximum(late_delta, 0).mean()),
                O_gross_added_late_per10k=float(np.maximum(-late_delta, 0).mean()),
                O_avoided_late_n_years=int((late_delta > 0).sum()), O_added_late_n_years=int((late_delta < 0).sum()),
                K_O_mean=mean("K_O"), K_I_mean=mean("K_I"), K_O_minus_I_mean=float(reserve_delta.mean()),
                K_O_minus_I_pct_B=float(reserve_delta.mean() / B * 100),
                same_budget_gain_per10k=max(r["same_budget_gain_per10k"] for r in rows))


def analyze(plan, pool, real, mixed, donors):
    validate_donors(donors)
    yearly, folds, rounds = [], [], []
    ids = np.arange(len(YEARS))
    for fold, start in enumerate(range(0, 75, 15), 1):
        test = ids[start:start + 15]
        train = ids[(ids < start) | (ids >= start + 15)]
        train_donors = donors[:, :, train]
        crosses = int(np.max(np.sum((train_donors >= start) & (train_donors < start + 15), axis=(1, 2))))
        if crosses:
            raise ValueError("Training calendar contains a held-out donor")
        for rule in RULES:
            required = real[rule]
            ko, ki, draws = budgets(required, mixed[rule], train)
            train_cov_i = (mixed[rule][:, train] <= ki + K_EPS).sum(axis=1)
            year_rows = yearly_results(rule, fold, test, plan, pool, required, ko, ki)
            yearly.extend(year_rows)
            # This 14th order statistic is only an ex post service reference for the test block.
            test_k = float(np.sort(required[test])[13])
            folds.append(dict(rule=rule, fold=fold, start_year=int(YEARS[test[0]]), end_year=int(YEARS[test[-1]]),
                              train_years=" ".join(str(y) for y in YEARS[train]),
                              test_years=" ".join(str(y) for y in YEARS[test]),
                              training_order=54, n_rounds=len(draws), K_O=ko, K_I=ki, K_O_minus_I=ko-ki,
                              I_draw_p025=float(np.percentile(draws, 2.5)), I_draw_p975=float(np.percentile(draws, 97.5)),
                              train_pass_O=int((required[train] <= ko+K_EPS).sum()),
                              median_draw_train_pass_at_K_I=float(np.median(train_cov_i)),
                              test_K_for_14_of_15=test_k, K_O_minus_test_target=ko-test_k, K_I_minus_test_target=ki-test_k,
                              max_crossfold_donors=crosses, **summarize_rows(year_rows)))
            for j, draw in enumerate(draws):
                rounds.append(dict(rule=rule, fold=fold, draw=j + 1, training_order=54, K_I_draw=float(draw),
                                   train_pass_at_K_I=int(train_cov_i[j])))
    stats = {rule: summarize_rows([r for r in yearly if r["rule"] == rule]) for rule in RULES}
    return yearly, folds, rounds, stats


def write_csv(path, rows):
    tmp = path.with_suffix(".csv.part")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def run(root, out):
    plan, pool, real, mixed, donors, hashes = read_inputs(root)
    yearly, folds, rounds, stats = analyze(plan, pool, real, mixed, donors)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "holdout_years.csv", yearly)
    write_csv(out / "holdout_folds.csv", folds)
    write_csv(out / "holdout_rounds.csv", rounds)
    result = dict(
        rules=stats, input_sha256={"data/" + k: v for k, v in hashes.items()}, plan_fingerprint=FINGERPRINT,
        max_crossfold_donors=max(r["max_crossfold_donors"] for r in folds),
        baseline_weekly_B=B, annual_tasks=float(plan.sum()), year_service=0.999, allowed_late_per10k=10.,
        training_coverage=0.90, training_order="54/60", n_draws=len(donors), permutation_seed_in_source=2606,
        tolerances=dict(weekly_budget=K_EPS, annual_late_tasks=LATE_EPS, min_K_check_step=MIN_K_STEP,
                        max_tie_late_volume=52*K_EPS+LATE_EPS),
        validation=dict(real_K_checked_per_rule=75, mixed_K_checked_per_rule=int(mixed["K10"].size),
                        rule_year_rows=len(yearly), rule_folds=len(folds), rule_fold_draw_rows=len(rounds)),
        definitions=[
            "O preserves actual simultaneous national weather years and weekly order. I independently permutes whole regional years within each original 15-year block.",
            "Each I draw takes rank 54 within the 60 training years. K_I is the median of those 512 draw-specific thresholds. Equal target refers to the training design.",
            "Holdout years always use the true synchronized supply. K10 pools same-week resources. K11 pools resources, allows 25% of the issue to wait up to two weeks, and prioritizes current rigid work and earliest flexible deadlines.",
            "Annual late volume counts each unit once at its missed deadline. Each per-10,000 aggregate divides total late volume by the full issued volume of the specified years.",
            "Positive K_O_minus_I costs more reserve under O. Positive late_I_minus_O means fewer missed units under O. Gross avoided and added metrics both divide by the full group's issued volume.",
            "The two planning labels give identical dispatch at either common budget. The ex post 14/15 holdout minimum does not enter training or policy selection.",
        ],
        limitations=[
            "Blocked historical generalization of reserve sizing for a fixed engineering plan. Frozen issue profiles were constructed from 2003–2025. Entire-plan prospective validation is outside this experiment.",
            "Some training years follow tested years. Weather, supply proxy, engineering dispatch and synthetic permutations do not constitute an issued forecast, operating contract, realized load, or monetary benefit.",
            "The unit is reserve per week. B is the scenario's mean issuance in the first 50 weeks. Show achieved coverage and continuous overdue volume alongside budget differences.",
        ],
    )
    path = out / "holdout_summary.json"
    tmp = path.with_suffix(".json.part")
    tmp.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    print("Wrote blocked historical holdout results to", out)


def self_test():
    # Purely synthetic cases; this path never opens the archive.
    plan = np.zeros(52)
    plan[:50] = 4.
    supply = np.tile(plan, (75, 1))
    supply[:, 0] -= np.linspace(0.5, 3.5, 75)
    target = plan.sum() * 0.001
    k10 = plan[0] - supply[:, 0] - target
    # No spare supply after week zero, except reserve. Independently bisect each toy K11 value.
    lo, hi = np.zeros(75), np.full(75, 4.)
    for _ in range(45):
        mid = (lo + hi) / 2
        bad = late_volume("K11", plan, supply, mid) > target
        lo, hi = np.where(bad, mid, lo), np.where(bad, hi, mid)
    real = {"K10": k10, "K11": hi}
    for rule in RULES:
        certify_annual_K(rule, plan, supply, real[rule])
    shifted = np.zeros((1, 52))
    first = np.zeros(52)
    first[0] = 4
    shifted[0, 0] = 3
    shifted[0, 2] = 1
    assert late_volume("K10", first, shifted, 0)[0] == 1
    assert late_volume("K11", first, shifted, 0)[0] == 0
    shifted[0, 2:4] = [0, 1]
    assert late_volume("K11", first, shifted, 0)[0] == 1
    donors = np.tile(np.arange(75), (3, 5, 1))
    mixed = {r: np.tile(real[r], (3, 1)) for r in RULES}
    yearly, folds, rounds, stats = analyze(plan, supply, real, mixed, donors)
    assert len(yearly) == 150 and len(folds) == 10 and len(rounds) == 30
    assert all(s["same_budget_gain_per10k"] == s["late_I_minus_O_per10k"] == 0 for s in stats.values())
    # Synthetic heterogeneous draws distinguish median-of-order from pooling; changing test
    # values cannot change the fitted reserve. Use an explicit arithmetic expectation.
    train = np.arange(60)
    synthetic = np.tile(np.arange(75, dtype=float), (3, 1))
    synthetic[1] += 100
    synthetic[2] += 1000
    ko, ki, _ = budgets(np.arange(75), synthetic, train)
    assert (ko, ki) == (53, 153)
    synthetic[:, 60:] = 9000
    assert budgets(np.arange(75), synthetic, train)[:2] == (ko, ki)
    donors[0, 0, 0] = 15
    try:
        validate_donors(donors)
    except ValueError:
        pass
    else:
        raise AssertionError("Cross-block donor accepted")
    print("Synthetic holdout, deadlines, order statistics, ties, and leakage checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="output directory")
    group.add_argument("--self-test", action="store_true", help="run only synthetic checks")
    parser.add_argument("--root", type=Path, help="materials directory")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    else:
        root = args.root or Path(__file__).resolve().parents[1]
        run(root, args.out.resolve())

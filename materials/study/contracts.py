"""Task delivery for paired 13-week release cohorts, 1951–2025.

Run through materials/reproduce.py. --self-test uses synthetic inputs only."""
import argparse
import ast
import csv
import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np


SUPPLY = Path("data/climate/weekly_supply_1951_2025.npy")
RESERVE = Path("data/climate/annual_reserve_requirements.npy")
PLAN = Path("study/plan_definition.py")
REFERENCE = Path("data/reference/weekly_validation.npz")
BAL = Path("data/reference/supply_2003_2025.npy")
NAT = Path("data/reference/national_supply_2003_2025.npy")
PINS = {
    SUPPLY: "292562c570d89fc7bb92116b0829e8ef1b8d36de2d1b3eefea1e0ed33959f92e",
    RESERVE: "ae98081bdb93980d4be9a8961da25524afb13a6179448de9b368ae8fac46716b",
    PLAN: "3ca9a40c93eafb6d122d1d742378b9dd79cc00434da097237dae8bc009278540",
    REFERENCE: "509048571b8ffc02f0fbe95cd39f11e50480d988467ad08e6066e9709c06f5b1",
    BAL: "e2d6cb4c9d327b6afdb8b136ba4354973db615bfa5f0ba73a413ecca796d9074",
    NAT: "e22143f3e53b57f67d97db1df997aa91f195ec3cf56e1a6e090ccfc5512b465a",
}
PLAN_FINGERPRINT = "cdc69b8ceb2b44999199db568e6e7787c56c76b358d93bf0a8b875ed17bec75e"
HUBS = ("京津冀", "内蒙古", "甘肃", "宁夏", "成渝", "贵州", "长三角", "粤港澳")
YEARS = tuple(range(1951, 2026))
B = 23.81695468849901
ATOL = 1e-8
FRACTIONS = np.array([0.75, 0.25])  # Identical tags even in the all-due-now arms.
ARMS = {
    "local_now": (False, 0), "pool_now": (True, 0),
    "local_d1": (False, 1), "pool_d1": (True, 1),
    "local_d2": (False, 2), "pool_d2": (True, 2),
}
ARCHIVE_ORDER = ("local_now", "pool_now", "local_d2", "pool_d2")


def checked_input(root, relative):
    path = Path(root) / relative
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != PINS[relative]:
        raise ValueError("Reviewed input changed: {} {}".format(path, digest))
    return path, digest


def load_weekly_supply(root):
    """Return green supply only, with axes [1951..2025, week 1..52, frozen hub order]."""
    path, _ = checked_input(root, SUPPLY)
    cube = np.load(path, mmap_mode="r", allow_pickle=False)
    if cube.shape != (75, 52, 8, 3) or not np.isfinite(cube).all() or cube.min() < 0:
        raise ValueError("Expected nonnegative finite 75×52×8×3 reconstructed supply")
    return cube.sum(axis=3, dtype=np.float64)


def load_plan(root):
    """Run the three reviewed plan functions only, then verify the frozen byte fingerprint."""
    paths = [checked_input(root, f)[0] for f in (PLAN, BAL, NAT)]
    code = ast.parse(paths[0].read_text(encoding="utf-8-sig"))
    names = {"md364", "cnt_of", "build_plan"}
    functions = [item for item in code.body if isinstance(item, ast.FunctionDef) and item.name in names]
    if {item.name for item in functions} != names:
        raise ValueError("Plan source lacks a required reviewed definition")
    namespace = dict(np=np, B=B, NI=50, NH=8,
                     YI23={y: i for i, y in enumerate(range(2003, 2026))},
                     bal=np.load(paths[1], allow_pickle=False).astype(np.float64),
                     nat=np.load(paths[2], allow_pickle=False).astype(np.float64),
                     MON_OF_W=np.array([(date(2001, 1, 1) + timedelta(days=w*7+3)).month
                                        for w in range(52)]))
    code.body = functions
    exec(compile(code, str(paths[0]), "exec"), namespace)
    weekly, allocation, reserve_weights = namespace["build_plan"](range(2003, 2026))
    fingerprint = hashlib.sha256(b"".join(x.tobytes() for x in (weekly, allocation, reserve_weights))).hexdigest()
    if fingerprint != PLAN_FINGERPRINT:
        raise ValueError("Different weekly tasks/allocation/reserve shares: " + fingerprint)
    if np.any(weekly[50:] != 0) or abs(weekly.sum()-50*B) > ATOL:
        raise ValueError("Annual release budget or no-release tail differs from original")
    return weekly[:, None] * allocation, reserve_weights


def settle_year(supply, issued, reserve_weights, reserve, delay, pooled):
    """EDF in one year; ledger axes are release week, origin, type (rigid/flex), lag 0/1/2.

    Each release-origin-type group is divisible. Its units are served in a fixed
    internal order across every arm, so intersections have a defined model identity.
    Fresh rigid orders coexist with outstanding flexible orders; the EDF tie break
    across cohorts is earlier release, then fixed hub, then rigid before flexible.
    """
    weeks, hubs = issued.shape
    if (supply.shape != issued.shape or reserve_weights.shape != (hubs,) or
            not all(np.isfinite(x).all() for x in (supply, issued, reserve_weights, reserve)) or
            min(supply.min(), issued.min(), reserve_weights.min(), reserve) < 0 or
            abs(reserve_weights.sum()-1) > ATOL or delay not in (0, 1, 2)):
        raise ValueError("Invalid contract, reserve shares, or service budget")
    if delay and np.any(issued[-delay:]):
        raise ValueError("The last release deadline must be inside the same year")
    ledger = np.zeros((weeks, hubs, 2, 3), dtype=float)
    pending = []  # (due, released, origin, type, remaining)
    for week in range(weeks):
        capacity = (np.array([supply[week].sum()+reserve]) if pooled
                    else supply[week]+reserve*reserve_weights)
        for h in range(hubs):
            for kind in range(2):
                amount = issued[week, h] * FRACTIONS[kind]
                if amount > 0:
                    pending.append((week+kind*delay, week, h, kind, amount))
        carry = []
        for due, released, h, kind, amount in sorted(pending):
            pool = 0 if pooled else h
            take = min(amount, capacity[pool])
            ledger[released, h, kind, week-released] += take
            capacity[pool] -= take
            if amount > take and due > week:
                carry.append((due, released, h, kind, amount-take))
        pending = carry
    if pending:
        raise ValueError("Unsettled year-end carry")
    return ledger


def past_release_to_service_week(by_release_lag):
    by_week = by_release_lag[:, 0].copy()
    for lag in (1, 2):
        if np.any(by_release_lag[-lag:, lag]):
            raise ValueError("Service crosses the end of the year")
        by_week[lag:] += by_release_lag[:-lag, lag]
    return by_week


def assert_close(label, actual, expected, maxima):
    error = float(np.max(np.abs(actual-expected)))
    if not np.isfinite(error) or error > ATOL:
        raise ValueError("{}: maximum absolute discrepancy {}".format(label, error))
    maxima[label] = max(maxima.get(label, 0.0), error)


def reconcile(year, ledger, demand, supply, weights, reserve, arm, archive, ci, maxima):
    pooled, delay = ARMS[arm]
    issued = demand[:, :, None]*FRACTIONS
    missing = issued-ledger.sum(axis=-1)
    assert_close("batch_overdelivery", np.minimum(missing, 0), 0.0, maxima)
    assert_close("rigid_delayed", ledger[:, :, 0, 1:], 0.0, maxima)
    if delay < 2:
        assert_close("after_deadline", ledger[:, :, 1, delay+1:], 0.0, maxima)
    execution = np.column_stack([past_release_to_service_week(ledger[:, h].sum(axis=1))
                                 for h in range(demand.shape[1])])
    excess = ((execution.sum(axis=1)-supply.sum(axis=1)-reserve) if pooled
              else execution-supply-reserve*weights)
    assert_close("weekly_capacity_excess", np.maximum(excess, 0), 0.0, maxima)
    assert_close("annual_conservation", execution.sum()+missing.sum(), demand.sum(), maxima)
    if arm not in ARCHIVE_ORDER:
        return
    pi, yi = ARCHIVE_ORDER.index(arm), year-YEARS[0]
    assert_close("archive_weekly_served", execution.sum(axis=1), archive["wk_served"][ci, pi, yi], maxima)
    lost = missing.sum(axis=1)
    expired = lost.sum(axis=1) if not delay else lost[:, 0].copy()
    if delay:
        expired[delay:] += lost[:-delay, 1]
    assert_close("archive_weekly_expired", expired, archive["wk_lost"][ci, pi, yi], maxima)
    mid_month = np.array([(date(year, 1, 1)+timedelta(days=w*7+3)).month-1 for w in range(52)])
    monthly = np.bincount(mid_month, weights=lost.sum(axis=1), minlength=12)
    assert_close("archive_release_month_lost", monthly, archive["mon_lost"][ci, pi, yi], maxima)
    assert_close("archive_weekly_issued", demand.sum(axis=1), archive["wk_issued"][ci, pi, yi], maxima)


def gain_components(base, space, wait, joint):
    """Intersect served units within each cell and keep service differences signed."""
    above = np.maximum
    overlap = above(np.minimum(space, wait)-base, 0).sum()
    space_gross = above(space-base, 0).sum()
    wait_gross = above(wait-base, 0).sum()
    best_single = above(space, wait)
    new_with_both = above(joint-above(base, best_single), 0).sum()
    omitted_by_joint = above(best_single-above(joint, base), 0).sum()
    lost_from_base = above(base-joint, 0).sum()
    return dict(space_only_rescued=space_gross-overlap, wait_only_rescued=wait_gross-overlap,
                both_singles_rescued=overlap, joint_only_rescued=new_with_both,
                single_rescue_lost_in_joint=omitted_by_joint, base_service_lost_in_joint=lost_from_base,
                net_joint=(joint-base).sum(), net_wait_on_pool=(joint-space).sum(),
                net_pool_on_wait=(joint-wait).sum(),
                interaction=(joint-space-wait+base).sum())


def quarter_rows(year, supply, issued, ledgers, reserve, maxima):
    """Report supply in service weeks and count service against the original release quarter."""
    rows = []
    for q in range(4):
        lo, hi = 13*q, 13*(q+1)
        sl = slice(lo, hi)
        row = dict(year=year, quarter=q+1, supply=float(supply[sl].sum()),
                   issued=float(issued[sl].sum()), reserve_per_week=float(reserve))
        cohorts = {}
        for arm, ledger in ledgers.items():
            cohorts[arm] = ledger[sl].sum(axis=-1)
            row[arm] = float(cohorts[arm].sum())
            if ARMS[arm][1] == 0:
                continue
            release_lag = ledger.sum(axis=(1, 2))
            in_next = sum(release_lag[hi-lag:hi, lag].sum() for lag in (1, 2))
            from_prev = sum(release_lag[max(0, lo-lag):lo, lag].sum() for lag in (1, 2))
            row[arm+"_served_next_quarter"] = float(in_next)
            row[arm+"_served_from_previous_quarter"] = float(from_prev)
            actual = past_release_to_service_week(release_lag)[sl].sum()
            assert_close("release_execution_boundary_reconciliation", row[arm]-in_next+from_prev, actual, maxima)
        for d in (1, 2):
            g = gain_components(cohorts["local_now"], cohorts["pool_now"],
                                cohorts["local_d"+str(d)], cohorts["pool_d"+str(d)])
            recovered = (g["space_only_rescued"] + g["wait_only_rescued"] + g["both_singles_rescued"]
                         + g["joint_only_rescued"] - g["single_rescue_lost_in_joint"]
                         - g["base_service_lost_in_joint"])
            assert_close("deduplicated_joint_net", recovered, g["net_joint"], maxima)
            row.update({"d{}_{}".format(d, k): float(v) for k, v in g.items()})
        rows.append(row)
    return rows


def write_csv(path, records):
    tmp = path.with_suffix(".csv.part")
    with tmp.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    tmp.replace(path)


def run(root, out):
    out.mkdir(parents=True, exist_ok=True)
    inputs = {f.as_posix(): checked_input(root, f)[1] for f in PINS}
    supply75 = load_weekly_supply(root)
    demand, weights = load_plan(root)
    k75 = np.load(root/RESERVE, allow_pickle=False)
    if k75.shape != (75, 4) or not np.isfinite(k75).all() or np.any(k75 < 0):
        raise ValueError("Invalid annual K00/K10/K01/K11 archive")
    budgets = np.array([0.0, np.median(k75[:, 3])])
    records = [[], []]
    all_service = np.zeros((2, len(ARMS), 75, 52, 8, 2, 3), dtype=np.float64)
    maxima = {}
    with np.load(root/REFERENCE, allow_pickle=False) as ref:
        # Extract once; repeated indexed lookups on NpzFile decompress entire members.
        archive = {key: ref[key] for key in ("wk_served", "wk_issued", "wk_lost", "mon_lost")}
        if not np.array_equal(ref["years"], YEARS):
            raise ValueError("Reference year axis differs")
        assert_close("archive_reserve", budgets, ref["K_vals"], maxima)
    for ci, reserve in enumerate(budgets):
        for yi, year in enumerate(YEARS):
            results = {}
            for ai, (arm, (pooled, delay)) in enumerate(ARMS.items()):
                ledger = settle_year(supply75[yi], demand, weights, reserve, delay, pooled)
                reconcile(year, ledger, demand, supply75[yi], weights, reserve, arm, archive, ci, maxima)
                all_service[ci, ai, yi] = ledger
                results[arm] = ledger
            records[ci].extend(quarter_rows(year, supply75[yi], demand, results, reserve, maxima))
    write_csv(out/"contract_quarters.csv", records[0])
    write_csv(out/"contract_quarters_reserve.csv", records[1])
    target = out/"contract_release_ledger.npz"
    tmp = target.with_suffix(".npz.part")
    with tmp.open("wb") as stream:
        np.savez_compressed(stream, served=all_service, issued_by_origin=demand, hubs=np.array(HUBS),
                            years=np.array(YEARS), arms=np.array(list(ARMS)), reserve_per_week=budgets,
                            reserve_weights=weights, fractions=FRACTIONS)
    tmp.replace(target)
    audit = dict(input_sha256=inputs, plan_fingerprint=PLAN_FINGERPRINT, years=[1951, 2025],
                 annual_issue=float(demand.sum()), B=B, weekly_budget=budgets.tolist(),
                 tolerance=ATOL, max_abs_errors=maxima, archive_checks=2*75*4,
                 rows_per_budget=[len(rows) for rows in records], main_deadline=2,
                 reserve_definition="Fixed weekly green backup. Local hubs get frozen shares; national pool gets all.",
                 calendar="Four 13-week bins. First 50 weeks release; weeks 51–52 clear the same year. No reset across quarters.",
                 service_order="Earlier due, earlier release, fixed origin order, rigid before flexible on ties in the same release-origin. Service may occur on release or before expiry.",
                 location="All tasks can move in pooled arms; 25% can wait in delay arms. Pooled deliveries have no inferred destination or physical flow.",
                 overlap="Model task IDs fixed by release week, origin, rigid/flex tag and within-cell order. Overlap is shared recipients rescued by both single options, not an aggregate interaction.",
                 net="Net conditional advantages are signed; crossover service and competition can alter which release quarter benefits.",
                 boundary="*_served_next_quarter counts service after the release quarter for its releases; *_served_from_previous_quarter counts service this quarter for past releases.",
                 ledger_axes=["budget", "arm", "year", "release_week", "origin_hub", "rigid_or_flexible", "service_lag_0_1_2"])
    target = out/"contract_checks.json"
    tmp = target.with_suffix(".json.part")
    tmp.write_text(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    tmp.replace(target)


def self_test():
    # Across the week 13/14 boundary, a delayed unit can displace a new order.
    supply = np.zeros((52, 2))
    issued = np.zeros_like(supply)
    issued[12:14, 0] = [4, 4]
    supply[12:14, 0] = [3, 4]
    weights = np.array([0.4, 0.6])
    all_arms = {arm: settle_year(supply, issued, weights, 0, delay, pooled)
                for arm, (pooled, delay) in ARMS.items()}
    rows = quarter_rows(1900, supply, issued, all_arms, 0, {})
    for delay in (1, 2):
        name = "local_d"+str(delay)
        np.testing.assert_allclose([r[name]-r["local_now"] for r in rows], [1, -1, 0, 0])
        assert rows[0][name+"_served_next_quarter"] == rows[1][name+"_served_from_previous_quarter"] == 1
    # The same flexible units can be saved by transfer now and by waiting locally.
    issued[13] = 0
    supply[12, 1] = 1
    supply[13] = [1, 0]
    arms = {arm: settle_year(supply, issued, weights, 0, delay, pooled)
            for arm, (pooled, delay) in ARMS.items()}
    quarter = quarter_rows(1900, supply, issued, arms, 0, {})[0]
    assert quarter["d2_both_singles_rescued"] == quarter["d2_net_joint"] == 1
    assert quarter["d2_net_wait_on_pool"] == 0
    # Release week 50 remains eligible in week 52 only with the two-week deadline.
    issued.fill(0)
    supply.fill(0)
    issued[49, 0], supply[51, 1] = 4, 4
    for arm, (pooled, delay) in ARMS.items():
        service = settle_year(supply, issued, weights, 0, delay, pooled)
        assert service.sum() == int(pooled and delay == 2)
    # A future eligible unit can still complete if some same-origin rigid units expired.
    supply[51, 0] = 4
    service = settle_year(supply, issued, weights, 0, 2, False)
    assert service[49, 0, 0].sum() == 0 and service[49, 0, 1, 2] == 1
    # Reserve is a single weekly budget; pooled and local delivery share the same shares.
    supply.fill(0)
    assert settle_year(supply, issued, weights, 2.0, 0, False).sum() == 0.8
    assert settle_year(supply, issued, weights, 2.0, 0, True).sum() == 2.0
    print("Synthetic contract checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    elif args.out is not None:
        run(args.root, args.out)
    else:
        parser.error("Use --self-test or provide an --out directory")

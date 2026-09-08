"""Unit/denominator, missingness and provenance tests for transfer designs."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from src.transfer_design import (
    analyze_outcomes, build_design, resource_plan, synthetic_outcomes,
    validate_design, validate_outcomes, write_design_bundle,
)


@pytest.fixture(scope="module")
def full():
    return build_design(3, 20260908)


@pytest.fixture(scope="module")
def complete(full):
    return synthetic_outcomes(full)


@pytest.mark.parametrize("arms,donors,main,ablation,total", [(3,72,1152,192,1392),(2,48,768,96,912)])
def test_balanced_real_randomization_units_and_all_counts(arms, donors, main, ablation, total):
    design = build_design(arms, 44)
    audit = validate_design(design)
    assert audit["donors"] == donors
    assert audit["run_counts"] == {"main": main, "ablation": ablation, "baseline": 48}
    assert audit["total_runs"] == total
    for arm in design["config"]["arms"]:
        rows = [r for r in design["runs"] if r["kind"] == "main" and r["arm"] == arm]
        assert set(Counter(r["target_id"] for r in rows).values()) == {16}
        assert Counter(r["condition"] for r in rows) == {c: 128 for c in ("applicable", "structural_change", "boundary_violated")}
    for batch in {a["source_batch"] for a in design["allocations"]}:
        assert len({a["form_id"] for a in design["allocations"] if a["source_batch"] == batch}) == 2


def test_seed_reproducibility_and_actual_assignment_change(full):
    assert build_design(3, 20260908) == full
    changed = build_design(3, 20260909)
    assert changed["design_sha256"] != full["design_sha256"]
    assert [a["arm"] for a in changed["allocations"]] != [a["arm"] for a in full["allocations"]]
    assert changed["targets"] == full["targets"]


def test_source_queue_cannot_duplicate_or_relabel_task_slots(full):
    bad = deepcopy(full)
    block = bad["allocations"][0]["block_id"]
    for row in bad["allocations"]:
        if row["block_id"] == block:
            row["source_queue"][1] = row["source_queue"][0]
    with pytest.raises(ValueError, match="block/source"):
        validate_design(bad)


def test_ablation_uses_matching_existing_tasks_and_repeat_labels(full):
    runs = {r["run_id"]: r for r in full["runs"]}
    for a in full["allocations"]:
        masked = [r for r in full["runs"] if r["kind"] == "ablation" and r["donor_id"] == a["donor_id"]]
        if not a["ablation_selected"]:
            assert masked == []
            continue
        assert Counter(r["condition"] for r in masked) == {"boundary_violated": 4, "structural_change": 2, "applicable": 2}
        for row in masked:
            match = runs[row["matched_full_run_id"]]
            for key in ("donor_id", "target_id", "repeat_id", "pairing_label", "planned_provider_seed"):
                assert row[key] == match[key]
            assert not row["provider_seed_applied"]
            assert row["repeat_control"].startswith("label_only")


@pytest.mark.parametrize("mutation,match", [
    (lambda d: d["runs"].append(deepcopy(d["runs"][0])), "duplicate"),
    (lambda d: d["runs"].pop(), "missing or unexpected"),
    (lambda d: d["runs"][0].update(repeat_id=3), "metadata"),
    (lambda d: d["allocations"][0].update(arm="G0" if d["allocations"][0]["arm"] != "G0" else "G1"), "two donors"),
])
def test_design_rejects_broken_denominators(full, mutation, match):
    bad = deepcopy(full)
    mutation(bad)
    with pytest.raises(ValueError, match=match):
        validate_design(bad)


@pytest.mark.parametrize("mutation", [
    lambda rows: rows.append(deepcopy(rows[0])),
    lambda rows: rows.pop(),
    lambda rows: rows[0].update(run_id="unexpected"),
])
def test_outcomes_reject_duplicate_missing_and_unexpected_rows(full, complete, mutation):
    rows = deepcopy(complete)
    mutation(rows)
    with pytest.raises(ValueError, match="duplicate|missing or unexpected"):
        validate_outcomes(full, rows)


def test_partial_withdrawal_not_silently_retained(full, complete):
    rows = deepcopy(complete)
    target = next(r for r in rows if r["status"] != "empty_fallback" and r["run_id"].startswith("main:"))
    target.update(status="withdrawn", accepted=None)
    with pytest.raises(ValueError, match="withdrawn donor"):
        validate_outcomes(full, rows)


def test_synthetic_observed_mixing_and_fake_known_missing_rejected(full, complete):
    rows = deepcopy(complete)
    rows[0]["evidence_type"] = "observed"
    with pytest.raises(ValueError, match="mix"):
        validate_outcomes(full, rows)
    rows = deepcopy(complete)
    target = next(r for r in rows if r["status"] != "empty_fallback")
    target.update(status="technical_missing", accepted=0)
    with pytest.raises(ValueError, match="missing status"):
        validate_outcomes(full, rows)


def test_empty_fallback_keeps_actual_baseline_success(full, complete):
    fallback = [r for r in complete if r["status"] == "empty_fallback"]
    assert any(r["accepted"] == 1 for r in fallback)
    assert all(r["fallback_run_id"].startswith("baseline:") for r in fallback)
    rows = deepcopy(complete)
    target = next(r for r in rows if r["status"] == "empty_fallback")
    target["accepted"] = 1 - target["accepted"]
    with pytest.raises(ValueError, match="actual shared baseline"):
        validate_outcomes(full, rows)


def test_binary_failure_status_cannot_hide_success(full, complete):
    rows = deepcopy(complete)
    target = next(r for r in rows if r["status"] == "success")
    target["status"] = "timeout"
    with pytest.raises(ValueError, match="must remain a failure"):
        validate_outcomes(full, rows)


def test_known_ITT_reduces_to_hand_calculated_donor_means(full, complete):
    rows = deepcopy(complete)
    scheduled = {r["run_id"]: r for r in full["runs"]}
    # Every G1 task passes on repeat 1 only; G0 always fails; G2 always passes.
    for row in rows:
        run = scheduled[row["run_id"]]
        value = int(run["arm"] == "G2" or (run["arm"] == "G1" and run["repeat_id"] == 1))
        row.update(status="success" if value else "failed", accepted=value, fallback_mode="", fallback_run_id="")
    result = analyze_outcomes(full, rows, permutation_draws=19)
    assert {a["arm"]: a["point_mean"] for a in result["arms"]} == {"G0": 0., "G1": .5, "G2": 1.}
    assert all(c["point_estimate"] == .5 for c in result["contrasts"])
    assert all(c["lhs_donors"] == c["rhs_donors"] == 24 for c in result["contrasts"])
    assert all(c["sharp_null_monte_carlo_p"] >= 1/20 for c in result["contrasts"])
    assert result["baseline"]["added_donors"] == 0


def test_withdrawal_and_single_technical_missing_keep_ITT_denominators(full):
    rows = synthetic_outcomes(full, missing_drill=True)
    result = analyze_outcomes(full, rows, permutation_draws=9)
    arms = {r["arm"]: r for r in result["arms"]}
    assert all(a["randomized_donors"] == 24 for a in arms.values())
    assert arms["G0"]["point_mean"] is None
    assert arms["G1"]["point_mean"] is None
    assert arms["G0"]["mean_upper"] - arms["G0"]["mean_lower"] == pytest.approx(1/24)
    assert arms["G1"]["mean_upper"] - arms["G1"]["mean_lower"] == pytest.approx(1/(24*16))
    c10, c21 = result["contrasts"]
    assert all(c["point_estimate"] is None and c["sharp_null_monte_carlo_p"] is None for c in result["contrasts"])
    assert c10["missingness_bounds"][1] - c10["missingness_bounds"][0] == pytest.approx(17/384)
    assert c21["missingness_bounds"][1] - c21["missingness_bounds"][0] == pytest.approx(1/384)


def test_all_missing_remains_fully_unidentified(full, complete):
    rows = deepcopy(complete)
    for row in rows:
        row.update(status="technical_missing", accepted=None, fallback_mode="", fallback_run_id="")
    result = analyze_outcomes(full, rows, permutation_draws=9)
    assert all(c["missingness_bounds"] == [-1, 1] for c in result["contrasts"])
    assert result["baseline"]["mean_bounds"] == [0, 1]
    assert all(a["full_minus_masked_lower"] == -1 and a["full_minus_masked_upper"] == 1 for a in result["ablation"])


@pytest.mark.parametrize("arms,packets,formal,pilot,reviews,multiplicity", [(3,81,576,72,2784,2),(2,54,384,48,1824,1)])
def test_resource_units_and_planning_arithmetic(arms, packets, formal, pilot, reviews, multiplicity):
    plan = resource_plan(build_design(arms))
    units = plan["units"]
    assert units["full_source_pregrades_three_experts"] == 90
    assert units["packets_including_pilot"] == packets
    assert units["formal_source_regrades_max"] == formal
    assert units["pilot_source_regrades_max"] == pilot
    assert units["independent_final_reviews"] == reviews
    assert units["additional_fresh_panel_reviews_included"] == 0
    for row in plan["cost_scenarios"]:
        assert row["review_hours"] == reviews * row["minutes_per_full_review_assumed"] / 60
        assert row["hours_with_contingency"] == pytest.approx(1.2*(sum(plan["fixed_hours_assumed"].values())+row["review_hours"]))
    assert all(p["multiplicity"] == multiplicity for p in plan["precision_scenarios"])
    if arms == 3:
        assert [s["hours_with_contingency"] for s in plan["cost_scenarios"]] == pytest.approx([771.12,993.84])
        assert [s["approx_halfwidth_pp"] for s in plan["precision_scenarios"]] == pytest.approx([9.7055585111,16.1759308518])


def test_bundle_is_reproducible_and_every_hash_checks(tmp_path):
    first = write_design_bundle(tmp_path / "a", seed=7, permutation_draws=9)
    second = write_design_bundle(tmp_path / "b", seed=7, permutation_draws=9)
    assert first == second
    assert len(first["files"]) == 24
    for row in first["files"]:
        path = tmp_path / "a" / row["path"]
        assert sha256(path.read_bytes()).hexdigest() == row["sha256"]
    audit = json.loads((tmp_path / "a/full_72/audit.json").read_text())
    assert audit["synthetic_drills"]["complete"]["evidence_type"].startswith("synthetic")


@pytest.mark.parametrize("arms,seed", [(1,2),(4,2),(True,2),(3,-1),(3,True)])
def test_invalid_design_inputs_rejected(arms, seed):
    with pytest.raises(ValueError):
        build_design(arms, seed)

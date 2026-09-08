"""Frozen knowledge-transfer designs and synthetic analysis drills; no model calls.

The randomization unit is a donor, within skill/source blocks. Target cases and
repeat labels control the measurement battery; neither creates additional donors.
All supplied numerical costs and endpoint SDs are planning assumptions.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from statistics import NormalDist, mean, variance


SCHEMA_VERSION = "1.0"
CONDITIONS = ("applicable", "structural_change", "boundary_violated")
DEFAULT_SEED = 20260908
KNOWN_STATUSES = {"success", "failed", "timeout", "no_submission", "empty_fallback"}
MISSING_STATUSES = {"withdrawn", "technical_missing"}


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _hash(value: object) -> str:
    return sha256(_canonical(value)).hexdigest()


def _rng(seed: int, purpose: str) -> random.Random:
    return random.Random(int(_hash([seed, purpose]), 16))


def _run_id(kind: str, donor: str, target: str, repeat: int) -> str:
    return f"{kind}:{donor or 'shared'}:{target}:R{repeat}"


def _ablation_targets(targets: list[dict], form: str) -> list[str]:
    rows = [t for t in targets if t["form_id"] == form]
    selected = []
    for condition, count in (("boundary_violated", 2), ("structural_change", 1), ("applicable", 1)):
        selected.extend(sorted(t["target_id"] for t in rows if t["condition"] == condition)[:count])
    if len(selected) != 4:
        raise ValueError("form cannot supply the predeclared 2/1/1 ablation composition")
    return selected


def _make_run(kind: str, allocation: dict | None, target: dict, repeat: int, seed: int) -> dict:
    donor = allocation["donor_id"] if allocation else ""
    return {
        "run_id": _run_id(kind, donor, target["target_id"], repeat),
        "kind": kind,
        "donor_id": donor,
        "arm": allocation["arm"] if allocation else "no_memory",
        "block_id": allocation["block_id"] if allocation else "",
        "form_id": target["form_id"],
        "target_id": target["target_id"],
        "family_id": target["family_id"],
        "condition": target["condition"],
        "repeat_id": repeat,
        "pairing_label": f"{target['target_id']}:R{repeat}",
        "planned_provider_seed": int(_hash([seed, target["target_id"], repeat])[:8], 16) % (2**31),
        "provider_seed_applied": False,
        "repeat_control": "label_only_until_provider_seed_support_is_verified",
        "matched_full_run_id": _run_id("main", donor, target["target_id"], repeat) if kind == "ablation" else "",
        "evidence_type": "planned_run_not_executed",
    }


def build_design(arms: int = 3, seed: int = DEFAULT_SEED) -> dict:
    """Build 12 blocks, with two donor slots per arm in every block."""
    if arms not in (2, 3) or isinstance(arms, bool):
        raise ValueError("arms must be 2 or 3")
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    arm_names = [f"G{i}" for i in range(arms)]
    targets = []
    for family in range(8):
        for c, condition in enumerate(CONDITIONS):
            targets.append({
                "target_id": f"T{family + 1:02d}_{condition}",
                "family_id": f"F{family + 1:02d}",
                "condition": condition,
                "form_id": f"TF{(c - family) % 3 + 1}",
                "material_status": "design_slot_requires_validated_material",
            })
    allocations = []
    for skill in range(2):
        for batch in range(6):
            block = f"S{skill + 1}_B{batch + 1:02d}"
            labels = [arm for arm in arm_names for _ in range(2)]
            _rng(seed, f"assignment:{block}:{arms}").shuffle(labels)
            block_rows = []
            for slot, arm in enumerate(labels, 1):
                block_rows.append({
                    "donor_id": f"{block}_D{slot:02d}",
                    "packet_id": f"P_{block}_D{slot:02d}",
                    "block_id": block,
                    "skill_stratum": f"S{skill + 1}",
                    "source_batch": f"B{batch + 1:02d}",
                    "source_queue": [f"SRC_B{batch + 1:02d}_{j}" for j in range(1, 5)],
                    "arm": arm,
                    "form_id": f"TF{(batch + skill) % 3 + 1}",
                    "ablation_selected": False,
                    "active_collection_minutes": 120,
                    "training_minutes": 20,
                    "participant_status": "unrecruited_design_slot",
                })
            for arm in arm_names[1:]:
                candidates = [r for r in block_rows if r["arm"] == arm]
                _rng(seed, f"ablation:{block}:{arm}:{arms}").choice(candidates)["ablation_selected"] = True
            allocations.extend(block_rows)
    runs = []
    for allocation in allocations:
        form_targets = [t for t in targets if t["form_id"] == allocation["form_id"]]
        for target in form_targets:
            for repeat in (1, 2):
                runs.append(_make_run("main", allocation, target, repeat, seed))
        if allocation["ablation_selected"]:
            selected = _ablation_targets(targets, allocation["form_id"])
            for target in form_targets:
                if target["target_id"] in selected:
                    for repeat in (1, 2):
                        runs.append(_make_run("ablation", allocation, target, repeat, seed))
    for target in targets:
        for repeat in (1, 2):
            runs.append(_make_run("baseline", None, target, repeat, seed))
    config = {"schema_version": SCHEMA_VERSION, "arms": arm_names, "seed": seed,
              "blocks": 12, "donors_per_arm_per_block": 2, "repeats_per_target": 2}
    design = {"config": config, "seed_config_sha256": _hash(config),
              "allocations": allocations, "targets": targets, "runs": runs}
    design["design_sha256"] = _hash(design)
    validate_design(design)
    return design


def validate_design(design: dict) -> dict:
    """Reject invalid allocation, exposure, pairing, or run-denominator contracts."""
    cfg, allocations, targets, runs = (design[k] for k in ("config", "allocations", "targets", "runs"))
    arms = cfg["arms"]
    if arms not in (["G0", "G1"], ["G0", "G1", "G2"]):
        raise ValueError("unsupported arms")
    donors = {a["donor_id"]: a for a in allocations}
    target_map = {t["target_id"]: t for t in targets}
    run_map = {r["run_id"]: r for r in runs}
    if (len(donors) != len(allocations) or len({a["packet_id"] for a in allocations}) != len(allocations)
            or len(target_map) != len(targets) or len(run_map) != len(runs)):
        raise ValueError("duplicate donor, target or run ID")
    if len(allocations) != 24 * len(arms) or len(targets) != 24:
        raise ValueError("wrong donor/target denominator")
    expected_family_conditions = {(f"F{i:02d}", c) for i in range(1, 9) for c in CONDITIONS}
    if {(t["family_id"], t["condition"]) for t in targets} != expected_family_conditions:
        raise ValueError("target family/condition coverage is not 8 by 3")
    forms = {f"TF{i}" for i in range(1, 4)}
    for form in forms:
        rows = [t for t in targets if t["form_id"] == form]
        if len(rows) != 8 or len({t["family_id"] for t in rows}) != 8:
            raise ValueError("each form requires one case from each family")
        if sorted(Counter(t["condition"] for t in rows).values()) != [2, 3, 3]:
            raise ValueError("form conditions must rotate 3/3/2")
    blocks = defaultdict(list)
    for a in allocations:
        blocks[a["block_id"]].append(a)
    expected_blocks = {f"S{s}_B{b:02d}" for s in (1, 2) for b in range(1, 7)}
    if set(blocks) != expected_blocks:
        raise ValueError("wrong skill/source blocks")
    for block, rows in blocks.items():
        if Counter(r["arm"] for r in rows) != {a: 2 for a in arms}:
            raise ValueError("each block requires two donors per arm")
        if len({r["form_id"] for r in rows}) != 1 or len({tuple(r["source_queue"]) for r in rows}) != 1:
            raise ValueError("block members must share form and source queue")
        for r in rows:
            expected_queue = [f"SRC_{r['source_batch']}_{j}" for j in range(1, 5)]
            if block != f"{r['skill_stratum']}_{r['source_batch']}" or r["source_queue"] != expected_queue:
                raise ValueError("inconsistent block/source membership")
        if Counter(r["arm"] for r in rows if r["ablation_selected"]) != {a: 1 for a in arms[1:]}:
            raise ValueError("ablation requires one eligible donor per arm per block")
    for skill in ("S1", "S2"):
        form_counts = Counter(rows[0]["form_id"] for rows in blocks.values() if rows[0]["skill_stratum"] == skill)
        if form_counts != {f: 2 for f in forms}:
            raise ValueError("each skill must have two blocks per form")
    expected = {}
    for a in allocations:
        selected = _ablation_targets(targets, a["form_id"]) if a["ablation_selected"] else []
        for t in targets:
            if t["form_id"] == a["form_id"]:
                for repeat in (1, 2):
                    row = _make_run("main", a, t, repeat, cfg["seed"])
                    expected[row["run_id"]] = row
                    if t["target_id"] in selected:
                        row = _make_run("ablation", a, t, repeat, cfg["seed"])
                        expected[row["run_id"]] = row
    for t in targets:
        for repeat in (1, 2):
            row = _make_run("baseline", None, t, repeat, cfg["seed"])
            expected[row["run_id"]] = row
    if set(run_map) != set(expected):
        raise ValueError("missing or unexpected scheduled runs")
    for key, row in run_map.items():
        if row != expected[key]:
            raise ValueError(f"run metadata or matched pairing differs: {key}")
    if _hash(cfg) != design["seed_config_sha256"]:
        raise ValueError("seed/config hash mismatch")
    if _hash({k: v for k, v in design.items() if k != "design_sha256"}) != design["design_sha256"]:
        raise ValueError("design hash mismatch")
    return {"donors": len(allocations), "blocks": len(blocks), "targets": len(targets),
            "run_counts": dict(Counter(r["kind"] for r in runs)), "total_runs": len(runs),
            "valid": True, "scope": "fixed test forms; no population-generalization or power claim"}


def synthetic_outcomes(design: dict, missing_drill: bool = False) -> list[dict]:
    """Invent outcomes only to exercise bookkeeping; effects are not evidence."""
    validate_design(design)
    seed = design["config"]["seed"]
    base = {}
    for r in design["runs"]:
        if r["kind"] == "baseline":
            base[r["pairing_label"]] = int(_rng(seed, "synthetic:baseline:" + r["pairing_label"]).random() < .45)
    empty_donors = {next(a["donor_id"] for a in design["allocations"] if a["arm"] == arm)
                    for arm in design["config"]["arms"]}
    withdrawal = next(a["donor_id"] for a in reversed(design["allocations"]) if a["arm"] == "G0")
    technical = next(r["run_id"] for r in reversed(design["runs"]) if r["kind"] == "main" and r["arm"] == "G1")
    rows = []
    for r in design["runs"]:
        row = {"run_id": r["run_id"], "evidence_type": "synthetic_drill_not_expert_or_model_data",
               "status": "success", "accepted": None, "fallback_mode": "", "fallback_run_id": ""}
        if missing_drill and r["donor_id"] == withdrawal:
            row["status"] = "withdrawn"
        elif missing_drill and r["run_id"] == technical:
            row["status"] = "technical_missing"
        elif r["kind"] == "baseline":
            row["accepted"] = base[r["pairing_label"]]
            row["status"] = "success" if row["accepted"] else "failed"
        elif r["donor_id"] in empty_donors:
            row.update(status="empty_fallback", accepted=base[r["pairing_label"]],
                       fallback_mode="reused_shared_baseline",
                       fallback_run_id=_run_id("baseline", "", r["target_id"], r["repeat_id"]))
        else:
            u = _rng(seed, "synthetic:" + r["run_id"]).random()
            probability = {"G0": .48, "G1": .55, "G2": .59}[r["arm"]]
            probability -= .10 if r["condition"] == "boundary_violated" else 0
            probability -= .08 if r["kind"] == "ablation" else 0
            row["accepted"] = int(u < probability)
            row["status"] = "success" if row["accepted"] else ("timeout" if u > .95 else "failed")
        rows.append(row)
    validate_outcomes(design, rows)
    return rows


def validate_outcomes(design: dict, outcomes: list[dict]) -> dict[str, dict]:
    """A missing outcome needs a manifest row with an explicit missing status."""
    validate_design(design)
    found = {r["run_id"]: r for r in outcomes}
    expected = {r["run_id"]: r for r in design["runs"]}
    if len(found) != len(outcomes):
        raise ValueError("duplicate outcome run IDs")
    if set(found) != set(expected):
        raise ValueError("missing or unexpected outcome runs; encode true missingness explicitly")
    origins = {r.get("evidence_type") for r in outcomes}
    if len(origins) != 1 or not origins <= {"synthetic_drill_not_expert_or_model_data", "observed"}:
        raise ValueError("do not mix synthetic and observed outcomes")
    withdrawn_donors = set()
    for key, row in found.items():
        status, accepted = row["status"], row["accepted"]
        if status in MISSING_STATUSES:
            if accepted is not None:
                raise ValueError("missing status cannot carry an observed score")
            if status == "withdrawn":
                if not expected[key]["donor_id"]:
                    raise ValueError("shared baseline has no donor to withdraw")
                withdrawn_donors.add(expected[key]["donor_id"])
        elif status in KNOWN_STATUSES:
            if type(accepted) is not int or accepted not in (0, 1):
                raise ValueError("known status requires binary accepted outcome")
            if status == "success" and accepted != 1:
                raise ValueError("success requires acceptance")
            if status in {"failed", "timeout", "no_submission"} and accepted != 0:
                raise ValueError("failure/timeout/no submission must remain a failure")
        else:
            raise ValueError("unknown outcome status")
        if status == "empty_fallback":
            if not expected[key]["donor_id"]:
                raise ValueError("shared baseline is not an empty donor")
            if row.get("fallback_mode") == "reused_shared_baseline":
                scheduled = expected[key]
                base_id = _run_id("baseline", "", scheduled["target_id"], scheduled["repeat_id"])
                if row.get("fallback_run_id") != base_id or found[base_id]["accepted"] != accepted:
                    raise ValueError("reused empty fallback must match its actual shared baseline")
            elif row.get("fallback_mode") != "executed_no_memory":
                raise ValueError("empty fallback requires explicit execution/reuse provenance")
        elif row.get("fallback_mode") or row.get("fallback_run_id"):
            raise ValueError("fallback provenance on a non-fallback outcome")
    for key, scheduled in expected.items():
        if scheduled["donor_id"] in withdrawn_donors and found[key]["status"] != "withdrawn":
            raise ValueError("withdrawn donor data cannot remain in other run rows")
    return found


def _mean_bounds(values: list[int | None]) -> tuple[float, float]:
    if not values:
        raise ValueError("empty denominator")
    known = sum(v for v in values if v is not None)
    missing = sum(v is None for v in values)
    return known / len(values), (known + missing) / len(values)


def _blocked_permutation_p(blocks: list[tuple[list[float], list[float]]], observed: float,
                           seed: int, draws: int) -> float:
    """Monte Carlo conditional randomization test of a pairwise sharp null.

Condition on the units allocated to the two compared arms in each block; the
other arm stays fixed. The +1 correction prevents a zero Monte Carlo p-value.
This is not inversion for an average-effect confidence interval.
"""
    rng = _rng(seed, "sharp_null_permutations")
    extreme = 0
    for _ in range(draws):
        differences = []
        for lhs, rhs in blocks:
            pooled = lhs + rhs
            rng.shuffle(pooled)
            differences.append(mean(pooled[:2]) - mean(pooled[2:]))
        extreme += abs(mean(differences)) >= abs(observed) - 1e-12
    return (1 + extreme) / (1 + draws)


def analyze_outcomes(design: dict, outcomes: list[dict], alpha: float = .05,
                     permutation_draws: int = 1999) -> dict:
    """Donor-level ITT with fixed task weights and explicit missingness bounds."""
    if not 0 < alpha < 1 or type(permutation_draws) is not int or permutation_draws < 1:
        raise ValueError("invalid alpha or permutation count")
    found = validate_outcomes(design, outcomes)
    arms = design["config"]["arms"]
    donor_rows = []
    for allocation in design["allocations"]:
        main = [r for r in design["runs"] if r["kind"] == "main" and r["donor_id"] == allocation["donor_id"]]
        task_bounds = []
        for target in sorted({r["target_id"] for r in main}):
            values = [found[r["run_id"]]["accepted"] for r in main if r["target_id"] == target]
            task_bounds.append(_mean_bounds(values))
        lower = mean(v[0] for v in task_bounds)
        upper = mean(v[1] for v in task_bounds)
        donor_rows.append({"donor_id": allocation["donor_id"], "block_id": allocation["block_id"],
                           "arm": allocation["arm"], "form_id": allocation["form_id"],
                           "scheduled_targets": 8, "scheduled_runs": 16,
                           "known_runs": sum(found[r["run_id"]]["accepted"] is not None for r in main),
                           "mean_lower": lower, "mean_upper": upper,
                           "point_mean": lower if lower == upper else None,
                           "status_counts": dict(Counter(found[r["run_id"]]["status"] for r in main))})
    arm_rows = []
    for arm in arms:
        selected = [d for d in donor_rows if d["arm"] == arm]
        lower, upper = mean(d["mean_lower"] for d in selected), mean(d["mean_upper"] for d in selected)
        arm_rows.append({"arm": arm, "randomized_donors": len(selected),
                         "complete_donors": sum(d["point_mean"] is not None for d in selected),
                         "mean_lower": lower, "mean_upper": upper,
                         "point_mean": lower if lower == upper else None})
    arm_map = {a["arm"]: a for a in arm_rows}
    contrasts = []
    multiplicity = len(arms) - 1
    critical = NormalDist().inv_cdf(1 - alpha / (2 * multiplicity))
    for lhs, rhs in zip(arms[1:], arms[:-1]):
        a, b = arm_map[lhs], arm_map[rhs]
        row = {"contrast": f"{lhs}-{rhs}", "lhs_donors": a["randomized_donors"],
               "rhs_donors": b["randomized_donors"],
               "missingness_bounds": [a["mean_lower"] - b["mean_upper"], a["mean_upper"] - b["mean_lower"]],
               "point_estimate": None, "approx_neyman_se": None, "approx_simultaneous_interval": None,
               "sharp_null_monte_carlo_p": None, "bonferroni_sharp_null_p": None,
               "inference_status": "unresolved_true_missingness_no_complete_case_substitution"}
        if a["point_mean"] is not None and b["point_mean"] is not None:
            blocks = []
            for block in sorted({d["block_id"] for d in donor_rows}):
                blocks.append(([d["point_mean"] for d in donor_rows if d["block_id"] == block and d["arm"] == lhs],
                               [d["point_mean"] for d in donor_rows if d["block_id"] == block and d["arm"] == rhs]))
            estimate = mean(mean(x) - mean(y) for x, y in blocks)
            neyman_var = sum(variance(x) / 2 + variance(y) / 2 for x, y in blocks) / len(blocks)**2
            se = math.sqrt(neyman_var)
            p = _blocked_permutation_p(blocks, estimate, design["config"]["seed"], permutation_draws)
            row.update(point_estimate=estimate, approx_neyman_se=se,
                       approx_simultaneous_interval=[max(-1., estimate - critical * se), min(1., estimate + critical * se)],
                       sharp_null_monte_carlo_p=p, bonferroni_sharp_null_p=min(1., multiplicity * p),
                       inference_status="complete_ITT_fixed_battery_approximate_mean_effect_interval")
        contrasts.append(row)
    ablation = []
    for a in design["allocations"]:
        if not a["ablation_selected"]:
            continue
        pairs = [r for r in design["runs"] if r["kind"] == "ablation" and r["donor_id"] == a["donor_id"]]
        differences = []
        for r in pairs:
            full = found[r["matched_full_run_id"]]["accepted"]
            masked = found[r["run_id"]]["accepted"]
            # Use [0,1] for each missing binary endpoint, independently.
            differences.append(((0 if full is None else full) - (1 if masked is None else masked),
                                (1 if full is None else full) - (0 if masked is None else masked)))
        ablation.append({"donor_id": a["donor_id"], "arm": a["arm"], "block_id": a["block_id"],
                         "matched_pairs": len(pairs), "full_minus_masked_lower": mean(v[0] for v in differences),
                         "full_minus_masked_upper": mean(v[1] for v in differences)})
    baseline = _mean_bounds([found[r["run_id"]]["accepted"] for r in design["runs"] if r["kind"] == "baseline"])
    return {"evidence_type": next(iter(found.values()))["evidence_type"], "design_sha256": design["design_sha256"],
            "estimand": "donor-policy effect on the fixed, block-balanced target battery; not all professional tasks",
            "weighting": "two scheduled repeats per task, then eight tasks per donor, then randomized donors",
            "inference_boundary": "Condition on the fixed task battery and realized shared-baseline/recipient execution draws. Neyman normal intervals are approximate, not finite-sample exact. Conditional Monte Carlo permutation p-values test pairwise sharp nulls; they are not mean-effect CIs. No variance or coverage claim for fresh recipient draws, new reference panels, or APEX rankings.",
            "missingness_boundary": "Bounds encode unknown outcomes in [0,1]; not confidence intervals. Withdrawals are not empty packets; no complete-case ITT claim.",
            "fallback_boundary": "Shared-baseline reuse is explicit and creates no extra donors. Inference conditions on that realized reference; it does not estimate shared-reference variance over fresh baseline draws. Repeat labels do not prove provider seed reproducibility.",
            "alpha": alpha, "multiplicity": multiplicity, "permutation_draws": permutation_draws,
            "donors": donor_rows, "arms": arm_rows, "contrasts": contrasts,
            "baseline": {"runs": 48, "mean_bounds": list(baseline), "added_donors": 0},
            "ablation": ablation,
            "ablation_boundary": "Matched content-availability contrast on preselected cases; not the collection-time opportunity cost.",
            "status_counts": dict(Counter(r["status"] for r in outcomes))}


def resource_plan(design: dict) -> dict:
    counts = validate_design(design)
    n, arm_count = counts["donors"], len(design["config"]["arms"])
    pilot = 3 * arm_count
    units = {
        "formal_donors": n, "pilot_donors": pilot, "packets_including_pilot": n + pilot,
        "formal_source_cases": 24, "development_source_cases": 6,
        "full_source_pregrades_three_experts": (24 + 6) * 3,
        "formal_source_attempts_max": n * 4, "formal_source_regrades_max": n * 4 * 2,
        "pilot_source_attempts_max": pilot * 4, "pilot_source_regrades_max": pilot * 4 * 2,
        "final_outputs": counts["total_runs"], "independent_final_reviews": 2 * counts["total_runs"],
        "additional_fresh_panel_reviews_included": 0,
    }
    hours = {"formal_collection": n * 2., "formal_training": n / 3., "pilot_collection_and_training": pilot * 7 / 3,
             "material_creation_and_validation_assumed": 120., "source_pregrading_packet_audit_current_acceptance_assumed": 78.,
             "acceptance_training_coordination_assumed": 70.}
    fixed = sum(hours.values())
    scenarios = []
    for minutes in (4, 8):
        review = units["independent_final_reviews"] * minutes / 60
        subtotal = fixed + review
        scenarios.append({"minutes_per_full_review_assumed": minutes, "review_hours": review,
                          "subtotal_hours": subtotal, "contingency_fraction_assumed": .2,
                          "hours_with_contingency": 1.2 * subtotal, "rate_usd_per_hour_assumed": 100.,
                          "usd_at_assumed_rate": 1.2 * subtotal * 100})
    multiplicity = arm_count - 1
    z = NormalDist().inv_cdf(1 - .05 / (2 * multiplicity))
    precision = [{"donor_endpoint_sd_assumed": sd, "donors_per_arm": 24, "multiplicity": multiplicity,
                  "normal_critical_value": z, "approx_halfwidth_pp": 100 * z * sd * math.sqrt(2 / 24)}
                 for sd in (.15, .25)]
    return {"evidence_type": "planning_assumptions_not_actual_costs_or_power", "units": units,
            "fixed_hours_assumed": hours, "fixed_hours_subtotal": fixed, "cost_scenarios": scenarios,
            "precision_scenarios": precision,
            "scope": "The original bundled 78-hour allowance and other overhead assumptions are retained, not re-estimated from actual timings. The two-arm case still budgets the shared three-expert source summary protocol.",
            "unpriced_or_unverified": ["candidate screening and eligibility yield", "withdrawal/data-permission loss",
                                       "material-specific throughput", "adjudication and rework beyond contingency",
                                       "any independent fresh-panel repeat module", "API/infrastructure", "researcher development/analysis/writing"],
            "no_double_count_rule": "Reuse the same compliant independent material check when it supplies the required source pregrade; answer-key review alone is not three independent joint rater vectors.",
            "precision_boundary": "Normal approximation with assumed donor SD, not power, sample-size sufficiency or a finite-sample coverage guarantee."}


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError("refuse empty CSV without a schema")
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v for k, v in row.items()})


def _write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _audit_markdown(audit: dict) -> str:
    valid, resources = audit["validation"], audit["resources"]
    lines = ["# Knowledge-transfer design audit", "", "**Design and synthetic drill only. No participants recruited or models executed.**", "",
             f"Donors: {valid['donors']}; blocks: 12; fixed targets: 24; planned executions: {valid['total_runs']}.",
             "Each block has two donor slots per arm. Each skill uses each of three forms twice. Forms partition 24 targets and rotate condition counts 3/3/2.",
             "Ablation selects one eligible donor per block/arm before outcomes, and uses four of that donor's eight cases (2 boundary, 1 structural, 1 applicable).", "",
             "Provider seed support is unverified: R1/R2 are repeat labels, not claims of controlled model randomness.", "",
             "## Resource units (planning)", "", "| Unit | Count |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in resources["units"].items()]
    lines += ["", "## Cost assumptions", "", "| Minutes/full review | Review hours | Subtotal hours | With 20% allowance | USD at assumed $100/h |", "|---:|---:|---:|---:|---:|"]
    for row in resources["cost_scenarios"]:
        lines.append(f"| {row['minutes_per_full_review_assumed']} | {row['review_hours']:.1f} | {row['subtotal_hours']:.1f} | {row['hours_with_contingency']:.1f} | {row['usd_at_assumed_rate']:.0f} |")
    lines += ["", resources["scope"], "", "Not a complete quote. Unpriced/unverified: " + "; ".join(resources["unpriced_or_unverified"]) + ".",
              "", resources["no_double_count_rule"], "", "## Precision assumptions", "", "| Assumed donor SD | Contrasts | Approximate interval halfwidth (pp) |", "|---:|---:|---:|"]
    for row in resources["precision_scenarios"]:
        lines.append(f"| {row['donor_endpoint_sd_assumed']} | {row['multiplicity']} | {row['approx_halfwidth_pp']:.2f} |")
    lines += ["", resources["precision_boundary"], "", "## Synthetic bookkeeping drills", ""]
    for name in ("complete", "missing"):
        result = audit["synthetic_drills"][name]
        lines += [f"### {name}", "", "| Contrast | Point (pp) | Missingness bounds (pp) | Status |", "|---|---:|---|---|"]
        for row in result["contrasts"]:
            point = "unresolved" if row["point_estimate"] is None else f"{100 * row['point_estimate']:.2f}"
            lo, hi = row["missingness_bounds"]
            lines.append(f"| {row['contrast']} | {point} | [{100*lo:.2f}, {100*hi:.2f}] | {row['inference_status']} |")
        lines += ["", result["missingness_boundary"], ""]
    lines += [audit["synthetic_drills"]["complete"]["inference_boundary"], "",
              "Synthetic effects were invented solely to exercise the pipeline. They provide no evidence of knowledge value, expert quality, APEX ranking, economic savings or validated power.", ""]
    return "\n".join(lines)


def write_design_bundle(output_dir: Path, seed: int = DEFAULT_SEED, permutation_draws: int = 1999) -> dict:
    """Write only the designated generated bundle; hashes bind all emitted files."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    files = []
    summaries = []
    for arms, folder in ((3, "full_72"), (2, "fallback_48")):
        destination = output_dir / folder
        destination.mkdir(exist_ok=True)
        design = build_design(arms, seed)
        audit = {"validation": validate_design(design), "resources": resource_plan(design), "synthetic_drills": {}}
        _write_json(destination / "design.json", design)
        for name, rows in (("allocation", design["allocations"]), ("targets", design["targets"]), ("runs", design["runs"])):
            _write_csv(destination / f"{name}.csv", rows)
        contrast_rows = []
        for scenario in ("complete", "missing"):
            outcomes = synthetic_outcomes(design, missing_drill=scenario == "missing")
            result = analyze_outcomes(design, outcomes, permutation_draws=permutation_draws)
            audit["synthetic_drills"][scenario] = result
            _write_csv(destination / f"synthetic_outcomes_{scenario}.csv", outcomes)
            _write_csv(destination / f"synthetic_donors_{scenario}.csv", result["donors"])
            contrast_rows += [{"scenario": scenario, **r} for r in result["contrasts"]]
        _write_csv(destination / "synthetic_contrasts.csv", contrast_rows)
        _write_csv(destination / "resource_counts.csv", [{"unit": k, "count": v, "evidence_type": "planning"} for k, v in audit["resources"]["units"].items()])
        _write_json(destination / "audit.json", audit)
        (destination / "audit.md").write_text(_audit_markdown(audit), encoding="utf-8")
        emitted = ["design.json", "allocation.csv", "targets.csv", "runs.csv", "synthetic_outcomes_complete.csv",
                   "synthetic_outcomes_missing.csv", "synthetic_donors_complete.csv", "synthetic_donors_missing.csv",
                   "synthetic_contrasts.csv", "resource_counts.csv", "audit.json", "audit.md"]
        files += [destination / name for name in emitted]
        summaries.append({"folder": folder, "design_sha256": design["design_sha256"], **audit["validation"]})
    manifest = {"schema_version": SCHEMA_VERSION, "seed": seed, "permutation_draws": permutation_draws,
                "evidence_type": "planned_allocations_and_synthetic_drills_only", "designs": summaries,
                "generator_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
                "files": [{"path": str(p.relative_to(output_dir)), "sha256": sha256(p.read_bytes()).hexdigest()} for p in files]}
    _write_json(output_dir / "manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/design"))
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--permutation-draws", type=int, default=1999)
    args = parser.parse_args()
    manifest = write_design_bundle(args.output_dir, args.seed, args.permutation_draws)
    print(json.dumps({"output_dir": str(args.output_dir), "designs": manifest["designs"]}, indent=2))


if __name__ == "__main__":
    main()

"""Offline specimen delivery and independent fixture acceptance. No agent runs."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
from src.transfer_acceptance import load_manifest, validate_fixtures
from src.transfer_design import build_design, validate_design
from src.transfer_evidence import (
    CARD_FIELDS, EventRecorder, compile_test_packet, digest, freeze_packet,
    load_packet, packet_drill, scan_exposure, validate_compiler_directory, write_json,
)


def deliver_packets(output: Path) -> dict:
    """Seal actual source inputs and deliver packets to fresh target-input folders.

    Reads and packet exposure are engineering checks, not useful knowledge.
    The card is researcher-authored development material.
    """
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a fresh output directory; never overwrite collected records")
    output.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()
    source = next(c for c in manifest["cases"] if c["role"] == "source_development")
    targets = [c for c in manifest["cases"] if c["id"] != source["id"]]
    card = {
        "situation": "Business assumptions change in a planning workbook",
        "action": "Check the revenue arrangement and update the workbook and management note together",
        "evidence": "Researcher-authored interface specimen; no expert elicitation has occurred",
        "applicability": "Use the approved task facts and the current business arrangement",
        "exception": "Check whether a catalog-price change affects agreed fixed-contract revenue",
        "verification": "Recalculate outputs and preserve historical actuals",
    }
    assert set(card) == CARD_FIELDS
    report = {
        "evidence_type": "synthetic_packet_delivery_with_actual_file_io",
        "real_model_runs": 0, "real_expert_sessions": 0,
        "knowledge_affects_executor": False, "arms": {}, "recipient_bundles": [],
    }
    for arm in ("G0", "G1", "G2"):
        compiler = output / "compiler_inputs" / arm
        compiler.mkdir(parents=True)
        recorder = EventRecorder(output / "audit" / f"{arm}.jsonl")
        inventory, operations = [], []
        for role, source_path in source["participant"].items():
            path = Path(source_path)
            destination = compiler / path.name
            shutil.copyfile(path, destination)
            destination.read_bytes()
            recorder.record("read", {role: destination})
            inventory.append({"name": destination.name, "sha256": digest(destination)})
            operations.append({"action": "read", "detail": f"Read source {destination.name}; no repair or model execution"})
        payload = {"source_files": inventory, "operations": operations,
                   "cards": [] if arm == "G0" else [card]}
        write_json(compiler / "input.json", payload)
        audit = validate_compiler_directory(compiler, payload)
        packet_path = output / "frozen_packets" / arm / "memory.json"
        frozen = freeze_packet(compile_test_packet(payload), packet_path)
        recorder.record("check", {"packet": packet_path}, check="frozen_test_double_packet")
        recorder.record("submitted")
        report["arms"][arm] = {"packet": frozen, "compiler_exposure": audit,
            "compiler_directory": str(compiler.relative_to(output)),
            "packet_path": str(packet_path.relative_to(output))}
        for target in targets:
            inputs = output / "recipient_inputs" / arm / target["id"]
            inputs.mkdir(parents=True)
            for value in target["participant"].values():
                path = Path(value)
                shutil.copyfile(path, inputs / path.name)
            shutil.copyfile(packet_path, inputs / "memory.json")
            memory = load_packet(inputs / "memory.json", frozen["sha256"])
            exposure = scan_exposure(inputs)
            if not exposure["passed"] or "arm" in memory:
                raise ValueError("Invalid recipient exposure")
            if {p.name for p in inputs.iterdir()} != {"input.xlsx", "memo.md", "instructions.md", "memory.json"}:
                raise ValueError("Recipient bundle has unexpected files")
            report["recipient_bundles"].append({
                "directory": str(inputs.relative_to(output)), "target_id": target["id"],
                "packet_sha256": frozen["sha256"], "exposure": exposure,
            })
    report["limits"] = "G0 reads are an incomplete demonstration specimen. G1/G2 cards are researcher authored. No extractor quality, agent behavior, or transfer efficacy is evaluated."
    write_json(output / "delivery_report.json", report)
    return report


def run_demo(output: Path, with_recalculation: bool = True) -> dict:
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Choose a fresh output directory")
    report = deliver_packets(output / "delivery")
    drill = packet_drill(output / "failure_drill")
    designs = [validate_design(build_design(arms)) for arms in (3, 2)]
    result = {
        "evidence_type": "engineering_verification_only",
        "real_model_runs": 0, "real_expert_sessions": 0,
        "recipient_bundles_checked": len(report["recipient_bundles"]),
        "packet_states_checked": len(drill["cases"]), "designs": designs,
        "recalculation_status": "NOT_RUN",
    }
    if with_recalculation:
        fixtures = validate_fixtures()
        write_json(output / "fixture_validation.json", fixtures)
        result.update({
            "recalculation_status": "PASS" if fixtures["all_expected_states_detected"] and fixtures["all_recalculation_probes_pass"] else "FAIL",
            "fixture_states_checked": len(fixtures["fixtures"]),
            "core_states": sum(r["state"] != "legal_alternative" for r in fixtures["fixtures"]),
            "legal_alternatives": sum(r["state"] == "legal_alternative" for r in fixtures["fixtures"]),
            "input_change_probes": len(fixtures["input_change_probes"]),
        })
    write_json(output / "summary.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/demo"))
    parser.add_argument("--packets-only", action="store_true", help="Skip workbook acceptance; reports it as NOT_RUN")
    args = parser.parse_args()
    summary = run_demo(args.output_dir, not args.packets_only)
    print(json.dumps(summary, indent=2))
    if summary["recalculation_status"] == "FAIL":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Offline pre-application material and packet plumbing. No model or human calls.

The deterministic compiler is a TEST DOUBLE, not the G0 LLM baseline. Actual
file operations can be recorded, but their runtime is never expert work time.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import shutil
import time
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts"
VERSION = "preapplication-plumbing-v1"
CARD_FIELDS = {"situation", "action", "evidence", "applicability", "exception", "verification"}
AUDIT_MARKERS = ("G2_REPORT_ONLY_TOKEN", "HIDDEN_REFERENCE_TOKEN", "TARGET_FEEDBACK_ONLY_TOKEN")


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def contained_file(base: Path, relative: str) -> Path:
    candidate = base / relative
    if Path(relative).is_absolute() or candidate.is_symlink():
        raise ValueError("absolute or symlinked material path")
    resolved = candidate.resolve()
    if not resolved.is_relative_to(base.resolve()) or not resolved.is_file():
        raise ValueError("material outside allowed directory or missing")
    return resolved


def scan_exposure(directory: Path) -> dict:
    """Check concrete file surfaces; this is not a general sandbox/security proof."""
    issues, checked = [], []
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            issues.append({"path": str(path), "issue": "symlink"})
            continue
        if not path.is_file():
            continue
        checked.append(str(path.relative_to(directory)))
        if path.suffix.lower() == ".xlsx":
            with zipfile.ZipFile(path) as archive:
                texts = []
                for name in archive.namelist():
                    if name.endswith((".xml", ".rels")):
                        body = archive.read(name).decode("utf-8")
                        texts.append(body)
                        if "comments" in name.lower() or "externalLink" in name:
                            issues.append({"path": str(path), "issue": "comment_or_external_link", "member": name})
                        if name == "xl/workbook.xml" and ('state="hidden"' in body or 'state="veryHidden"' in body):
                            issues.append({"path": str(path), "issue": "hidden_sheet"})
                text = "\n".join(texts)
        elif path.suffix.lower() in {".json", ".jsonl", ".md", ".txt", ".csv"}:
            text = path.read_text(encoding="utf-8")
        else:
            issues.append({"path": str(path), "issue": "unreviewed_file_type"})
            continue
        for marker in AUDIT_MARKERS:
            if marker in text:
                issues.append({"path": str(path), "issue": marker})
    return {"passed": not issues, "checked_files": checked, "issues": issues,
            "boundary": "allowlisted file paths and enumerated ZIP/text surfaces; not semantic leakage certification"}


def rating_summary(matrix: list[list[int]]) -> dict:
    if not matrix or not matrix[0] or any(len(row) != len(matrix[0]) for row in matrix):
        raise ValueError("empty/ragged rating matrix")
    if any(type(value) is not int or value not in (0, 1) for row in matrix for value in row):
        raise ValueError("ratings must be binary integers")
    n, k = len(matrix), len(matrix[0])
    counts = [sum(row[j] for row in matrix) for j in range(k)]
    return {"n": n, "criteria": [{"criterion_id": f"criterion_{j+1}", "valid": n, "missing": 0,
            "distribution": {"0": n-m, "1": m}, "mean": m/n} for j, m in enumerate(counts)],
            "all_pass_count_bounds": [max(0, sum(counts)-(k-1)*n), min(counts)]}




def compile_test_packet(compiler_input: dict) -> dict:
    """Uniform deterministic mock used to exercise packaging; no LLM extraction."""
    if set(compiler_input) != {"source_files", "operations", "cards"}:
        raise ValueError("unexpected compiler input field; reports/arm/target fields forbidden")
    if any(token in canonical(compiler_input) for token in AUDIT_MARKERS):
        raise ValueError("audit-only content in compiler input")
    cards = compiler_input["cards"]
    for card in cards:
        if set(card) != CARD_FIELDS or any(not isinstance(v, str) for v in card.values()):
            raise ValueError("malformed knowledge card")
    operations = compiler_input["operations"]
    if any(not isinstance(op, dict) or set(op) != {"action", "detail"}
           or op["action"] not in {"read", "write", "check"}
           or not isinstance(op["detail"], str) for op in operations):
        raise ValueError("unauthorized or malformed operation")
    for item in compiler_input["source_files"]:
        if set(item) != {"name", "sha256"} or not all(isinstance(v, str) for v in item.values()):
            raise ValueError("unexpected source field")
    payload = {"format": VERSION, "evidence_type": "scripted_compiler_test_double",
               "cards": cards, "demonstration": operations,
               "state": "nonempty" if cards or operations else "empty"}
    if len(canonical(payload).encode("utf-8")) > 24000:
        raise ValueError("packet exceeds fixed prototype byte cap; no silent truncation")
    return payload


def validate_compiler_directory(directory: Path, compiler_input: dict) -> dict:
    """Validate the sealed input-file inventory, not only marker strings."""
    if canonical(json.loads(contained_file(directory, "input.json").read_text(encoding="utf-8"))) != canonical(compiler_input):
        raise ValueError("on-disk compiler input differs from actual parameters")
    names = [item["name"] for item in compiler_input["source_files"]]
    if len(names) != len(set(names)):
        raise ValueError("duplicate source file")
    for item in compiler_input["source_files"]:
        path = contained_file(directory, item["name"])
        if digest(path) != item["sha256"]:
            raise ValueError("source file hash mismatch")
    present = {str(p.relative_to(directory)) for p in directory.rglob("*") if p.is_file() or p.is_symlink()}
    if present != set(names) | {"input.json"}:
        raise ValueError("unexpected file in compiler directory")
    result = scan_exposure(directory)
    if not result["passed"]:
        raise ValueError("compiler file exposure failed")
    return result


def freeze_packet(payload: dict, path: Path) -> dict:
    text = canonical(payload) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") != text:
        raise ValueError("frozen packet would change")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return {"sha256": digest(path), "bytes": len(text.encode("utf-8")), "state": payload["state"]}


def load_packet(path: Path, expected_hash: str) -> dict:
    if digest(path) != expected_hash:
        raise ValueError("frozen packet hash mismatch")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if set(payload) != {"format", "evidence_type", "cards", "demonstration", "state"}:
        raise ValueError("unauthorized recipient metadata")
    if payload["state"] not in {"empty", "nonempty"} or any(t in canonical(payload) for t in AUDIT_MARKERS):
        raise ValueError("invalid recipient packet")
    return payload


class EventRecorder:
    """Actual process timestamps and file hashes. No invented human durations."""
    def __init__(self, path: Path):
        if path.exists():
            raise ValueError("event log already exists")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.started, self.terminal = path, time.monotonic_ns(), False

    def record(self, action: str, files: dict[str, Path] | None = None, **detail) -> None:
        if self.terminal:
            raise ValueError("event after terminal / duplicate submit")
        if action not in {"read", "write", "check", "load_memory", "submitted", "timeout", "withdrawn", "technical_failure"}:
            raise ValueError("unknown event")
        if action in {"submitted", "timeout", "withdrawn", "technical_failure"}:
            self.terminal = True
        record = {"event_id": sum(1 for _ in self.path.open()) if self.path.exists() else 0,
                  "elapsed_seconds": (time.monotonic_ns()-self.started)/1e9,
                  "utc": datetime.now(timezone.utc).isoformat(), "action": action,
                  "measurement": "script_wall_clock_not_expert_labor", "detail": detail,
                  "file_sha256": {k: digest(v) for k, v in (files or {}).items()}}
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(canonical(record) + "\n")


def packet_drill(output: Path = BASE / "pipeline") -> dict:
    output.mkdir(parents=True, exist_ok=True)
    card = {"situation": "Source budget revisions", "action": "Update dependent calculations and memo together",
            "evidence": "Script-authored development card, not elicited human knowledge",
            "applicability": "Check the active revenue arrangement under the current case rules",
            "exception": "A catalog-price change need not change fixed-contract revenue",
            "verification": "Check current outputs and unchanged inputs"}
    report = {"evidence_type": "scripted_pipeline_drill", "real_model_runs": 0, "real_expert_sessions": 0, "cases": []}
    specs = {"G0_demo": {"source_files": [], "operations": [{"action": "write", "detail": "updated a source budget file"}], "cards": []},
             "G1_card": {"source_files": [], "operations": [], "cards": [card]},
             "G2_card": {"source_files": [], "operations": [], "cards": [card]},
             "partial": {"source_files": [], "operations": [{"action": "check", "detail": "unfinished source check"}], "cards": []},
             "empty": {"source_files": [], "operations": [], "cards": []}}
    for name, value in specs.items():
        compiler_dir = output / "compiler_inputs" / name
        write_json(compiler_dir / "input.json", value)
        payload = compile_test_packet(value)
        path = output / "packets" / name / "memory.json"
        record = freeze_packet(payload, path)
        load_packet(path, record["sha256"])
        report["cases"].append({"name": name, **record, "exposure": scan_exposure(compiler_dir),
                                 "fallback": "no_added_memory" if payload["state"] == "empty" else "provided_memory"})
    rejected = []
    for name, extra in (("raw_G2_field", {"joint_report": []}), ("target_feedback", {"target_feedback": "hidden"})):
        try:
            compile_test_packet({**specs["empty"], **extra})
        except ValueError:
            rejected.append(name)
    bad = {**specs["empty"], "cards": [{"action": "malformed"}]}
    attempts = 0
    for _ in range(2):  # initial + one identical retry; no response-based prompt repair
        attempts += 1
        try:
            compile_test_packet(bad)
        except ValueError:
            continue
    report["malformed"] = {"attempts": attempts, "state": "technical_failure", "retained": True}
    report["rejected_forbidden_inputs"] = rejected
    for terminal in ("timeout", "withdrawn", "technical_failure"):
        path = output / "event_examples" / f"{terminal}.jsonl"
        if path.exists():
            path.unlink()  # generated drill file only; never a collected participant record
        recorder = EventRecorder(path)
        recorder.record("read")
        recorder.record(terminal)
        try:
            recorder.record("submitted")
        except ValueError:
            report.setdefault("duplicate_submit_rejected", []).append(terminal)
    report["limits"] = "Deterministic compiler and scripted timestamps only. No baseline extraction-quality, expert-time, transfer-effect or G2 efficacy validation."
    write_json(output / "drill.json", report)
    return report

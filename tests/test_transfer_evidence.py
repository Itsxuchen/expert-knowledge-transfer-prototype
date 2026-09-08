"""Information-flow, frozen-packet and non-survivor contracts."""
import json
import zipfile
from pathlib import Path

import pytest

from src.transfer_evidence import (AUDIT_MARKERS, EventRecorder, canonical,
    compile_test_packet, contained_file, digest, freeze_packet, load_packet,
    packet_drill, rating_summary, scan_exposure)
from src.transfer_evidence import validate_compiler_directory
from src.transfer_evidence import BASE


def empty_input():
    return {"source_files": [], "operations": [], "cards": []}


def test_marginals_do_not_identify_joint():
    left = [[1, 1, 1], [1, 0, 0], [0, 1, 0]]
    right = [[1, 1, 0], [1, 0, 1], [0, 1, 0]]
    assert rating_summary(left) == rating_summary(right)
    assert sum(all(r) for r in left) != sum(all(r) for r in right)
    assert rating_summary(left)["all_pass_count_bounds"] == [0, 1]


@pytest.mark.parametrize("bad", [[], [[0], [0, 1]], [[True]], [[2]]])
def test_bad_matrices_rejected(bad):
    with pytest.raises(ValueError):
        rating_summary(bad)




@pytest.mark.parametrize("field", ["arm", "joint_report", "target_feedback", "screenshots", "reference_answer"])
def test_compiler_does_not_accept_report_or_target_paths(field):
    with pytest.raises(ValueError):
        compile_test_packet({**empty_input(), field: []})


@pytest.mark.parametrize("marker", AUDIT_MARKERS)
def test_compiler_rejects_audit_content_in_allowed_fields(marker):
    value = empty_input()
    value["operations"] = [{"action": "write", "detail": marker}]
    with pytest.raises(ValueError):
        compile_test_packet(value)


def test_empty_and_partial_are_distinct():
    assert compile_test_packet(empty_input())["state"] == "empty"
    value = {**empty_input(), "operations": [{"action": "check", "detail": "unfinished"}]}
    assert compile_test_packet(value)["state"] == "nonempty"


def test_frozen_content_cannot_change_and_no_arm_reaches_recipient(tmp_path):
    path = tmp_path / "memory.json"
    payload = compile_test_packet(empty_input())
    record = freeze_packet(payload, path)
    assert load_packet(path, record["sha256"]) == payload
    with pytest.raises(ValueError):
        freeze_packet({**payload, "state": "nonempty"}, path)
    path.write_text(canonical({**payload, "arm": "G2"}))
    with pytest.raises(ValueError):
        load_packet(path, digest(path))
    with pytest.raises(ValueError):
        load_packet(path, record["sha256"])


def test_directory_escape_and_symlink_rejected(tmp_path):
    source = tmp_path / "allowed"
    source.mkdir()
    outside = tmp_path / "secret.json"
    outside.write_text("{}")
    with pytest.raises(ValueError):
        contained_file(source, "../secret.json")
    (source / "alias.json").symlink_to(outside)
    with pytest.raises(ValueError):
        contained_file(source, "alias.json")
    assert not scan_exposure(source)["passed"]


def test_scan_checks_hidden_sheets_comments_and_embedded_marker(tmp_path):
    with zipfile.ZipFile(tmp_path / "book.xlsx", "w") as z:
        z.writestr("xl/workbook.xml", '<sheet state="hidden"/>')
        z.writestr("xl/comments/comment1.xml", AUDIT_MARKERS[1])
    issues = scan_exposure(tmp_path)["issues"]
    assert {r["issue"] for r in issues} == {"hidden_sheet", "comment_or_external_link", AUDIT_MARKERS[1]}


def test_event_records_actual_hash_and_prevents_duplicate_submit(tmp_path):
    source = tmp_path / "memo.md"
    source.write_text("before")
    recorder = EventRecorder(tmp_path / "events.jsonl")
    recorder.record("read", {"memo": source})
    source.write_text("after")
    recorder.record("write", {"memo": source})
    recorder.record("submitted")
    with pytest.raises(ValueError):
        recorder.record("submitted")
    rows = [json.loads(line) for line in recorder.path.read_text().splitlines()]
    assert rows[0]["file_sha256"] != rows[1]["file_sha256"]
    assert [r["elapsed_seconds"] for r in rows] == sorted(r["elapsed_seconds"] for r in rows)
    assert all(r["measurement"] == "script_wall_clock_not_expert_labor" for r in rows)


def test_failed_packets_and_terminal_states_retained(tmp_path):
    result = packet_drill(tmp_path)
    assert result["malformed"] == {"attempts": 2, "state": "technical_failure", "retained": True}
    empty = next(r for r in result["cases"] if r["name"] == "empty")
    assert empty["fallback"] == "no_added_memory"
    assert all(r["exposure"]["passed"] for r in result["cases"])
    assert set(result["duplicate_submit_rejected"]) == {"timeout", "withdrawn", "technical_failure"}
    assert result["real_model_runs"] == result["real_expert_sessions"] == 0


def test_compiler_rejects_extra_cache_even_without_marker(tmp_path):
    (tmp_path / "input.json").write_text(canonical(empty_input()))
    assert validate_compiler_directory(tmp_path, empty_input())["passed"]
    (tmp_path / "retrieval_cache.json").write_text('{"unapproved": "extra content"}')
    with pytest.raises(ValueError, match="unexpected file"):
        validate_compiler_directory(tmp_path, empty_input())


def test_compiler_rejects_changed_source_file(tmp_path):
    note = tmp_path / "note.md"
    note.write_text("source content")
    value = {**empty_input(), "source_files": [{"name": "note.md", "sha256": digest(note)}]}
    (tmp_path / "input.json").write_text(canonical(value))
    assert validate_compiler_directory(tmp_path, value)["passed"]
    note.write_text("changed content")
    with pytest.raises(ValueError, match="hash mismatch"):
        validate_compiler_directory(tmp_path, value)


def test_nested_report_does_not_bypass_operation_schema():
    value = {**empty_input(), "operations": [{"action": "read", "detail": {"joint_report": [[1, 1], [0, 1]]}}]}
    with pytest.raises(ValueError, match="operation"):
        compile_test_packet(value)


def test_actual_compiler_parameters_must_match_audited_file(tmp_path):
    (tmp_path / "input.json").write_text(canonical(empty_input()))
    modified = {**empty_input(), "operations": [{"action": "write", "detail": "unrecorded change"}]}
    with pytest.raises(ValueError, match="on-disk"):
        validate_compiler_directory(tmp_path, modified)

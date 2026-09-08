"""Release portability, provenance, and actual input-delivery checks."""
import hashlib
import json
from pathlib import Path
import pytest
from src.demo import deliver_packets, run_demo
from src.transfer_acceptance import BASE, load_manifest, office_executable
from src.transfer_evidence import digest, load_packet, validate_compiler_directory

ROOT = Path(__file__).resolve().parents[1]


def test_original_fixture_hashes_are_preserved():
    provenance = json.loads((ROOT / "docs/provenance.json").read_text())
    assert provenance["third_party_datasets_included"] is False
    for entry in provenance["fixtures"]:
        assert not Path(entry["path"]).is_absolute()
        assert hashlib.sha256((ROOT / entry["path"]).read_bytes()).hexdigest() == entry["sha256"]


def test_manifest_resolves_independently_of_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    manifest = load_manifest()
    assert len(manifest["cases"]) == 3
    for case in manifest["cases"]:
        assert Path(case["participant"]["workbook"]).is_relative_to(BASE)
        assert Path(case["participant"]["workbook"]).is_file()


def test_missing_configured_office_is_a_dependency_error(monkeypatch):
    monkeypatch.setenv("EKTP_SOFFICE", "/nonexistent/office-binary")
    with pytest.raises(RuntimeError, match="EKTP_SOFFICE"):
        office_executable()


def test_delivery_seals_source_and_keeps_target_references_out(tmp_path):
    output = tmp_path / "delivery"
    report = deliver_packets(output)
    assert len(report["recipient_bundles"]) == 6
    assert report["real_model_runs"] == report["real_expert_sessions"] == 0
    assert report["knowledge_affects_executor"] is False
    for arm, record in report["arms"].items():
        compiler = output / record["compiler_directory"]
        actual = json.loads((compiler / "input.json").read_text())
        assert validate_compiler_directory(compiler, actual)["passed"]
        assert {r["name"] for r in actual["source_files"]} == {"input.xlsx", "memo.md", "instructions.md"}
        packet = load_packet(output / record["packet_path"], record["packet"]["sha256"])
        assert all(op["action"] == "read" for op in packet["demonstration"])
        assert bool(packet["cards"]) == (arm != "G0")
    for row in report["recipient_bundles"]:
        inputs = output / row["directory"]
        assert {p.name for p in inputs.iterdir()} == {"input.xlsx", "memo.md", "instructions.md", "memory.json"}
        assert "input.xlsx" in (inputs / "instructions.md").read_text()
        assert row["exposure"]["passed"]
        assert "arm" not in load_packet(inputs / "memory.json", row["packet_sha256"])
    with pytest.raises(ValueError, match="fresh"):
        deliver_packets(output)


def test_source_hash_change_is_detected_after_delivery(tmp_path):
    report = deliver_packets(tmp_path / "delivery")
    compiler = tmp_path / "delivery" / report["arms"]["G0"]["compiler_directory"]
    value = json.loads((compiler / "input.json").read_text())
    (compiler / "memo.md").write_text("changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        validate_compiler_directory(compiler, value)


def test_packets_only_does_not_claim_workbook_acceptance(tmp_path):
    summary = run_demo(tmp_path / "demo", with_recalculation=False)
    assert summary["recalculation_status"] == "NOT_RUN"
    assert "fixture_states_checked" not in summary
    assert summary["recipient_bundles_checked"] == 6


def test_three_groups_share_identical_marginal_information():
    files = [ROOT / "examples/materials" / arm / "common_summary.json" for arm in ("G0", "G1", "G2")]
    assert len({digest(p) for p in files}) == 1

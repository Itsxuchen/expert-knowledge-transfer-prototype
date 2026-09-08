# Expert Knowledge Transfer Prototype

Experimental infrastructure for asking whether explicit expert conditions and exceptions
produce more transferable knowledge than automatic extraction from complete demonstrations,
under the same expert work-time budget.

**Current status: synthetic engineering prototype.** There are no expert observations,
LLM extraction results, or measured transfer benefits. The compiler is a deterministic
test double. The delivery demo checks files and packet exposure; it does not run an agent.

## Start here

* [A concrete boundary case](examples/workflow/participant/boundary_fixed_contract/instructions.md):
  a catalog-price change must not automatically change fixed-contract revenue.
* [G0/G1/G2 collection materials](examples/materials/README.md), with equal common
  information and explicitly synthetic joint judgments.
* [Study design and connection to model evaluation](docs/study_design.md).
* [Release evidence and remaining work](docs/evidence.md).

## What you can run

| Component | Implemented check | Evidence boundary |
|---|---|---|
| Workbook and management-note acceptance | Three cases, five core states each, three legal alternatives, three input-change probes | Synthetic arithmetic and specified fields; professional semantics are unvalidated |
| Knowledge packets | Source inventories, hashes, frozen payloads, role separation, six fresh recipient input bundles | Loading a packet does not establish useful knowledge or model use |
| Failure handling | Partial, empty, malformed, timeout, withdrawal and duplicate-submit cases | Scripted bookkeeping, not participant behavior |
| Randomized study | 72/48-donor allocation, paired ablations, missingness and resource rehearsals | Planned donor slots and synthetic outcomes, not recruited experts or empirical effects |

~~~mermaid
flowchart LR
    A[Source files and capture specimen] --> B[Sealed extractor inputs]
    B --> C[Deterministic test compiler]
    C --> D[Frozen knowledge packet]
    D --> E[Fresh target input bundle]
    E -. Future experiment .-> F[Recipient agent and independent assessment]
~~~

## Quick start

Python 3.11 or newer is required. The runtime uses the Python standard library.
Workbook acceptance additionally needs **LibreOffice**, because cached spreadsheet
values do not establish that formulas actually recalculate.

~~~bash
git clone https://github.com/jy01294776/expert-knowledge-transfer-prototype.git
cd expert-knowledge-transfer-prototype
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'

# No LibreOffice, model credentials, paid API, or third-party dataset required.
python -m src.demo --packets-only --output-dir artifacts/packet-demo
python -m pytest -q tests/test_transfer_evidence.py tests/test_transfer_design.py tests/test_release.py
~~~

Install LibreOffice separately (`brew install --cask libreoffice` on macOS, or
`sudo apt-get install libreoffice-calc` on Debian/Ubuntu). The runner discovers
`soffice`/`libreoffice` on PATH or the standard macOS application. Set
`EKTP_SOFFICE` if your executable is elsewhere.

~~~bash
# Actual recalculation of all published states and input perturbations.
python -m src.demo --output-dir artifacts/full-demo
python -m pytest -q

# Generate the complete 72/48-donor allocation and synthetic analysis tables.
python -m src.transfer_design --output-dir artifacts/design
~~~

Choose a fresh demo directory for each run. Generated logs and results are ignored
by Git. `--packets-only` reports workbook checks as `NOT_RUN`; missing LibreOffice
does not count as a passing full validation. Windows execution has not been verified.

## Research boundary

G0 in the future study is complete demonstrations plus a strong automatic extractor.
The present packet demo records only actual file reads and uses researcher-written
cards. It does not validate that strong baseline or compare collection policies.
G2 requires real, useful financial joint judgments before any formal experiment.

The three released cases and all their answers are public **development fixtures**.
Changing names, numbers, or layouts is not strong evidence of transfer. Future
formal targets must be independently designed and held out. Do not expose the whole
repository, evaluator references, or development answers to a recipient agent.
Path/hash/ZIP checks are bounded checks, not a semantic leakage proof or OS sandbox.

This work complements [reliable model-comparison research](https://github.com/jy01294776/apex-decision-resolution):
expert evidence can support current decisions, while a separate experiment can test
whether expert labor creates knowledge for future tasks. These are distinct estimands.
This is an independent research prototype, not an official Mercor or APEX project.

## Files and provenance

~~~text
src/          Acceptance, packet checks, demonstration runner and study design
tests/        Contracts for failure detection, isolation, allocation and analysis
examples/     Original synthetic XLSX/memo fixtures and collection materials
docs/         Study design, evidence boundaries and file hashes
artifacts/    Locally generated results; only the release summary is tracked
~~~

The published workbooks were authored using Artifact Tool and copied unchanged.
This release reproduces their acceptance checks from the included files; the original
environment-specific authoring and scripted repair toolchain is outside its scope.
It requires no Codex runtime, original research workspace, JudgmentBench download,
expert records, or private financial data. See [provenance](docs/provenance.json).

Code and researcher-authored synthetic fixtures are released under the [MIT license](LICENSE).
See [CITATION.cff](CITATION.cff) for software citation metadata. A software release
does not establish an empirical research contribution.

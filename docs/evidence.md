# Release evidence and scope

Release preparation: 2026-09-08. All results below concern a synthetic software prototype.

## Checks actually completed

| Check | Result |
|---|---|
| Release-specific automated suite | 69 tests passed on Python 3.12 |
| Full offline demo | Passed on Python 3.14 with LibreOffice |
| Fresh staged checkout and virtual environment | Full demo passed with no third-party Python runtime packages; existing LibreOffice supplied through PATH |
| Five required states across three cases | 15 classifications matched the declared acceptance contract |
| Legitimate formula and memo alternatives | 3 accepted |
| Input perturbation with actual formula recalculation | 3 matched independently specified arithmetic |
| Sealed extractor inputs and fresh recipient bundles | 3 group specimens and 6 target input bundles checked |
| Partial, empty and failure scenarios | 5 packet specimens, forbidden inputs, bounded malformed retries and terminal events checked |
| Randomization and analysis rehearsal | 72/48 planned donors; 1,392/912 planned executions; synthetic outcomes only |
| Original source files and fixtures | 64 input files retained their original SHA-256 hashes during release preparation |

The 69 tests are the published subsystem's tests, not the earlier mixed-workspace
95-test total. The published six input bundles are not six agent executions or six
successful repairs. The full demo never runs a recipient agent. See the
[machine-readable summary](../artifacts/validation_summary.json).

## Worked example

In the fixed-contract fixture, revenue remains USD 18,000 after catalog prices change.
The injected incorrect proportional rule produces USD 25,000 in both the workbook
and note. Independent arithmetic rejects it even though those two outputs agree.
A separate damaged-repair specimen changes a historical actual and is also rejected.
These are deliberately constructed cases, not measured model failure rates.

## What remains unvalidated

* Professional task realism, independent semantic assessment and acceptable alternative solutions beyond the specified contracts.
* Complete expert demonstrations and a strong common LLM extraction baseline.
* Real financial joint ratings, their usefulness and their reading/production cost.
* Actual expert work time, capture-policy effects and current-output opportunity cost.
* Agent use of the packet and frozen-knowledge transfer to independently held-out task families.
* General semantic leakage, untrusted agent containment, fresh-panel statistical guarantees and field deployment returns.

## Portable release scope

The included XLSX fixtures are unchanged copies of the original Artifact Tool outputs.
Python reads their XML and invokes LibreOffice on temporary copies for real recalculation.
Original environment-specific fixture authoring, scripted repair execution and the
private-workspace audit are not portable release commands. No third-party benchmark
data, participant identities, internal plans or paid-provider orchestration are included.

The default demo records actual source-file reads. G0 is therefore an incomplete
demonstration specimen, not a validated automatic-extraction baseline. G1/G2 cards
are researcher authored, and the G2 report is synthetic. No inference about an arm
advantage follows from these specimens.

The statistical module labels designed samples and simulated outcomes separately.
Its normal approximations, conditional sharp-null randomization tests and missingness
bounds have different interpretations. Human effects require a new experiment.

The repository includes an Ubuntu GitHub Actions workflow. Local checks do not by
themselves establish that a remote workflow has passed; consult the repository's
Actions result for the corresponding commit.

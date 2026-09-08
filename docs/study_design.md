# Prospective study design

**Status: draft research protocol. No participants, model trials, preregistration,
approved study budget, or affiliation with Mercor are claimed.**

## Question and comparison

Under equal expert work time, does explicitly recording conditions and exceptions
produce knowledge that transfers better than automatic extraction from complete demonstrations?

* G0: complete or repair source work; record operations, files and natural notes;
  then run a strong automatic extractor.
* G1: within the same work budget, also answer what determines an action, which
  similar case requires another action, and how to check correctness and preserved facts.
* G2: the G1 workflow plus genuinely new within-artifact joint judgments, only if
  real source ratings pass a non-redundancy and usability gate.

G1 minus G0 is the core comparison. The deterministic packet compiler in this
repository is only a test double for the future common extractor. It does not
establish the quality of any G0 baseline.

## Independent units and time

The planned full design has 72 formal experts and 9 development experts. Two skill
strata and six source batches form twelve blocks. Randomize six formal donor slots
in each block to two per arm, with the same four-source-task queue within block.
Each donor receives 20 minutes onboarding and 120 active work minutes. Reading,
repair, explanation and checking all count. Record pauses and technical waiting separately.

One donor produces one independent packet. The recipient model, tool budget,
extractor, packet format and processing cap must be frozen. Preserve unfinished work,
partial demonstrations, empty packets and technical failures. Empty packets use the
no-added-knowledge path. Withdrawal follows actual permission and is reported as missing.

## Transfer and outcomes

Before formal capture, freeze 24 target cases: eight concrete task families crossed
with applicable, structural-change and boundary-invalid conditions. Source and
target separation must go beyond new names or numbers. These formal tasks do not
exist in this repository: its three public cases are development fixtures only.

Each donor receives eight target cases and two executions per case. The full plan
has 1,152 main runs, 48 shared no-knowledge runs, and 192 matched boundary ablations.
The 48-donor G0/G1 fallback has 768 + 48 + 96 = 912 runs. Run counts are not
independent expert sample sizes. Ablation tests boundary availability conditional
on the collected packet, not the labor cost of never eliciting those boundaries.

The primary endpoint is independent full-artifact acceptance at a fixed recipient
budget. Average repeats within task, then tasks within donor. Analyze donor allocation
within the randomization blocks and retain the original denominators. Report harmful
reuse, critical omissions, unnecessary changes, timeouts, and qualified source outputs.
Two independent professional assessors review outputs; preserve disagreements and
arbitrate unresolved cases. Formal outcomes require professional semantic judgment,
which the numeric fixture validator does not supply.

## Information and measurement boundaries

Donors see source materials; recipients see only frozen permitted packets and new
task inputs. Raw G2 reports, group labels, hidden answers and target feedback stay out
of extractor/recipient inputs. Do not update memories with final-test failures.
Independent knowledge audit and outcome grading are separate from the knowledge author.

The code implements approximate mean-effect intervals, conditional sharp-null
randomization tests and missingness bounds. They answer different questions. No
guarantee is supplied for fresh expert panels, new task families, or a full APEX board.

## Resources, gates and negative results

The generated resource tables are planning scenarios, not quotes or approved funds.
Donor collection, report production, processing, knowledge auditing, outcome assessment,
coordination and compute require separate ledgers. Fixed donor time is not fixed total
platform cost. Current-output opportunity cost is part of the question.

With 24 donors per arm and assumed donor-endpoint SD 0.15 or 0.25, normal planning
half-widths are about 9.7 or 16.2 percentage points for the two simultaneous contrasts.
The two-arm single comparison is about 8.5 or 14.1 points. These are assumptions,
not validated power calculations or promises to detect small gains.

Weeks 1-8: professionally validate materials and assessment, run real extraction and
recipient preflights, measure pilot throughput, decide G2, freeze the protocol.
Weeks 9-12: independent donor collection and packet freeze. Weeks 13-18: recipient
execution and assessment. Weeks 19-24: adjudication, analysis, reproducibility and writing.
Pause formal collection if credible assessment, task isolation or required resources
remain unavailable. Drop G2 before randomization if its gate fails. A null, negative
or imprecise estimate remains a reportable result; do not manufacture success by adding seeds.

## Connection to evaluation measurement

The related [model-comparison research](https://github.com/jy01294776/apex-decision-resolution)
studies how expert evidence supports current decisions. This study asks whether
expert work also creates transferable knowledge. Audit findings can motivate
elicitation questions, but neither that connection nor existing public labels establish
transfer or human-time savings. The studies require distinct experiments and estimands.

## Related foundations

* [Agent Workflow Memory](https://arxiv.org/abs/2409.07429) and
  [ExpeL](https://arxiv.org/abs/2308.10144): automatic experience extraction is a
  necessary comparator; knowledge reuse alone is not a novelty claim.
* [CLUES](https://aclanthology.org/2022.acl-long.451/): human explanations provide
  relevant precedent. The proposed test freezes source knowledge before new targets.
* [Cost-Effective Quality Assurance in Crowd Labeling](https://doi.org/10.1287/isre.2016.0661):
  cost and information value motivate measuring the actual product of expert labor.

This is a bounded empirical hypothesis about collection policy, transfer boundaries
and opportunity cost. No publication, priority, or treatment-effect result is claimed.

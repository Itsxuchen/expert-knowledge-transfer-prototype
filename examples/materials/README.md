# Synthetic collection materials

All three groups share the [source task](../workflow/participant/source_budget_revision/instructions.md),
[workbook](../workflow/participant/source_budget_revision/input.xlsx), and
[management note](../workflow/participant/source_budget_revision/memo.md).
Common summaries have identical bytes. The matrices are constructed interface examples,
not financial expert judgments.

| Group | Instructions | Common summary | Additional material |
|---|---|---|---|
| G0 | [Demonstration](G0/instructions.md) | [Scores](G0/common_summary.json) | Natural notes and operations |
| G1 | [Explicit capture](G1/instructions.md) | [Scores](G1/common_summary.json) | [Card template](G1/blank_card.json) |
| G2 | [Information-guided capture](G2/instructions.md) | [Scores](G2/common_summary.json) | Same card and [synthetic joint report](G2/joint_report.json) |

The G2 report is reviewer/expert material only. It must not be copied into the
extractor or recipient input. Its marker exercises a concrete rejection check;
unmarked paraphrases and arbitrary semantic leakage are not ruled out by that check.

For two different binary matrices with the same marginal counts, run the
`test_marginals_do_not_identify_joint` test. This establishes information non-redundancy
in a constructed example, not useful real financial disagreement.

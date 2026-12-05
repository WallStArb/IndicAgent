# Non-Linear Interaction Combiner — Idea (Edge Source Thesis nonlinear_interaction_combiner)

Status: ARCHIVE STUB. The N1 nonlinear combiner is structurally inconclusive and must
not be cited as pass or fail: it ran against the pre-2026-12-03 counted-look corpus,
whose counts were reset on 2026-12-03 (ledger 2026-12-03b), and the CTF join-leak
finding below removed the tree's headline evidence.

Ideas worth keeping:

- A linear combiner cannot express conditional or interaction structure by
  construction; the right question is "is our combiner even capable of seeing the
  answer", not "are our features good enough".
- The one interaction axis the system models first-class (regime stratification) was
  tested exhaustively (todo 179, 234 cells) and showed nothing that survived OOS
  replication; the edge-source thesis T2 is falsified.
- The tree's headline 1h uplift was 90.6% driven by a CTF batch-join lookahead leak
  (todos 243/245), not genuine non-linear structure; a small real residual survives,
  about 15x smaller than published.
- The tree had no per-feature contribution cap (the linear ensemble caps at 20%),
  which leaves open whether an unconstrained gradient-boosted tree is the right model
  for interaction discovery at all, versus a regime-conditional linear approach under
  the same per-feature-cap discipline.

Full text as of commit aabb39d54.

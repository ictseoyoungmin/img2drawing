# v1.7.0 evaluation protocol

Proposed before candidate development · 2026-12-11 · [Design](V17_DRAWING_QUALITY_PLAN.md)

**Question.** Under equal conditions, does the candidate better preserve the intended
form, contact and material at the final page size? Judge finished work independently
from checking reproducibility. At design time all held-out runs and verdicts were **NOT_RUN**.
The [subsequent results](../../benchmarks/drawing_quality/STUDY_1_7_0_DEV0.md)
record the decision under the original budgets and rule below.

## 1. Separate the evidence sets

- **Visible controls.** Keep the 1,538-action session for playback and local inspection.
  The other project reference and all prior examples are familiar, so they are also
  ineligible as held-out subjects. If a private control is unavailable record the gap.
  Never download it from CI.
- **Open calibration.** Use the [mug and plant PNGs](../../dogfood/s03-quality-gates/simple-subjects/references)
  for handle gaps, leaf overlap and the reviewer packet. Do not read source vector paths.
  Supplement with a permitted, openly studied hand holding a cup and a folded cloth
  beside a metal object. Try corrections here before fixing candidate scope.
- **Unseen comparison.** A curator reserves four unrelated references, one per brief
  below. Exclude known works, variants and near-duplicates. Select for visible evidence
  at the target scale. Keep them isolated from the developers during tuning.
  Only the assigned worker and reviewers see the reference when their work begins.

Follow the input sealing and artifact checks in the
[earlier protocol](../../benchmarks/constructive_qa/protocol.py) and the matched
crop approach of the [material review](../../benchmarks/s07_worker_protocol/REVIEW_2026_11_27.md).
Use a versioned development harness for this study. Leave the older version pairs, medium policies and sampling assumptions in their
original campaigns. Historical
unrun cases keep their prior status.

## 2. Seal the four pairs

| ID | Brief and primary question | Evidence fixed before drawing | Profile and canvas | Max actions / minutes per arm |
| --- | --- | --- | --- | --- |
| A | Turned portrait in side light. Do the gaze, cheek turn and bright hair mass survive? | Eye and brow interval, cheek interior, two overlapping locks | Canonical pencil, 768 × 960 | 1,200 / 30 |
| B | Foreshortened hand holding a cup by its handle. Are contact, free space and joint direction credible? | Finger return, handle opening, cuff entry | Ink only, 1024 × 1024 | 1,200 / 30 |
| C | Fabric folded over a reflective object. Do the two materials separate under one light? | Fold origin, glint termination, shared boundary | Graphite and ink, 1024 × 1280 | 1,600 / 40 |
| D | A street or interior with a grounded subject. Does reduction preserve support and depth? | Near support, receding intervals, distant edge hierarchy | Ink only, 1280 × 960 | 1,800 / 45 |

Each row has two fresh attempts, one per arm. Initial upper bound across eight
attempts is **11,600 actions and 290 worker-minutes**. Review, installation and
post-freeze replay are additional. Count actions committed, including revisions
and discarded branches. Do not use final live mark count as budget consumption.
Start the clock when the packet opens, include reading, observation, drawing,
inspection, correction and finishing. If action counts cannot be audited, record
the limitation and block a budget-matched claim. Never claim equal token usage
when it is unmetered.

Use `RenderProfile.canonical(w, h)` for A with its native 4× supersample. For B–D
use `RenderProfile.mixed_media(w, h, supersample=2, screentones=False)` with
output scale 1, white paper, fixed orientation and the same declared registration.
Ink-only results contain only ink as final visible marks. C permits and requests
both graphite and ink. Keep identical layer permission, aspect treatment, finish
intent and medium policy within each pair. The default product profile is unchanged.

### Minimal records for the future harness

| Record | Required content |
| --- | --- |
| Private case | Stable case ID, authorized reference digest, prompt and goal, medium, profile and registration, primary question, critical relations, two or three crop rectangles and budget. Seal before either arm sees it. |
| Private assignment | Case digest, randomized worker order, independent randomized A/B display mapping, sealed key, isolated work roots, environment and model settings, wheel and matching skill hashes. |
| Frozen run | Assigned case and build, start/end, usage and stop reason, input and output digests, action count and cursor, inspections and changes, finish currency, known limits and replay request. |
| Blind review | Packet digest, reviewer ID, first whole-page read, each critical relation and its visible evidence, primary and overall choice, uncertainty, missed or newly introduced failures. Lock before decoding. |
| Verification | Cursor list, backend and fallback reason, pixel and GIF checks, elapsed times, result per check, any evidence gap, decoded decision and scope. |

Keep private manifests and artifacts out of Git. If results are published, include
only permission-cleared material, aggregate records and public synthetic fixtures.
No filenames, tool logs, crops, coordinates or image metadata that reveal the key
in a blind packet. Reject inconsistent case digests, stale evidence, repeated
assignments, changed crops, missing receipts or post-freeze edits.

## 3. Execute, review, decode

1. On the open cases, rehearse the complete packet and repeat one v1.6.0 attempt
   under the same conditions to expose worker variation. Freeze the budgets,
   candidate wheel, skill, model, effort, Python and dependency versions before
   opening test cases. Both arms use the same task wording, tools and hardware
   class. Assign distinct contexts. No prior drawing, session, evaluator notes,
   implementation details or cross-arm feedback. Report the isolation actually used.
2. Use public drawing operations. Freeze the latest work at completion or the
   first limit. Keep failed attempts and timeouts. Never substitute the best
   of several attempts. A handoff may audit or export the frozen result later.
   Post-budget work cannot repair the original attempt.
3. Two independent reviewers see the reference and randomized pages scaled to
   640 px on their longer side. Record the first read, then open the same native
   1× crops and the full-resolution pages. Withhold versions, build labels,
   timestamps, stroke counts, metrics and animation. Recheck the whole after
   detail review. Each reviewer states a visible reason for any preference.
4. For each reviewer collect a primary choice and an overall choice from
   **left, right, tie, uncertain**. Also record any critical defect for either
   drawing. Examples include altered gaze, invented anatomy, reversed front/back
   ownership, a lost required gap, an implausible support plane or a finish outside
   the brief. For a deliberate style choice, state whether it harms the brief.
   Lock both reviews before revealing the key.
5. Use the anonymous labels until review is complete. If one reviewer alone
   reports a critical defect, a third blinded reviewer checks that relation.
   Two matching judgments confirm or clear it. An unresolved defect or any
   uncertain choice leaves the case **inconclusive**. Otherwise, an arm wins
   when both primary votes favor it and neither overall vote favors its rival.
   All other combinations are ties. No points for extra strokes, larger files
   or closer grayscale values alone. Decode only after verdicts are locked.

**Proposed decision rule.** Require all four comparable pairs with valid evidence,
at least three candidate wins, no candidate loss and no confirmed critical defect
in any candidate. Also require all applicable mechanical checks below. Four ties,
two wins plus two ties, or a critical failure despite three wins cannot support the
quality claim. Three wins and one tie can. An inconclusive, missing or out-of-budget
pair blocks the decision. Keep the losses and route them back to the responsible
design choice. After exposure, use new unseen cases for a new confirmatory round.

This is a small, scoped release decision. Report results per subject and medium.
It cannot isolate runtime effects from skill changes or estimate a population win
rate. Use a fixed-input comparison on open cases to study a specific helper.
A separate engineering-only release would need a separately scoped decision.

## 4. Mechanical checks and release evidence

| Test family | Required result |
| --- | --- |
| Legacy comparison | Existing pencil examples and test fixtures retain their shape and results. Exercise one and four alternatives. Invalid sizes, unsupported edits and over-budget work fail before destination creation. |
| Guarded comparison | Compare a pencil edit, ink replacement and mixed batch from one base. Reject stale cursor, same-cursor branch, mismatched profile, changed nested action, missing observation, locked ancestor and invalid material. Check a changed reference, occupied directory and interrupted later candidate. Preserve the original session and unrelated files. |
| Acceptance | Verify action digest, prospective state and final pixel hash for the chosen candidate. Verify undo, redo, checkpoint reopen and fork. Check the no-change path, white paint over previous ink, exposed holes and graphite lift. No preview is valid finish evidence. |
| Projected relationships | Equal registered geometry, anisotropic mapping, direction reversal, translation, along-axis drift, +3/0/−3, invalid span and one hidden endpoint. Split contour comparisons at changes of owner. Document any unavailable measurement. |
| Profiles and packaging | Preserve the v11 goldens, optional materials and document contracts. Run full tests, installed wheel and standalone skill examples, instruction graph, documentation and package checks. Record Pillow 12.3 / NumPy 2.2.6 and Pillow 13.0 / NumPy 2.3.5 separately. |
| Performance | On the same host record cold and median of three warm comparisons for 1, 2 and 4 alternatives. Report peak memory, elapsed time, work bound and output count. Check both fallback and accelerated paths where eligible. No hidden increase to quotas or new full render per patch. |

### Reproduction independent of reviewer preference

- For the known private control, use the canonical PNGs at 710, 1,114 and 1,538
  and seven registered output crops. Compare pixels on the same environment.
  With the pinned encoder also verify the original 112-frame export using the
  explicit 704,533,760 working-pixel budget. Keep encoding and README edits separate.
- For each frozen drawing verify current finish, checkpoint reopen and canonical
  final PNG. Request `mode="frame_count"` with `K = min(24, final_cursor + 1)`.
  A blank or unfinished run cannot qualify. Use `estimate_timelapse` first,
  the same arguments for export and an explicit per-run work ceiling.
- At 24 samples the work bounds for A–D are 283,115,520, 100,663,296,
  125,829,120 and 117,964,800 pixels respectively. These are explicit audit
  allocations. The default export budget remains 20,000,000. Per-frame and GIF
  size limits also apply. Record actual distinct decoded frames separately.
- Verify ordered cursors including both endpoints, canonical `render_at` hashes,
  final manifest and declared GIF tolerances. Identical colors can coalesce during
  encoding. A palette-limited GIF is insufficient for exact PNG verification.
  Record any fallback and cost. Check the same history across installations
  when possible. Independently authored A/B drawings have no pixel equality target.

Use [current documentation checks](../../tools/verify_current_documentation.py),
[package boundary](../../tools/verify_package_boundary.py) and the existing
[CI workflow](../../../.github/workflows/ci.yml) as the implementation baseline.
Keep synthetic contract tests in CI and human or agent visual decisions outside it.

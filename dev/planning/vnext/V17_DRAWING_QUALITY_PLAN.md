# v1.7.0 drawing quality across subjects

Design proposal · 2026-12-11 · baseline [v1.6.0](../../../docs/releases/v1.6.0.md)
at `5879292` · [Current status](STATUS.md) · [Evaluation protocol](V17_DRAWING_EVALUATION.md)

## Decision to test

Can an agent correct a visible relationship, keep an intended light or dark shape
and make a material read at page size within the same drawing budget? Test that
question on unfamiliar subjects. Keep the default pencil path, high-contrast ink
and optional mixed work usable independently.

The proposed release adds **one comparison path** to an existing authoring function.
Most of the drawing work belongs in the observation and correction guidance. A second
measurement for narrow gaps starts as a development experiment. Neither change
requires new paint, new checkpoint data or a mandatory sequence of drawing steps.

## What the baseline actually showed

The [v1.6.0 study](V16_DRAWING_REVIEW.md) is a useful control. Its successive
checkpoints belong to one drawing, so its refinement cannot establish transfer.
A read-only check used the published wheel on Python 3.12, Pillow 13.0 and NumPy 2.3.5.

| Evidence | Design consequence |
| --- | --- |
| A prepared one-pixel translation of a current ink accent previews through `preview_element_edits`. The same receipt passed to `inspect_tonal_proposals` raises `ValueError` for unsupported edit fields. | Let a prepared edit enter the same bounded comparison as a pencil edit. Preserve the original receipt. |
| Six manually selected regions, four small windows each, at cursors 710, 1,114 and 1,538. An interior cheek stayed open while the lower eyelid darkened. A bright hair edge also accumulated dark contour ink. | Review the support of each measurement. A box straddling a line can measure line placement more than the plane. A white cheek can be intentional. |
| A synthetic directed axis and three visible pairs with transverse offsets +3, 0 and −3 px yield widths 3, 0 and 3 px in `cross_section`. | Unsigned width is correct for thickness. Where side order matters, check it separately. |
| Control checkpoint bytes, drawing state, 1,538 actions, 43 observations, nine inspections and current finish survived these probes. | Preserve the read-only boundary. No quality score or extra event in a drawing session. |

Keep the upload, exact placements, coordinates, session, crops and evaluation key
private. The README animation is presentation media. A subsequent wordmark edit
on main makes it unsuitable as a canonical fixture.

## Delivery order

These are engineering dependencies. An artist can enter or leave any review route as needed.

| Order | Priority | Deliverable and owner in the repository | Exit evidence |
| --- | --- | --- | --- |
| S01 | P0 | Freeze the comparison brief and inputs under `dev/benchmarks`. Pin the v1.6.0 wheel and matching skill. | A public calibration run demonstrates isolation, masking, budget accounting and missing-evidence handling. No held-out image has been used for tuning. |
| S02 | P0 | Correct structure before tone through existing observation, figure and environment leaves. Exercise signed separation privately or in a synthetic dev probe. | A contact reversal, a true zero, a hidden landmark and a depth-order error take distinct review paths. |
| S03 | P0 | Extend `authoring/tonal_preview.py` to accept guarded element proposals. Reuse `authoring/element_edits.py` and `inspection/tonal_patches.py`. | The same comparison can include a legacy stroke edit and an ink or mixed receipt. No mutation. Selected edits reproduce preview pixels. |
| S04 | P0 | Integrate the material decisions below in the existing skill leaves and add a runnable public example. | On open calibration subjects the agent can keep a reserve, repair a contact and distinguish a textile fold from a hard glint at the same display scale. |
| S05 | P0 | Freeze the candidate and run the [matched evaluation](V17_DRAWING_EVALUATION.md) with a separate replay audit. | Publish scoped results, costs, losses and limitations. Missing, inconclusive or adverse results remain visible. |
| S06 | Conditional | Review the release decision against the evidence. | Only a separate promotion selects package versions, immutable contracts, notes and a manifest. |

## How the drawing decisions change

For one high-impact mismatch, identify its owner, two nearby anchors and what
must stay unchanged. Inspect at page size, then at the relevant crop. A candidate
may replace or remove marks. Retain the original if neither alternative improves
the whole. Reopen the parent form after repeated failed local repair.

| Visible failure | First check | Smallest useful correction and disproof |
| --- | --- | --- |
| Fingers merge with a face or held object | Identify the visible joint turns, foreground boundary, entry and exit. Compare directed finger axes, widths at two observed sections, and actual gaps. | Reposition the responsible segment or shorten a returning edge. Recheck the negative space at page size. Reject a clearer contour if it changes which surface is in front. Never complete a hidden digit for the test. |
| A foreshortened limb reads as two parallel tubes | Check the near and far widths, terminal tilt, joint offset and compression against the projected reference. | Correct the larger mass or axis first. Keep observed asymmetry and occlusion. A longer anatomically familiar limb can be wrong in projection. |
| Facial planes flatten or the expression changes | Lock gaze, lid tilt, mouth interval and chin turn. Select interior light, turning plane and shadow separately from lashes and contour. | Compare an open reserve against a shortened edge or a few tapered marks. With graphite permitted, compare a controlled soft deposit. Reject a new cheek or nose line that changes identity or adds unsupported shadow. |
| Hair becomes parallel scratches | Find the part, overlapping lock groups, bright envelope and deepest turning edge. Trace ownership visually across interruptions. | Use a shaped underside or cut back an existing mass with a placed light. Omit strand detail when it breaks the bright family on reduction. Preserve distinct silhouette turns. |
| Cloth and metal look equally glossy | Identify fold origin, compression, reflected light and the plane where a glint ends. Compare light continuity and edge sharpness on either side of the junction. | Break or taper the cloth ridge around compression. Terminate the harder glint at the observed bevel. Check the original in case the fabric itself is reflective. |
| A simplified background stops supporting the figure | Compare two visible directions on the same plane, two separation measurements, horizon evidence when present and the nearest grounding contact. | Repair the support or converging intervals before texture. Keep near/far line hierarchy on reduction. Avoid fitting a vanishing point to near-parallel fragments. |

Keep one short example and its disproof in the owning leaf. Use
[measurement boundaries](../../../skills/img2drawing/references/observation/measuring-boundaries.md),
[hands](../../../skills/img2drawing/references/figure/hands-and-grip.md),
[facial values](../../../skills/img2drawing/references/figure/facial-values.md),
[hair](../../../skills/img2drawing/references/figure/head-face-hair.md),
[folds](../../../skills/img2drawing/references/figure/clothing-folds.md) and
[grounding](../../../skills/img2drawing/references/environment/ground-and-context.md).
Keep shared rules in [value and edge](../../../skills/img2drawing/references/description/value-edge-and-graphite.md)
and the calling example in the public API guide. Avoid enlarging the root router or
repeating this planning table in every leaf.

### Control middle values without changing the requested medium

- **Ink only.** Keep separated paper, turning marks and connected dark masses.
  A middle value can come from deliberate spacing and taper of individual marks.
  Use `sample_pressure_curve` and `sample_ink_shape` for explicit edges. White ink
  covers paint. A hole reveals what was underneath. Ink pressure controls width.
- **Graphite.** Use contact width, grade, pressure and deposition. Check a soft
  turn in an interior chain with the same blank paper. Compare the grown edge
  and any lost highlight before accepting a darker pass.
- **Explicit mixed intent.** Keep both materials in the persisted profile and
  document order. A graphite lift affects eligible graphite. Preserve protected
  ink and layer locks. Record canonical fallback costs separately.
- Keep screentones off in the proposed high-contrast comparisons. Never introduce
  gray paint, screens or a new style silently. Do not tune towards a photographic
  histogram or generate paths from pixel statistics.

### One bounded comparison interface

Extend [`inspect_tonal_proposals`](../../../skills/img2drawing/src/img2drawing/authoring/tonal_preview.py).
Keep its positional parameters, required keywords and defaults. The following call is
a **proposed** example for a referenced mixed session containing graphite and ink.
The caller has already authored the two edits, observed the region and selected
the patches. This call does not run as written on v1.6.0.

```python
from img2drawing.authoring import inspect_tonal_proposals, prepare_element_edits

cut = prepare_element_edits(session, explicit_actions)
report = inspect_tonal_proposals(
    session,
    {"soften": {"edits": (stroke_edit,)}, "shorten": cut},
    {"turn": matched_patches}, fresh_output_directory,
    reason="Keep the lit ridge separate from the fold", observation_id=oid,
)
```

1. Each named alternative is either a legacy mapping with the existing
   `edits`, `retire_ids`, `additions`, `erasures` keys or one existing
   `ElementEditProposal`. Keep legacy-only calls, field names, receipts and
   exceptions compatible. Reject raw action lists, unknown fields and hybrid
   wrappers. No implicit conversion from an image or inferred boundary.
2. Validate the referenced subject, base cursor, state and profile once under
   the session lock. For each receipt, reuse the guarded path, including action
   digest, observation ownership, ordering, material, inherited locks and
   geometry budgets. The invocation observation explains the comparison.
   Every prepared action keeps its own recorded observation and ID. Never
   rewrite it to match the invocation. Validate both sources of provenance.
3. Reuse the existing bounds of 1–4 named alternatives, 1–8 common chains,
   2–64 distinct labeled patches per chain and up to eight area plans. Each
   prepared batch keeps the 1–256 typed-action limit. Preflight the work
   before producing files. Retain the 100,000,000 default pixel-work limit.
   With `N` alternatives the bound is `(N+2) × W × H × (scale × supersample)²`.
   At 1195 × 1316, scale 1, 2× and two candidates this is 25,161,920.
4. Render each alternative **from the same base** through `preview_stroke_edits`
   or `preview_element_edits`. Compare identical patches against the same
   reference, paper, baseline, deadband and output scale. Keep area deltas
   descriptive of the final pixels. A positive lightening is not evidence
   that an eraser ran. Subject and canvas boxes may differ.
5. Return the existing baseline, chain, area and preview records with their
   original digests. Keep `artistic_verdict="NOT_EVALUATED"`. Do not sort by
   score or auto-apply. Reject a stale or tampered candidate as a whole-call
   failure. Never replace an existing directory. For the new path, stage fresh
   outputs privately, clean up only owned partials on failure and ensure
   reported PNG and manifest paths still resolve after publication.
6. To accept, explicitly apply the original guarded proposal with
   `apply_element_edits` or the existing guarded stroke call. Changed state
   requires re-preparation. A fresh canonical render must match the selected
   preview pixels in the same environment. Inspect the whole page again before
   resolving a residual or finishing. An already current finish must survive a
   rejected preview and become stale after an actual edit.

### Signed separation experiment

Keep `cross_section` unchanged. First exercise the following on explicit
`LandmarkSet` inputs in development. Continue using `compare_ratios`,
`compare_axes(directed=True)`, `compare_negative_space`, `compare_contours`
and `occlusion_relation` where they already answer the question.

Map subject endpoints into canvas space with the supplied `Registration` before
computing directions. For each view take the same ordered axis labels A→B and
boundary pair P→Q. In screen coordinates, let `t = unit(B−A)`, `n = (−t.y,t.x)`
and `d = Q−P`. Report `dot(d,n)`, `dot(d,t)`, drawing minus reference deltas
in pixels, the directed axis change and the transverse delta divided by an
explicit nonzero mapped reference span. A movement along the axis deserves a
separate read. A negative sign alone says nothing about physical contact.

Allow distinct pair labels at the same visible point. Reject identical labels
within a pair, zero axes, invalid spans, unobserved endpoints, incompatible
registrations and mapped points outside the canvas. Leave genuinely occluded
evidence unmeasured. Preserve the axis direction and boundary owner across views.
Do not silently flip signs to manufacture correspondence.

Consider a public `observation.compare_projected_gap` only after two unrelated
open calibration subjects show that this changes a correction decision beyond
existing tools. Decide before the held-out freeze. Otherwise retain the dev
probe only. Defer an oriented tone strip until manually placed `TonalPatch`
chains repeatedly mix neighboring planes, even after reselecting clean windows.

## Boundaries

No new renderer, default profile, style, compulsory checkpoint field or root
export. Retain canonical renderer 11, mixed v1/v2/v3, the existing layer contract,
explicit marks, one action history and [visual authority](CONTRACT.md).
No tracing, automatic hatching, pose normalization, image scoring service, PSD,
masks, extra blend modes or checkpoint rewrite in this scope. Log slow full-page
edits and resume separately. A performance redesign needs its own evidence.

If the experiment fails, remove the optional path before promotion and retain the
measured limitations. Existing accepted marks remain normal v1.6-compatible
actions. An implementation branch can later declare a development target and
freeze. This proposal leaves v1.6.0 as the current package and published release.

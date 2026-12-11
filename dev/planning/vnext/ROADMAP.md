# img2drawing roadmap

Updated: 2026-12-12
Workflow: Bottleneck · one highest-impact open problem at a time

The [v1.7.0 drawing quality plan](V17_DRAWING_QUALITY_PLAN.md) and the
[held-out protocol](V17_DRAWING_EVALUATION.md) led to a
[matched study](../../benchmarks/drawing_quality/STUDY_1_7_0_DEV0.md).
A [second study](../../benchmarks/drawing_quality/ROUND_2.md) also missed the
threshold. The [third study](../../benchmarks/drawing_quality/ROUND_3.md)
passed the scoped drawing and reproducibility checks. The v1.7.0 manifest
selects these changes for publication after main CI. Preserve the evidence that the portrait tied, including
the tradeoff between cheek modelling and light hair. If the drawing guidance
or renderer changes again, use fresh subjects for any new confirmatory claim.
See [STATUS.md](STATUS.md) for progress.

The [v1.6.0 drawing review](V16_DRAWING_REVIEW.md) release is published.
It covers local inspection, large edits, expressive curves, explicit ink shapes and
geometry review. Existing renderer identities, profiles and pixel evidence are preserved.

The v1.5.1 maintenance release is published. It addresses persistence, layer editing,
render budgets and verified export while preserving the v11 default.
[Patch scope](../../../docs/releases/v1.5.1.md) · [Publication status](STATUS.md).

Previous release: published v1.5.0 optional layered editing and exchange.
S01–S07 are complete with measured exchange/artwork limits and actual tag/asset observation.
The [bounded design and S01–S07 acceptance criteria](V15_LAYERED_EDITING_PLAN.md) preserve the
simple drawing path and add optional native editing and exchange. `STATUS.md` records current
progress and the separate published-release authority; earlier release-cycle decisions below
remain historical.

The v1.1.1 maintenance baseline and all prior release tags/freezes remain immutable. v1.2.0 promotes portrait guidance, geometry reshape and memory-bounded GIF recovery without renderer v11 changes. M03/v1.2.1 selects the bounded markmaking override/provenance and tonal-area QA maintenance release. The maintainer deferred unresolved visual quality to v1.3.0.

## Authority and precedence

`STATUS.md` is the canonical **point-in-time current-state authority** for mutable development. This roadmap owns sequencing, dependencies, rationale, and closure criteria; it does not create a second current-state truth.

If a state label in this file and `STATUS.md` diverge, treat the divergence as a documentation defect and update both in the same bounded authority slice. Historical release tags/freezes/manifests remain authoritative for their immutable release facts regardless of mutable planning state.

Instruction-graph attention cleanup is sequenced separately in `INSTRUCTION_GRAPH_ATTENTION_ARCHITECTURE_PLAN.md`. That plan may change graph organization only within its declared slices; the v1.1.0 mechanical gate S07 closed after user acceptance of S03.

## Closed foundation

- v1.0.0 established the first stable stage-free Agent Skill/runtime surface.
- v1.0.1 added general authoring ergonomics.
- v1.0.2 promoted the exact local-first timelapse backend.
- post-v1.0.2 cleanup physically retired the R23 runtime/legacy cluster.
- renderer v10 closed seed/parity and broad authored-value issues.
- G01 closed gesture/runtime/instruction integration gaps.
- G02 closed the broad-pencil square-terminal / weak-graphite failure class with the renderer family now published as `pillow-pencil-contact-v11 / 1`.
- G03–G06 integrated, froze, verified, and published `v1.0.3 / A14`.
- S01 closed the v11 quality-control taxonomy, reversible evidence-gate design, and no-v12 renderer-family policy.
- S02 integrated the instruction execution gates. S03.1 later caused one bounded reference-authority reopen; that implementation patch is merged, while the user accepted the S03 release gate without completed new behavioral proof.
- instruction-graph cleanup Slice A synchronized planning authority and added CI enforcement so `STATUS.md` is the one point-in-time mutable-state source.
- instruction-graph cleanup Slice B reduced `SKILL.md` to a true router and made the central visual-quality gate a direct conditional route from the root.
- instruction-graph cleanup Slice C reduced `references/INDEX.md` to a direct map with one `open when` / `owns` row per deployable leaf.
- instruction-graph cleanup Slice D restored canonical leaf ownership: reference authority owns anti-normalization, observation/gates/residual/completion own their distinct decisions, gesture completion stays in its mode leaf, and runtime provenance/finish mechanics live in the public API leaf.
- instruction-graph cleanup Slice E added structural CI for root/INDEX attention budgets, root fan-out, internal route integrity, canonical-owner reachability, and deployable/control-plane separation without changing drawing semantics.
- R1 (1.1.0.dev0) restructured the runtime without changing pixels: `img2drawing.vnext` became `img2drawing.session` + `img2drawing.authoring`; the nine generation-layered renderer modules and four runtime monkey-patches became one `img2drawing.render` package with identity `img2drawing-pencil / 11`; the legacy v9 timelapse/replay path and `provenance` package were replaced by one `img2drawing.timelapse` export behind `DrawingSession.export_timelapse()`. A committed v11 golden (direct renders plus session final/cursor/inspect/fast and canonical timelapse) is pixel-identical before and after.

## Current sequence

```text
G01 gesture behavior validation                         CLOSED
G02 broad-pencil material/terminal hardening            CLOSED
G03 integrate validated rc3 into main                   CLOSED
G04 stable-promotion decision                           CLOSED → v1.0.3
G05 stable freeze + wheel verification                  CLOSED
G06 explicit publish manifest + publish                 CLOSED
S01 v11 quality-control failure taxonomy + design       CLOSED
S02 instruction graph execution-gate patch              CLOSED
S03 fresh-worker visual dogfood                         PASS / USER_ACCEPTED · no class-level PASS claimed
S04 classify remaining geometry vs material residuals   CLOSED / NO RENDERER CHANGE · current evidence incomplete
R1 1.1 structural refactor (session/authoring/render/timelapse)  CLOSED · pixel-identical v11 golden
S05 contract-digest / replay-boundary migration         CLOSED by R1 · digest persisted in RenderProfile v2
S06 current-v11 renderer correction if proven           SKIPPED · no defect selected
S07 mechanical release validation                       CLOSED · main CI 36327459040 passed
S08 choose next package version / release candidate     CLOSED → v1.1.0 published
M01 public-contract / release-hygiene maintenance        CLOSED → v1.1.1 published
M02 portrait/reshape/replay recovery                      CLOSED → v1.2.0 promotion
M03 markmaking override/provenance and tonal QA            CLOSED (bounded scope) → v1.2.1 promotion
V13-S00 comparison baseline and evaluation protocol       CLOSED / USER_ACCEPTED · independent baseline NOT_RUN
V13-S01–S06 native toolkits / cleanup                     CLOSED (feature scope; no visual PASS)
V13-S07 independent comparison                            CLOSED / USER_ACCEPTED · independent runs NOT_RUN
V13-S08 release validation                                CLOSED · v1.3.0 main CI + publish SUCCESS
M04 v1.3.1 release maintenance and branch consolidation   CLOSED · published maintenance release
V14-S01–S07 multi-medium drawing                           See STATUS.md for measured release closure and review limits
V15-S01–S05 optional layers, mixed edits and exchange       CLOSED · PR #124 integration and CI
V15-S06 practical manga and external-editor validation     CLOSED · native/replay exact, Krita limits measured
V15-S07 stable metadata, final CI and publication           CLOSED · main CI/publisher SUCCESS, tag and four assets
```

**No renderer v12 is authorized by this roadmap.** The abandoned PR #48 demonstrated why treating renderer generations as a patch counter would accumulate v12/v13/... without closing the actual drawing-quality bottleneck.

## Instruction-graph attention cleanup — maintenance sequence

This cleanup was bounded maintenance around the S03 bottleneck. It is now closed and does not add a new product-quality target.

```text
Slice A authority synchronization                         CLOSED
Slice B SKILL.md router reduction + direct quality gate   CLOSED
Slice C INDEX.md map-only reduction                       CLOSED
Slice D leaf ownership / runtime-boundary cleanup         CLOSED
Slice E attention-architecture QA + structural CI         CLOSED
S07 mechanical release validation                       CLOSED
```

The instruction graph A–E and S07/S08/M01 scopes remain CLOSED. M03 maintenance closes the runtime/QA implementation scope; its unresolved artistic failure is not a renderer-v12 authorization.

## S01 — v11 quality-control redesign — CLOSED

Authority: `V11_QUALITY_CONTROL_REDESIGN.md`.

The observed failure classes were frozen around one higher-level cause: the skill contained many correct principles but did not require enough evidence before a worker accepted symbolic, generic, cluttered, or weakly retired drawing decisions.

The accepted decision-closure model is:

```text
visible authority
→ neighboring anchors
→ physical/semantic owner
→ geometry claim
→ mark-language choice
→ fresh render
→ anti-symbol / hierarchy / retirement audit
→ whole-subject recheck
→ accept, revise, or reopen
```

Renderer-family identity is also separated conceptually from exact historical pixel identity so quality corrections do not require a new renderer number.

## S02 — instruction execution gates — CLOSED AFTER BOUNDED REOPEN

The skill contains one central `review/visual-quality-gates.md` leaf and concentrated edits to existing owners rather than a new rigid stage pipeline.

Originally closed behavior included:

- line ownership continuity;
- evidence/anchor packets before descriptive acceptance;
- near/mid/far propagation for strong perspective;
- hair mass → clump → accent ordering;
- rejection of rail/tube limb completion;
- prop/body contact solved as one relation;
- ownerless context/perspective decoration rejected;
- explicit KEEP/SOFTEN/RETIRE construction audit;
- “busier but not more specific” escalation;
- top remaining residual ranking before finish;
- terminal/markmaking semantics kept downstream of justified geometry.

S03.1 exposed one missing execution rule: workers could still let anatomical plausibility or a remembered canonical identity silently overrule readable reference evidence. That caused a bounded reopen adding reference-fidelity / anti-normalization enforcement without introducing a stage pipeline or renderer change.

That implementation patch is now merged, so **S02 implementation is CLOSED again**. Its effectiveness is not considered behaviorally proven by the unfinished still-life campaign. The user accepted that limit for the release gate; it remains a later visual-proof question.

CI run `34761722278` remains the original S02 closure record; the bounded reopen has its own later CI evidence.

## S03 — fresh-worker visual dogfood — PASS / USER_ACCEPTED

Fresh workers must receive the updated skill, reference, and normal public runtime surface without privileged access to prior solution strokes or evaluator hints.

Required visual classes:

1. apple still life — NOT_RUN;
2. ceramic mug still life — NOT_RUN;
3. closed umbrella still life — NOT_RUN;
4. potted plant still life — NOT_RUN. The gate is accepted by the user; no class-level PASS is claimed.

Each run must produce reviewable provenance:

- complete canonical `session.json`;
- final PNG;
- action-0→latest GIF, normally `every_n=4`;
- reference/final comparison evidence;
- top remaining residual ledger;
- KEEP/SOFTEN/RETIRE summary.

The four fixed still-life references in `../../dogfood/s03-quality-gates/SIMPLE_SUBJECT_CAMPAIGN.md` define current targets, not answer templates. They are original SVG sources rendered to PNG after image_gen usage limits blocked new raster generation. All drawing output uses the current public runtime. Ordinary evidence closure still requires four class-level PASS verdicts. The current release uses the explicit acceptance record in `../../dogfood/s03-quality-gates/USER_ACCEPTANCE_2026-09-27.md`.

## S04 — residual ownership decision — CLOSED / NO RENDERER CHANGE

The old Gojo batch and 2026-09-25 figure pilot remain historical evidence. No new material defect is selected from the unfinished still-life campaign. Historical classification remains intact.

Historical Gojo decision:

```text
reference/identity substitution        → instruction / subject-specific geometry
visible hand anatomy normalization     → observation / projection / authored geometry
symbolic geometry + scaffold survival  → anti-symbol / completion / retirement
renderer-owned blocking defect         → none proven
```

For every later S03 blocking or repeated residual, continue to classify before renderer work:

```text
wrong path / proportion / ownership / overlap / contact
→ geometry / instruction owner

correct geometry but wrong weight / taper / terminal / grain / deposition
→ material / runtime candidate
```

A renderer candidate must have both real-drawing evidence and a minimal controlled reproduction with authored geometry frozen.

For this release scope, S04 closes with no renderer correction selected under the user-accepted dogfood decision. This does not prove an absence of defects; future class-level evidence can reopen S04. The historical Gojo batch does not authorize S06.

## S05 — contract-digest replay boundary — CLOSED by R1

Before intentional current-v11 pixel divergence, persisted render identity must be able to bind:

```text
renderer_id              stable family
renderer_version         protocol/schema compatibility
renderer_contract_digest exact pixel-behavior identity
```

Replay policy:

- matching family/version/digest → exact replay eligible;
- same family/version with digest mismatch → no silent exact replay claim;
- legacy no-digest history remains loadable under an explicitly non-exact current-source policy;
- published v1.0.3 wheel/tag/freeze remains exact authority for its original v11 contract;
- migration to the current contract is recorded as migration, not historical exact replay.

This slice is required before S06 changes current-v11 pixels.

Implemented in R1: `RenderProfile` (schema `img2drawing.render_profile.v2`) persists
`renderer_contract_digest`; a foreign digest or an unknown identity raises
`UnsupportedRendererError` pointing to the producing release. The published v1.0.3 identity
`pillow-pencil-contact-v11 / 1` is accepted as the current contract because the v11 golden proves
pixel identity. Deviation from the original policy, by maintainer decision: pre-v11 (`v9`/`v10`)
profiles and retired region-fill histories are **not** loaded under a non-exact current-source
policy; they fail closed and must be replayed with `img2drawing==1.0.3`. Profile-less checkpoints
still resume and render only after an explicit `migrate_render_profile()`.

## S06 — current v11 correction — CONDITIONAL

Only defects proven renderer-owned in S04 receive a renderer slice. Each distinct material defect becomes one independent S06.n bottleneck.

Rules:

- keep renderer family `img2drawing-pencil / 11` (the v1.0.3 `pillow-pencil-contact-v11 / 1` contract);
- do not move authored points for material-only fixes;
- do not reseed unrelated stroke body for a local terminal change;
- change only the demonstrated material cause;
- prove locality with controlled reproduction and real dogfood;
- change the contract digest whenever exact pixel behavior changes.

If S04 finds no renderer-owned blocking defect, S06 is skipped.

## S07 — mechanical release validation — CLOSED

The user acceptance record covers the visual dogfood decision for this release. Verify the remaining mechanical contract:

- canonical/fast exactness for the current contract;
- historical v1.0.3 freeze integrity;
- package/install/runtime CI;
- end-to-end timelapse provenance.

S07 closed after main CI run `36327459040` passed the active mechanical checks, package-install check, current replay contract, and historical freeze integrity. The visual claim remains limited by the user acceptance record.

## S08 — version/release decision — CLOSED

After S07 passed, v1.1.0 was selected for the structural compatibility release. The additive freeze is `dev/release/vnext/CONTRACT_FREEZE_V1_1_0.json`; the release was published from `dev/release/publish/v1.1.0.json` after main CI `36328874580` and publish workflow `36329064232` passed. The v1.0.3 evidence remains immutable.

## M01 — public-contract / release-hygiene maintenance — CLOSED

Post-v1.1.0 source review found no renderer-quality blocker, but it did find public-contract and
release-control drift: plugin versions lagged the package, correction provenance was looser than
the documented contract, runtime capability naming mixed authoring with output operations, current
release verification encoded the v1.0.3→v1.1.0 transition, and active CI still carried retired
v1.0.3 branch-only artifact steps.

M01 closes those issues in v1.1.1 without changing `img2drawing-pencil / 11` pixels, persisted
drawing schemas, or the package-root API. The mixed
`supported_authoring_operations` runtime attribute remains as a compatibility alias while the
canonical discovery surface uses `authoring_operations`, `output_operations`, and
`supported_operations`.

## Historical v1.0.3 authority

The released renderer boundary remains historically true for the published package:

```text
v1.0.3 stable / A14
new sessions in that package → pillow-pencil-contact-v11 / 1
explicit v10/1 → rc1/rc2 replay
explicit v9/1  → v1.0.2 replay
```

This historical statement does not require future current source to keep incrementing renderer generations.

## Authority

- **current point-in-time mutable state: `STATUS.md`**;
- product sequencing, dependencies, and closure criteria: this file, `ROADMAP.md`;
- instruction-graph attention cleanup slices A–E: `INSTRUCTION_GRAPH_ATTENTION_ARCHITECTURE_PLAN.md`;
- v11 execution plan: `V11_QUALITY_CONTROL_SLICE_PLAN.md`;
- redesign rationale: `V11_QUALITY_CONTROL_REDESIGN.md`;
- S03 harness + ledgers: `../../dogfood/s03-quality-gates/README.md`;
- S04 residual classification: `../../dogfood/s04-residual-ownership/README.md`;
- selected release: `../../release/publish/v1.5.0.json` and `../../../docs/releases/v1.5.0.md`; S01–S07 complete, main CI and actual publication observed;
- observed published stable: [GitHub Release `v1.5.0`](https://github.com/ictseoyoungmin/img2drawing/releases/tag/v1.5.0), tag at `94770798cee2838d4378fe9eb77f96f18085fa72` and four uploaded assets;
- previous published stable: v1.4.0, v1.3.1, v1.3.0 and earlier releases, unchanged manifests and freezes;
- historical structural release: Git tag / GitHub Release `v1.1.0` + `../../release/publish/v1.1.0.json`;
- historical published stable: Git tag / GitHub Release `v1.0.3` + `../../../docs/releases/v1.0.3.md`;
- G01 behavioral evidence: `../../dogfood/g01-gesture-rc2/README.md`;
- G02 visual/material evidence: `../../dogfood/g02-broad-pencil-v11/README.md`;
- v1.0.3 stable freeze: `../../release/vnext/CONTRACT_FREEZE_V1_0_3.json`;
- exact v1.0.3 stable candidate: `../../release/vnext/V1_0_3_STABLE_PROMOTION.json`;
- immutable v1.0.2 snapshot: `../../release/vnext/CONTRACT_FREEZE.json`.

## M02 — v1.2.0 authoring and GIF fidelity recovery — CLOSED

PR #75 delivers portrait identity-oriented dual-scale comparisons, geometry-only `reshape_stroke` preserving edited material and residual action identity, and bounded-frame GIF palette recovery. The renderer v11 and persisted schema contract do not change. 264 active and 44 package-boundary tests passed on the implementation commit, with PR-head CI green; independent portrait and long-frame peak RSS remain NOT_RUN.

## M03 — v1.2.1 broad markmaking and tonal area — CLOSED (bounded maintenance scope)

The author-reported 511-action drawing included 125 `broad-graphite` marks (58 hair values); widths up to 32 for hair and 82 for clothing. Partial `tool_overrides` passed alongside resolver kwargs may discard `hardness` and `grain` while the stored markmaking provenance claims the original material. This is an authored-action/runtime API defect first, not proof of a graphite renderer material defect.

Required gates: (1) merge intentional partial overrides into resolved material with explicit precedence and reject ambiguous conflicting channels; (2) replay provenance must match effective executed `ToolState` with regression tests; (3) observed tonal area boundaries, direction, layering, reserved highlights and density must precede use of broad strokes; (4) compare controlled swatches and fresh drawing results, preserve action history and end-to-end GIF. Do not replace the stroke architecture with unaudited raster fills, or invent universal hard width caps. This work must not silently modify the v1.2.0 published contract.

Implementation gates (1)–(3) and controlled QA in (4) are verified. PR #77 measured synthetic 2048×2048/511-action replay; PR #78 verified actual-session diagnostics, including five additional tests. The maintainer approved promotion of the bounded maintenance/QA scope on 2026-11-26; this is not an independent visual-quality pass. Real portrait exploration found striped dark masses, excessive highlight coverage and likeness errors. Independent fresh-worker likeness, the original 511-action reproduction and real long-session segment erasure remain open for v1.3.0.

## v1.3.0 — Constructive Drawing Engine

Work OS WK-110 is the linked execution record. These slices use independent evidence and the existing action history. The maintainer approved the optional opacity-normalized material contract after controlled renderer-owned defect reproduction; it uses the same engine, retains legacy v11 as default, and requires explicit selection and a distinct digest. No new renderer generation, automatic tracing, raster fills, reference-derived answer geometry or artistic verdict automation.

| Slice | Weight | Scope and closure evidence |
|---|---:|---|
| S00 | 10 | Freeze subject fingerprints, reference scope, prompts, model/runtime versions, equal budgets, evaluation protocol and baseline measurements. User-provided portrait is private/local. |
| S01 | 15 | Observation: explicit landmarks, relative proportions, axes, section/negative-space and occlusion relations; deterministic geometry tests and reference comparison. |
| S02 | 15 | Construction: agent-specified projected masses, section axes and taper as ordinary authored strokes; guide removal/replay tests. |
| S03 | 15 | Stroke authoring: explicit curves, pressure and local/group editing, preview, continuity; preserve existing action and material authority. |
| S04 | 15 | Tonal inspection/authoring: actual coverage, reserved light, saturation, direction, leakage and correction; extend PR #78 evidence, test real portrait improvement. |
| S05 | 10 | Semantic group editing and dependent review; no forced runtime stages. |
| S06 | 5 | Skill/discovery attention budget, repo cleanup, frozen evidence preservation. |
| S07 | 10 | Independent fresh-worker comparison on six subject classes, including the private portrait; original 511-action evidence if available, real long-session segment erasure, no leaked answer strokes. Report unresolved likeness/tonal defects. |
| S08 | 5 | Package/contract, v11 golden, replay, CI and release decision; visual gate must be supported or explicitly limited. |

Maintainer decision (2026-11-27): v1.3.0 published after green main CI. All nine slices CLOSED; S00 and S07 USER_ACCEPTED without independent artistic comparison or extended high-resolution performance PASS. Measured plan completion 80%; task closure 100%. No further mandatory v1.3 gate.

Measured progress is the sum of fully verified slice weights, not user-waived gates. Closure decisions and actual evidence are distinct. The legacy S01–S08 labels above are historical; these v1.3 slices are distinct.

## v1.3.1 — Release maintenance

Close superseded branch work without importing unproven material changes; retain release and research evidence; validate the current freeze against live runtime. Existing pencil contracts, APIs, session hashes and skill routing are unchanged. Publish after main CI and confirm release assets; synchronize the v1.4 development line before retiring old refs. [Disposition](../../docs/v131-branch-disposition.md).

## v1.4.0 — Multi-Medium Drawing

Maintainer-authorized implementation and release after v1.3.0 publication, synchronized to the v1.3.1 maintenance baseline. See [V14_MULTI_MEDIUM_DRAWING_PLAN.md](V14_MULTI_MEDIUM_DRAWING_PLAN.md) for requirements, boundaries, implementation ownership and detailed acceptance criteria. Existing graphite default, single history and replay are retained; new media opt-in only. Manual closed-contour ink and authored analytic screentone are explicit, versioned geometry operations, not automatic/reference-derived fills. No retired region.* contract revival.

| Slice | Weight | Scope and closure evidence | Dependency |
|---|---:|---|---|
| S01 | 20 | Typed media/element/action contract, opt-in profile digest, single history, bounded validation, vertical render/preview/resume proof; v1.3 golden exact | v1.3.1 maintenance baseline |
| S02 | 15 | G-pen and fineliner: pressure-width vs constant-width, opaque ink, authored curves, tip/join/overlap tests | S01 |
| S03 | 15 | Ink brush, explicit closed-contour ink/hole semantics and white ink; edit/retire/preview, selective graphite lift | S01, S02 |
| S04 | 20 | Editable explicit dot screentone + linear gradient, phase/coverage/clipping/holes; bounded deterministic pattern evaluation | S01, S03 |
| S05 | 10 | Mixed-media conditional skill routing, public discovery and executable example, no automatic masks/tracing | S01–S04 |
| S06 | 10 | Integration: exact legacy replay, mixed canonical/eligible Fast parity and safe fallback, GIF, stress and installed packages | S01–S05 |
| S07 | 10 | Controlled material comparison, fresh drawing review, transparent limits and explicit release decision; main publication gate | S06 |

Weights total 100. Feature PRs integrated on the v1.4 development branch; S07 review and maintainer authorization govern separate main promotion. `STATUS.md` owns measured closure, residuals and publication evidence. The v1.4.0 manifest publishes only after successful main push CI. Earlier v1.3.0/v1.3.1 releases and user-accepted gate closures remain immutable history.

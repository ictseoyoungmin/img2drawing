# Changelog

All notable public changes to `img2drawing` are documented here. Internal development history and older dogfood notes remain in [`dev/CHANGELOG.md`](dev/CHANGELOG.md).

## Unreleased — v1.7.0

- Compare local alternatives visually with `chains=None` and explicit detail
  patches. Check the actual span of the change and how much is outside the
  chosen areas. Review overlapping forms and nearby contacts before committing.
- Reuse identical ink and graphite deposits within mixed-media replays. Each
  frame still follows layer order and the final verification uses a fresh render.
- Sample paper texture only where a graphite lift touches the page.

- Request a side-by-side page and up to four corresponding details from a tonal
  comparison via `review_patches`. The reference, current picture and proposed
  changes stay distinct. No extra drawing pass is needed for the sheet.
- Reduce repeated graphite contact and texture work while retaining the existing
  renderer contracts and the default pencil profile.

- Compare guarded ink and mixed edit proposals alongside existing graphite corrections
  on the same tonal patches before committing any change.
- Refine observation of projected contacts, facial planes, hair, cloth, metal and grounding.
- Add development controls for signed separation and masked drawing comparisons.

[Scope](dev/planning/vnext/V17_DRAWING_QUALITY_PLAN.md) · [Evaluation](dev/planning/vnext/V17_DRAWING_EVALUATION.md)

## v1.6.0 — Drawing review and expressive ink

- Preview local edits at output resolution with bounded reuse and full-render fallback.
- Compare two independently marked visible contours and distinguish endpoint drift from bow.
- Sample pressure events and sharp turns alongside smooth spans in a single editable path.
- Shape a black shadow or white highlight between two explicit curves with `sample_ink_shape`.
- Reduce repeated history traversal on bulk input and preserve validation across undo and replay.
- Fork a session with its retained inspections into another working directory.
- Request an exact number of sampled history positions with an explicit replay budget.

[Release notes](docs/releases/v1.6.0.md) · [Study and measurements](dev/planning/vnext/V16_DRAWING_REVIEW.md)

## v1.5.1 — Editing and replay reliability

- Preserve verified timelapse bundles across failed retries. Protect unrelated files and
  include working dimensions in Fast graphite cache keys.
- Add `RenderProfile.estimate_timelapse()` to plan endpoint-inclusive sampling and pixel work.
- Allocate fresh IDs after branching and resuming. Validate corrections against the inspected
  action range and reject invisible finishes and over-budget graphite splices.
- Keep new layered split fragments adjacent, track replacements in semantic groups and charge
  local graphite erasers by their working bounds.
- Validate XML layer names and support OpenRaster delivery on filesystems without hard links.

See the [release notes](docs/releases/v1.5.1.md) for compatibility and verification details.

## v1.5.0 — Optional layered editing and exchange

Selected for manifest-driven publication after successful main CI.

- Add optional native paint layers and isolated groups with ordered membership, names,
  visibility, inherited content locks, opacity and one existing action history.
- Explicitly convert existing drawings into one layer with exact neutral-render compatibility;
  preserve authored geometry, numeric material layers and graphite seeds.
- Add guarded mixed graphite/ink/area/tone transforms with consistent width and pattern policies.
- Export transparent layer PNGs and OpenRaster with the canonical merged image, measured
  reflattening differences and native checkpoint sidecars for continued stroke editing.
- Add public cursor undo/redo with atomic checkpointing; protect retained audit evidence from
  orphaning when a new edit would discard redo history.
- Bound sparse source-over composition to occupied alpha regions, preserving exact pixels and
  the existing work limit while keeping a real 27-node page editable.
- Verify an installed 1,178-action page workflow, portable native handoffs, full-span canonical
  GIF and actual Krita 5.2.9 editing. Document measured raster and opacity differences; KRA
  preserves the tested imported state on reopen.
- Keep development and stable contract records separate. Publication requires successful
  main CI and the actual manifest-selected GitHub Release; preparation does not establish release.

Normal is the initial blend mode. Additional blend modes, PSD and a visual layer editor are
follow-up work; external raster edits are not converted back into native strokes.

## v1.4.0 — Multi-Medium Drawing

- Add opt-in, immutable mixed-media profiles for G-pen, fineliner, wet ink brush, explicit closed-contour ink and white paint, and editable analytic dot screentone with gradients.
- Keep one DrawingSession and authoritative action history, with guarded preview/apply, replacement, retirement, transforms and canonical replay. Default pencil v11 and existing normalized graphite contracts retain their pixel semantics.
- Add conditional skill guidance and public capability discovery for manually authored ink geometry; preserve observation and correction ownership without tracing, automatic masks or region selection.
- Reduce repeated mixed-history decoding and polygon checks; add lossless bounded ink patch caching and exact incremental replay for eligible opaque ink-only histories. Mixed graphite/eraser and transparent histories retain conservative canonical replay.
- Validate mixed release profiles and public surfaces, seal independent worker inputs with installable wheel filenames, and retain compact material/replay evidence. Publication follows successful main CI and the new release manifest.

Fast replay uses canonical page dimensions on Pillow 13+ or unknown versions to fix observed crop-order pixel mismatches for ink and graphite. Earlier Pillow versions retain the verified guarded crop optimization. Canonical renderer contracts and exactness checks remain unchanged.

The controlled material comparison preserves eight authored paths and 328 points. Its independent review accepts the bounded demonstration without a general material preference; it does not prove artistic superiority. See [release notes](docs/releases/v1.4.0.md) for the separate figure comparison, environment limits and release evidence.

## v1.3.1 — Release maintenance

- Reconcile published v1.3.0, accepted visual gates and branch-retirement decisions; retain immutable releases and experimental evidence without shipping normalized-v4.
- Compare the current release freeze against actual canonical profile, renderer digest and public exports; test stale/tampered metadata.
- Keep tonal QA as manual opt-in, removing its obsolete branch-only trigger.
- No drawing API, renderer pixel, session schema or skill guidance change. See [release notes](docs/releases/v1.3.1.md).

## v1.3.0 — Constructive drawing

Selected 2026-11-27; publication requires green main CI.

- Explicit landmark, proportion, occlusion and projected-volume tools for observation and construction.
- Editable curves, pressure/contact-width control, local erasure and atomic stroke/group corrections with previews.
- More focused portrait, hair, anatomy and fabric guidance, plus tonal/overlap inspection.
- Optional normalized graphite profiles, safer action validation, compact GIF export and a standalone skill ZIP.

Legacy v11 pixel replay is preserved. Independent six-class visual comparison and extended high-resolution performance remain follow-up work. See [release notes](docs/releases/v1.3.0.md).

## v1.2.1 — Tonal authoring and provenance maintenance

Release scope approved 2026-11-26; publication requires green main CI.

- Merge per-call `tool_overrides` into resolved tool modifiers without dropping untouched material properties; reconcile markmaking provenance to the executed ToolState.
- Add `TonalAreaPlan` as validated, observation-owned spatial/value evidence attached to authored stroke metadata (boundary, flow, density, value, pressure range, light reserves). It performs no automatic filling or geometry generation.
- Document a distinct tonal-area planning/overdraw gate for hair and garments while retaining stroke-authoritative renderer v11 and existing replay/session schemas. Visual effectiveness is not established by the mechanical fix.

- Add developer-only controlled tonal swatch and 2048×2048 / 511-action replay benchmarks, including forced palette-recovery scaling; all four QA jobs passed.
- Add developer-only actual-session tonal-plan diagnostics (PR #78), including target/reserve coverage, saturation, paper-relative darkness changes and read-only history inspection. Five regression tests passed.
- Real 300-action portrait exploration identified unresolved dark mass, protected highlight and likeness issues. Independent visual quality is deferred to v1.3.0 by maintainer decision, not marked PASS.

## v1.2.0 — Portrait authoring and memory-bounded GIF recovery

Released 2026-10-28.

- Compare likeness-bearing faces at whole-head and face scales, route jaw and soft-value mismatches to their owners, and retain selective value in croquis when identity depends on it.
- Add `reshape_stroke` for geometry corrections that preserve semantic and material properties and return a correction action ID.
- Make replay budget failures actionable, expose progress callbacks, and retry a fast GIF palette fidelity failure with local palettes under the persisted profile and unchanged validation.
- Document project handoff and replay recovery.
- Preserve global soft-lift attenuation and locally erased pressure through `reshape_stroke`; explicitly require replacement pressure when edited point counts change.
- Eliminate full-frame GIF palette accumulation in Pillow paths: stream local-palette frames directly from the delta pack or canonical PNG sequence, release each frame immediately, and publish the encoded GIF atomically. No decoded-frame list or PNG fallback spool is used.
- Make the final GIF digest authoritative across replay manifest fields; retain failed FFmpeg attempt metadata separately, include retry work in performance totals, and report phase-aware export progress.
- PR #75 verification: 264 active tests and 44 package-boundary tests passed. High-resolution peak-RSS benchmarks and independent portrait-likeness dogfood remain outstanding.

## v1.1.1 — Public contract coherence

Released 2026-09-29.

### Fixed

- Plugin manifests now track the package version instead of remaining pinned to the pre-v1.1 value; CI compares them directly with `img2drawing.__version__`.
- Runtime capability discovery names the supported soft-retirement operation `soft-lift` and exposes exact public authoring entrypoints so workers do not guess a nonexistent `soften_stroke()` method.
- Residual correction binding now requires exact observation ownership, and eraser actions need explicit reason provenance before they can close a residual.
- The semantic markmaking resolver accepts the explicit `value` role used by stroke-authored tonal work.
- Initial construction serialization preserves authored pressure/tool/grade/override state instead of dropping it.
- Inspection documentation now distinguishes persisted material authority from its evidence-only 1x/3x raster policy without changing v11 pixels.
- Runtime capability discovery now separates authoring operations from evidence/output operations while retaining the mixed v1.1.0 field as a compatibility alias.
- Current-documentation verification is release-generic, the current package verifier has a semantic name, and retired v1.0.3 branch-only artifact steps were removed from active CI.

## v1.1.0 — Structural release

Released 2026-09-27.

A structural release: drawing semantics and rendered pixels are unchanged from v1.0.3 (pinned by a v11 golden over direct renders and session final/cursor/inspect/timelapse output), but the import surface and legacy compatibility are cut.

### Changed

- `img2drawing.vnext` is split by role: `img2drawing.session` holds `DrawingSession` and its records/schemas; `img2drawing.authoring` holds `resolve_mark_for_intent`, `resolve_markmaking`, `retune_stroke(s)`, `sample_catmull_rom`, and the construction facade. The package root is unchanged.
- The renderer is one package, `img2drawing.render`, with identity `img2drawing-pencil / 11`. It is the v1.0.3 `pillow-pencil-contact-v11 / 1` renderer flattened (no generation-layered modules, no runtime monkey-patching); v1.0.3 v11 profiles resume as the same contract.
- `RenderProfile` (schema `img2drawing.render_profile.v2`) persists `renderer_contract_digest`. Unknown identities and foreign digests raise `UnsupportedRendererError` instead of rendering differently.
- Timelapse export has one implementation, `img2drawing.timelapse`, behind `DrawingSession.export_timelapse()`, which gains `backend=`, `fps=`, `materialize_frames=`, and `cache_dir=`. The replay manifest is `img2drawing.replay_export.v2` and records `backend.requested/selected/fallback_reason`.
- `runtime_capabilities()` (v2) lists the new namespaces and `output_entrypoints`.

### Removed

- `img2drawing.vnext`, `img2drawing.provenance` (including the legacy v9 `export_timelapse` and `render_session_at`), `img2drawing.core.session`, and the deprecated pre-0.6.0rc2 root compatibility shims.
- Historical renderers `pillow-pencil-contact-v9 / 1` and `v10 / 1` and region-fill replay. Such sessions fail closed with a pointer to `img2drawing==1.0.3`, which remains their exact replay authority.
- `img2drawing.render.tone_scale` (calibrated against the retired v9 renderer), `line_weight`, and `scale_guidance`.
- `_version.PUBLIC_API`, `RELEASE_REVISION`, `RELEASE_SLICE`, `DEFAULT_SESSION_ID`.

### Fixed

- A broad stroke whose contact mask was empty (for example, drawn past the canvas edge) crashed rendering with `Operation on closed image`.

## v1.0.3 — Gesture + renderer quality

Released 2026-09-13.

### Changed

- `A14` promotes additive renderer `pillow-pencil-contact-v11 / 1` for new sessions while preserving explicit v9/1 and v10/1 replay. v11 fixes transitional broad-pencil square/butt continuity-core terminals with pressure/taper-resolved round contact and strengthens deterministic page-fixed broad graphite/tooth variation without changing mean authored value authority.
- Ordinary thin v11 strokes delegate byte-for-byte to v10; canonical final and fast timelapse consume the same registered v11 patch builder.
- `DrawingIntent(drawing_mode="gesture")` and `resolve_mode_guide("gesture")` are public runtime selections while pure-vs-constructive remains an instruction-graph finish-level decision rather than a workflow stage.
- Gesture guidance rejects smooth generic beans/ovals/capsules as well as hard geometric construction icons. Sparse masses must preserve observed profile/jaw/nape, shoulder/back/side asymmetry, taper, hip shelf, near/far exposure, and leg-attachment relations where visible; `rounded` alone is not a completion criterion.
- `DrawingSession.finish()` gained two preconditions and now raises `ValueError` where it previously returned a `FinishRecord`:
  - the current drawing must contain authored strokes — a session that was never drawn on, or whose marks were all erased again, can no longer be finished;
  - the final inspection must have a non-stale `record_evidence_read()` event. Generating an inspection is no longer accepted as evidence that the Agent read it.
- `DrawingSession.inspect()` now renders through the session's persisted `RenderProfile` (paper tooth/scale/seed, background, graphite) instead of renderer defaults, so a customized profile is inspected under the same material it will export under. The inspection sheet stays pinned to 1x canvas space because registration/ROI/measurement geometry is defined in canvas pixels; only final and replay export honor `output_scale`.
- The v10 renderer normalized the private compatibility `Stroke.stage` field out of render seed identity. `inspect()`, canonical replay/final rendering, and the fast timelapse path therefore see the same v10 hand/material seed for identical authored geometry. Historical v9 seed semantics remain frozen for saved v1.0.2 replay, and profile-less legacy timelapse calls continue to select v9 explicitly.
- Residual/correction guidance documents the `observation_id` provenance contract explicitly: a repairing mutation for a current residual should carry the residual's observation id, followed by a fresh after-inspection before `resolve_residual()`.
- Completion guidance makes clear that `accepted_limitations` records acknowledged non-blocking weaknesses; it does not bypass an open residual record.

### Removed

- Retired the installable `img2drawing.legacy.r23` compatibility namespace and removed the hidden root fallback for R23-only names such as `DrawingRun` and `StageContract`.
- Retired the remaining R23 orchestration/runtime cluster from current `src`: `run.py`, `stages/`, `exemplar/`, `review/`, and the historical `registration/` package.
- Removed layers and data that became orphaned with that cluster: `canvas/`, the historical `reference/` package, non-palette R23 observation contract/lock/evidence modules, and `data/registration_profile.json`.
- The immutable v1.0.2 release/freeze remains historical truth. Exact retired source remains recoverable from Git history and the pointers under `dev/legacy/`.

### Internal cleanup

- Current installable top-level source is narrowed to `core/`, `data/`, `inspection/`, `observation/` (palette only), `provenance/`, `render/`, and `vnext/`, plus package metadata files.
- Added `dev/tools/build_skill_zip.py` and release-zip contract tests so local bytecode/cache/build residue cannot silently leak into the distributable skill archive.
- Historical closure checks use frozen Git/release evidence instead of requiring retired runtime files to remain in mutable `src`.
- See [`dev/release/vnext/SRC_LEGACY_AUDIT_2026-09-09.md`](dev/release/vnext/SRC_LEGACY_AUDIT_2026-09-09.md).

### Validation

- G01 gesture dogfood: **PASS/CLOSED** — `dev/dogfood/g01-gesture-rc2/README.md`.
- G02 broad-pencil visual/material dogfood: **PASS/CLOSED** — `dev/dogfood/g02-broad-pencil-v11/README.md`.
- v11 current renderer tests cover thin v10↔v11 exactness, broad terminal morphology, stronger graphite/tooth variation, explicit v9/v10 replay, and canonical↔fast final pixel exactness.
- v1.0.2 historical rendering/export bytes and release history remain frozen and continue to pass their historical gates.

See [`docs/releases/v1.0.3.md`](docs/releases/v1.0.3.md).

## v1.0.2 — Local-first exact timelapse backend

Released 2026-09-09.

### Changed

- `DrawingSession.export_timelapse()` now uses the validated local-first fast backend for eligible stroke histories while preserving whole-export canonical fallback.
- Added persistent content-addressed stroke-patch reuse, edit-aware dirty-region recomposition, dirty-region Lanczos resampling, atomic lossless delta-frame staging, and persistent palette reuse.
- Full PNG frame materialization is no longer required by the default fast path.
- RenderProfile paper/material parameters remain authoritative for the fast renderer.
- Post-v1.0.1 resumable streaming code was retired from active production/CI and retained only as legacy evidence.

### Compatibility

- Public `DrawingSession.export_timelapse()` signature is unchanged from v1.0.1.
- Persisted drawing/session schemas are unchanged.
- Unsupported action semantics, raw ordered spatial erasers, unavailable FFmpeg, or other fast-path prerequisites fail closed to the canonical exporter for the entire export.

### Validation

- Release CI: **253 passed / 3 skipped**.
- Real `window-study`: 1,272 actions / 637 frames, warm render+pack **4.168 s**, GIF encode **2.163 s**, internal pipeline **6.331 s**, canonical final RGB pixel-exact.
- Post-release exemplar benchmark on `dev/exemplar-sources/p2_axes_v2.json`: warm internal pipeline **0.231–0.246 s** across `every_n=4/2/1`; persistent cache produced roughly **4.8–5.35×** pipeline speedup over cold runs.
- Post-release fast/canonical final RGB SHA-256: `7528508869ed45ff4ce03569af5ccfea606ac79c3a37dd01e1050f5221c4b282` on both paths (`pixel_exact=true`).

See [`docs/releases/v1.0.2.md`](docs/releases/v1.0.2.md) and [`dev/benchmarks/timelapse_perf/V1_0_2_POST_RELEASE_EXEMPLAR.md`](dev/benchmarks/timelapse_perf/V1_0_2_POST_RELEASE_EXEMPLAR.md).

## v1.0.1 — Astra-derived authoring ergonomics

Released 2026-09-05.

- Added `retune_stroke()` for material-only stroke corrections while preserving geometry.
- Added deterministic shared Catmull-Rom sampling.
- Added `continuous_pencil` for low-taper continuous boundaries.
- Refined geometry-vs-material residual guidance and topology-aware curve handling.
- No persisted action/schema changes and no new drawing lifecycle.

See [`docs/releases/v1.0.1.md`](docs/releases/v1.0.1.md).

## v1.0.0 — First stable release

Released 2026-09-05.

- Established the stable Agent Skill/runtime release surface.
- Preserved explicit authored strokes, replayable provenance, canonical rendering, and correction-oriented observation workflow.
- Published the first curated showcase demonstration.

See [`docs/releases/v1.0.0.md`](docs/releases/v1.0.0.md).

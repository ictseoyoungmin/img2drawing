# img2drawing planning index

This directory contains the **current planning control point plus historical vNext execution evidence**.
It is not a second product specification. The deployable drawing authority remains
`skills/img2drawing/SKILL.md` and its `references/` graph.

## Read first

1. [`STATUS.md`](STATUS.md) — current mutable repository truth and open work.
2. [`ROADMAP.md`](ROADMAP.md) — current near-term sequence and closed release-cycle handoff.
3. [`CONTRACT.md`](CONTRACT.md) — durable architecture invariants for current main.
4. [`../../../CHANGELOG.md`](../../../CHANGELOG.md) — released public history and maintenance notes.

## Historical records

The rest of this tree is primarily evidence from the B/A vNext buildout and earlier validation planning:

- `slices/`, `capsules/`, and `archive/` — closed implementation/reopen history;
- `A*_*.md`, `B18_IMPLEMENTATION_INVENTORY.md`, `BASELINE.md`, and `R03_RUNTIME_OWNERSHIP_INVENTORY.md` — dated planning/audit records;
- `failure-dossier/` and path-sanitization records — evidence that motivated earlier corrections;
- `VALIDATION_RELEASE.md` — retained historical/reusable validation design from the published v1.0.3 baseline; it is not current release authority.

Historical records may describe a state that was true at the time they closed. They must not be read as current package/support/runtime truth. When a historical statement conflicts with current `STATUS.md`, current source, or the immutable release record for its version, the historical statement stays historical.

## Current product invariants

- one stage-free `DrawingSession` owns orchestration;
- one authoritative action history feeds render, inspection, replay, and provenance;
- the Agent owns visual judgment; tests do not issue artistic PASS/FAIL;
- construction is provisional and must be revalidated against reference authority or declared intent;
- correction routes by cause and can escalate upstream when a local hypothesis fails;
- instruction routing is dynamically checked from the actual `references/**/*.md` tree;
- current `src` contains no installable R23 runtime/legacy namespace;
- current `src/**/*.py` module basenames are semantic rather than renderer-generation tagged;
- immutable released evidence is never rewritten to describe later `main` changes.

## Current work

[GitHub Release v1.7.0](https://github.com/ictseoyoungmin/img2drawing/releases/tag/v1.7.0)
is selected for publication after successful main CI. See the [release notes](../../../docs/releases/v1.7.0.md)
and [release status](STATUS.md).

The [v1.7.0 development plan](V17_DRAWING_QUALITY_PLAN.md) focuses on preserving
form, contact and materials across subjects. Its [evaluation protocol](V17_DRAWING_EVALUATION.md)
separates open calibration, blind comparisons and replay verification.

[GitHub Release v1.6.0](https://github.com/ictseoyoungmin/img2drawing/releases/tag/v1.6.0)
introduced drawing review and expressive ink. See the [study](V16_DRAWING_REVIEW.md),
[release notes](../../../docs/releases/v1.6.0.md) and [release status](STATUS.md).

[**GitHub Release v1.5.1**](https://github.com/ictseoyoungmin/img2drawing/releases/tag/v1.5.1)
records the preceding patch. See the [maintenance notes](../../../docs/releases/v1.5.1.md)
for editing, recovery and replay changes and [STATUS.md](STATUS.md) for verification results.

**GitHub Release v1.5.0** is the observed publication authority for
[optional layered editing](V15_LAYERED_EDITING_PLAN.md). S01–S07 are CLOSED:
the real manga, portable native/replay and actual Krita checks have scoped results and limits;
main CI and the publisher succeeded, and the tag plus all four assets were observed.
[Release notes](../../../docs/releases/v1.5.0.md) and `STATUS.md` separate observed evidence
from remaining gates. Published v1.4.0 and earlier release records remain immutable.
Successful promoted-main CI gates manifest-driven publication; only the actual release,
tag, target commit and uploaded assets establish that publication occurred.

## Historical evidence and repository size

[Historical evidence retention policy](../../docs/historical-evidence.md) records archived stage-era runs and the new generated-artifact gate. The v1.2.1 archive and the second pre-cleanup commit are immutable; historical paths resolve via their pinned Git trees. Current runtime, active fixtures, and curated showcase stay in the working tree.

## Authority order

1. current user direction and actual repository state;
2. `STATUS.md`;
3. deployable skill/runtime source and active tests;
4. `ROADMAP.md` and `CONTRACT.md`;
5. immutable release records for the version they describe;
6. closed slices, capsules, audits, baselines, and archived plans.

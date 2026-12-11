# Four fresh drawing studies · 1.7.0.dev1

## Decision

**Hold the quality release.** Against v1.6.0 the candidate had one win, two
ties and one loss. All pairs qualified and neither reviewer flagged a critical
defect. The primary question and the full-page choice were recorded separately.
The result misses the predeclared requirement of three wins with no losses.

| Subject | Candidate | What the two readers saw |
| --- | --- | --- |
| A · portrait | Loss | Both preferred the baseline. The glance survived in both, but the candidate's broad cheek light and sharp jaw changed the turn. One long highlight flattened the overlapping braid. |
| B · hand and cup | Tie | Both kept a plausible finger return and crescent of open space. One preferred the baseline on contact, the other tied the primary question. Both preferred the baseline overall. |
| C · cloth and metal | Win | Both preferred the candidate. Its bright window bars faded around the lower curvature. Narrow folds opened into soft fabric, while the baseline's white stripes carried metal sheen into the cloth. |
| D · station platform | Tie | Both grounded the bench. One preferred the baseline's receding sleepers and brackets. The other preferred the candidate's distinct post shadows and quieter distant trees. |

The candidate was frozen at the implementation in `1a9816b`. The baseline was
the v1.6.0 release. Assignment and display order were randomized independently.
The candidate appeared on the right three times and on the left once.
Both readers used independent contexts of the same model. Neither saw the
assignment keys. The curator checked each question against its packet after a
reader queried the association of two subjects. The original packet contents
and digest bindings were preserved. No third vote was needed.

Only the candidate hand study produced a detached comparison sheet in the
scored attempts. The others could inspect successive proofs. The result cannot
isolate the effects of that tool, the rendering changes or the guidance.
There was one attempt per build per subject. Do not treat these as general win
rates or compare scores across rounds as a controlled software delta.

### Next decision

Keep v1.6.0 stable. On the exposed portrait, inspect how one bright ribbon can
erase a braid crossing. Check the cheek light against the adjacent temple and
the thickness of the jaw transition. For the hand, compare the bent fingers
beneath the cup together with the opening. Use fresh subjects for any new
confirmatory comparison.

## Conditions fixed before opening the test images

Use the [same decision rule and budgets](../../planning/vnext/V17_DRAWING_EVALUATION.md)
as [round one](STUDY_1_7_0_DEV0.md). All four pairs must qualify, with at least
three wins for the candidate, zero losses, no confirmed critical candidate
defect and all mechanical checks passed. Preserve ties and inconclusive results.
The comparison is with v1.6.0. The previous portrait is now a development
exercise and excluded from the test. The original open calibration remains
outside the tally.

Use four new generated references. Pin both builds and the common convenience
helper before inspecting the reference contents. Randomize worker assignment
and display side separately. Give both arms the same correction task and
the option of using their installation's detached preview. Require a fresh
inspection at finish. Use the exact PNG from that inspection and verify it
against an independent replay after freezing. Two readers in separate contexts
record an initial whole-page read, then examine the three preselected detail
triplets, native pages and the whole again. Lock votes before decoding.

Both portrait workers use the existing opacity-normalized pencil profile at
native 4×. Other profiles and all canvas sizes, media and ceilings stay fixed.
This is a change from the previous study. Do not attribute a difference in
outcomes between rounds to the software. Product defaults stay unchanged.

## Attempt accounting

| Case | Build | Actions | Inspections | Wall s | Replay | Export s | Decoded / distinct |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: |
| A | 1.6.0 | 566 | 3 | 853 | fast | 463.44 | 24 / 24 |
| A | 1.7.0.dev1 | 523 | 5 | 659 | fast | 134.36 | 24 / 24 |
| B | 1.6.0 | 642 | 4 | 404 | fast | 7.88 | 24 / 24 |
| B | 1.7.0.dev1 | 564 | 3 | 375 | fast | 24.10 | 24 / 24 |
| C | 1.6.0 | 587 | 4 | 685 | canonical | 1218.21 | 24 / 24 |
| C | 1.7.0.dev1 | 427 | 3 | 399 | canonical | 505.53 | 24 / 24 |
| D | 1.6.0 | 665 | 5 | 482 | fast | 18.00 | 24 / 24 |
| D | 1.7.0.dev1 | 725 | 4 | 423 | fast | 14.75 | 24 / 24 |

Eight eligible runs consumed 4,699 actions in 71.3 summed worker-minutes.
Workers used the same model and inherited effort in separate contexts on a shared
CPU host. The time includes dispatch, drawing, correction, inspection and finish.
It excludes post-freeze audits. Actual time and token consumption can vary.
The model contexts that judged the drawings were separate from their authors.

### Replay and compatibility

Both installations reopened each final checkpoint with current finish and
matching RGBA. Export used each drawing's assigned installation. For A and C,
separate processes used the dev1 wheel to render every sample of both arms.
For B and D each assigned installation also produced its own individual renders.
All 192 cursor checks passed. The two mixed graphite-and-ink histories required
canonical replay. Decoding the eight GIFs yielded 192 frames, 192 distinct within
their respective animations. All met the declared last-frame tolerances. Playback
cost depends on the submitted drawing, CPU contention and the backend.

The 1,538-action control matched three cursors, seven crops and all 112 original
decoded GIF frames on each dependency pair. The active suite passed 1,098 tests
per pair on Python 3.12. The two environments used Pillow 13.0.0 with NumPy 2.3.5
and Pillow 12.3.0 with NumPy 2.2.6. Documentation, instruction graph, installed
package boundary and repository growth checks passed.

## Open development controls

### Portrait

Revisit the exposed portrait from the previous round. Start a separate
opacity-normalized study with the same 829 authored paths and revise broad
widths and opacities by family. The cheek shadow and overlapping hair acquired
lighter intervals. The eyes still looked too open. One detached option deepened
the irises and eased the lower lids. The second also lowered the upper lids and
their lashes. Inspecting the contact sheet led to choosing the latter. Applying
56 replacements with cursor, state and action guards followed by a fresh
inspection reproduced the chosen preview PNG exactly. The result still has
a sparse lit side and more abrupt cheek planes than the photograph. These
changes include author choices and a different material profile.

Reopening **that same 885-action history** in two new processes and timing one
final render per wheel gave 131.8 s for dev0 and 35.9 s for dev1. The files matched
byte for byte. The two processes ran concurrently on a shared CPU host. This
single render compares the same work and profile. It does not measure time to
author a portrait or establish a typical speedup.

### Graphite

Run `python dev/benchmarks/drawing_quality/graphite_speed.py` against each
wheel. Compare the printed pixel hashes first. Each case draws 12 curved
eight-point paths on 240 × 160 paper at 4×. The table uses median wall time
in seconds across five renders after one warm-up. The two dependency pairs
ran concurrently. Scheduling, hardware and libraries affect timing.

| Widths | Renderer | dev0 · Pillow 13 | dev1 · Pillow 13 | dev0 · Pillow 12 | dev1 · Pillow 12 |
| --- | --- | ---: | ---: | ---: | ---: |
| 1.2, 2.6, 4.5 | v11 | 0.718 | 0.253 | 0.768 | 0.259 |
| 5.6, 6.6, 8.8 | v11 | 2.085 | 0.510 | 2.233 | 0.556 |
| 12, 16, 22 | v11 | 2.028 | 0.728 | 2.137 | 0.710 |
| 12, 16, 22 | normalized v3 | 2.119 | 0.685 | 2.191 | 0.411 |

Each row had the same raw pixel hash across both builds and both dependency pairs.
An additional 192 synthetic patches per environment matched in pressure samples,
patch bounds and RGBA. The [open graphite control](graphite.py) also produced
identical swatch PNGs on the stable and dev1 wheels, in both modes.

### Visual comparison cost

On the 1,538-action control, move a single existing ink detail by one pixel in
different directions and request one common detail rectangle. Run each group
in a separate process. The three groups overlapped in time. Each median covers
three further calls after the first. Peak memory is the process high-water
mark. The work column is the renderer's upper bound in working pixels.
Output files include a PNG and receipt per edit plus one sheet. The same
numeric comparison without a sheet performs the same number of renders.

| Edits | First s | Median s | Peak MiB | Work bound | Files |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 11.14 | 12.52 | 193.7 | 18,871,440 | 3 |
| 2 | 18.49 | 14.54 | 206.8 | 25,161,920 | 5 |
| 4 | 29.40 | 19.76 | 212.2 | 37,742,880 | 9 |

Every group preserved the live state and checkpoint. The first edit matched its
separate single-edit preview. All numbers here are local observations outside CI.

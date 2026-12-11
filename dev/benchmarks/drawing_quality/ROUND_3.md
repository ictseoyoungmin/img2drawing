# Local correction study · 1.7.0.dev2

## Decision

**The scoped visual and mechanical checks passed.** The candidate scored three
wins and one tie against v1.6.0. All four pairs qualified. Neither reader
reported a critical defect. The result supports a release review. Publication
remains separate, with v1.6.0 still the published stable version.

| Subject | Candidate | Findings shared by the two readers |
| --- | --- | --- |
| A · portrait | Tie | The candidate's cheek turned more continuously into the jaw. The stable drawing preserved the lighter braid against the shirt. The readers split on the upper lid shadow and gaze, and each preferred a different page overall. |
| B · hand and mug | Win | Both preserved the gap at the handle. The candidate's small hatched ledge separated the bent fingertip from the handle. The stable cuff seam was clearer, but the knuckle merged into the shadow. |
| C · cloth and steel | Win | The candidate gave the folds broader light and reserved the brightest reflection for the bowl. A thin strip of steel separated the tucked cloth from the lower lip. The glare was broad and some shadows were angular. |
| D · gallery | Win | Both easels stood on three feet. Diminishing bands of light and lighter edges around the far door gave the candidate more depth. The stable drawing had cleaner cast shadows but a prominent dark arch. |

Two contexts of the same model voted independently after reading the masked
pages and details. Both primary and overall votes agreed on B, C and D. No
third review was required. The candidate appeared on the left three times.
The build was pinned to the runtime and instructions in `017892b`. Each
version had one attempt per subject. These comparisons cannot estimate a
population win rate, isolate changes to the helper or measure a trend across
rounds with different subjects.

### Did the chosen correction survive?

All eight authors tried two visibly distinct alternatives from a common
inspected drawing. Four candidate runs used the visual sheet with two
registered details. Four stable runs used separate previews. The helper
required a decision for both arms. Adoption here cannot predict voluntary use.
All eight selected a change. Reopening each inspection confirmed the predicted
state hash, a byte match between the chosen PNG and the fresh proof, and
matching final RGBA. Changes extended beyond the two review areas in ten of
sixteen alternatives, including six of the eight selections. Counts were
checked independently on white for both builds. A change outside the areas
can be appropriate for a long stroke.

The candidate portrait corrected the eyes, leaving the dark braid in place.
The grip revision targeted finger contact, the cloth revision connected an
interrupted shadow, and the gallery revision broke up a cast shadow. These
local choices are observations about the runs. The readers judged entire
finished drawings without seeing the edit records.

## Conditions fixed before opening the new subjects

Use the [second study](ROUND_2.md) profiles and the original
[budgets and promotion rule](../../planning/vnext/V17_DRAWING_EVALUATION.md).
Both installations use normalized graphite for the portrait. The reference
set consists of four new generated photographs. The previous portraits and
hand exercises are open controls only. Lock the matching wheels, guides and
common input helper before inspecting the new images. Seal three detail boxes
per subject before dispatch. Use separate contexts, randomized assignment
and independently randomized presentation side.

Give both arms the same request to inspect a first proof, describe a local
discrepancy and a relationship worth preserving, view two different explicit
alternatives from one base, then decide. The stable installation can use
its individual detached previews. The candidate can supply corresponding
details without a numeric chain. A worker can retain the base if preferable.
Record actual usage, preserve each raw inspection and verify the first
committed result against the selected preview. Review final native pages
independently from preview adoption and timings.

Two readers see whole pages first, three fixed details, native pages and the
whole again. Lock both votes before decoding. Adjudicate disputed critical
defects separately. All four pairs must qualify, with at least three candidate
wins, no losses, no confirmed critical candidate defects and all mechanical
checks passed. No changes to the stable release or README.

## Attempt accounting

| Case | Build | Actions | Inspections | Wall s | Replay | Export s | Decoded / distinct |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: |
| A | 1.6.0 | 447 | 3 | 896 | fast | 201.47 | 24 / 24 |
| A | 1.7.0.dev2 | 558 | 5 | 603 | fast | 97.17 | 24 / 24 |
| B | 1.6.0 | 625 | 5 | 448 | fast | 7.02 | 24 / 24 |
| B | 1.7.0.dev2 | 615 | 5 | 399 | fast | 6.92 | 24 / 24 |
| C | 1.6.0 | 534 | 3 | 632 | canonical | 863.60 | 24 / 24 |
| C | 1.7.0.dev2 | 488 | 4 | 529 | canonical | 136.61 | 24 / 24 |
| D | 1.6.0 | 776 | 4 | 444 | fast | 13.13 | 24 / 24 |
| D | 1.7.0.dev2 | 750 | 4 | 448 | fast | 9.14 | 24 / 24 |

Eight eligible runs consumed 4,793 actions in 73.3 summed worker-minutes.
Workers used the same model and inherited effort in separate contexts on a shared
CPU host. The time includes dispatch, drawing, correction, inspection and finish.
It excludes post-freeze audits. Actual time and token consumption can vary.
The model contexts that judged the drawings were separate from their authors.

### Replay and compatibility

Both installations reopened each final checkpoint with current finish and
matching RGBA. Export used each drawing's assigned installation. For A and C,
a separate dev2 process rendered every sample of both arms independently.
For B and D each assigned installation also produced its own individual renders.
All 192 cursor checks passed. The two mixed graphite-and-ink histories required
canonical replay. Decoding the eight GIFs yielded 192 frames, 192 distinct within
their respective animations. All met the declared last-frame tolerances. Playback
cost depends on the submitted drawing, CPU contention and the backend.

The 1,538-action control matched three cursors, seven crops and all 112 original
decoded GIF frames on each dependency pair. The active suite passed 1,106 tests
per pair on Python 3.12. The two environments used Pillow 13.0.0 with NumPy 2.3.5
and Pillow 12.3.0 with NumPy 2.2.6. Documentation, instruction graph, installed
package boundary and repository growth checks passed.

## Unscored controls

### Fixed comparisons with dev1

Run `python dev/benchmarks/drawing_quality/mixed_speed.py` from this
checkout with each installed wheel on the import path. The synthetic fixture
alternates ten graphite and five ink actions eight times on a 256 × 192 page
at 2×. It samples 25 canonical frames and verifies the final independently.
The frame records, final and GIF hashes matched within each dependency pair.

| Dependency pair | Graphite builds | Ink builds | CPU seconds |
| --- | ---: | ---: | ---: |
| Pillow 13.0.0 / NumPy 2.3.5 | 1,120 → 160 | 500 → 80 | 11.46 → 3.96 |
| Pillow 12.3.0 / NumPy 2.2.6 | 1,120 → 160 | 500 → 80 | 11.94 → 3.93 |

These are single process CPU measurements. The 85.2% reduction refers to
patch builds. Reuse is local to one export and capped at 2,048 entries and
32 MiB of alpha bytes. Composition, erasing and the final check still run.
A second check on the previous 427-action mixed drawing reproduced all 24
sampled cursor states and pixels, the canonical final pixels and the GIF
hash on the newer dependency pair.

In a separate kernel exercise, replaying 103 or 127 existing eraser paths
from two exposed portraits on uniform graphite at 4× used 8.62–10.61 CPU
seconds with dev1 and 1.38–1.51 with dev2 across the two dependency pairs.
This excludes authoring and checkpoint writes. Full portrait renders matched
the earlier pixels. Repeating ten lifts as a single existing batch edit
also avoided nine intermediate checkpoint writes. That authoring saving is
independent of this renderer change.

On a fork of the exposed 523-action portrait, two alternatives reviewed the
same hair, cheek and jaw details. Adjusting materials alone changed 178,467
visible pixels, 66,649 beyond those details. Including the earlier braid
correction changed 203,258 pixels, 67,026 outside. Its pixels matched the
previous committed repair. The comparison preserved the checkpoint and
drawing state. The counts measure visible extent, never drawing quality.
None of these controls contributed to the masked vote.

### Visual comparisons on the private control

Use the 1,538-action control with one shared detail and no tonal chain.
Each trial moves the last ink accent by one pixel in a different direction.
Reopen in a fresh process per row, measure the first run and then the median
of three warm runs. The first candidate also matched an individual detached
preview. Each comparison preserved the cursor, drawing state, history counts,
current finish and checkpoint bytes. Processes ran concurrently on the same
CPU host, so the elapsed times are indicative.

| Options | Cold s | Warm s | Peak RSS MiB | Pixel work bound | Files |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 6.40 | 5.97 | 162.6 | 18,871,440 | 3 |
| 2 | 10.10 | 8.77 | 162.6 | 25,161,920 | 5 |
| 4 | 16.01 | 15.47 | 162.3 | 37,742,880 | 9 |

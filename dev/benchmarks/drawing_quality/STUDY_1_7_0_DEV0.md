# Four matched drawing studies · 1.7.0.dev0

**Decision.** Hold the quality release. The candidate had zero wins, one tie and three losses. All four pairs qualified. Neither reader flagged a critical defect. The predeclared minimum of three wins with no losses was missed. Keep v1.6.0 stable.

[Prior design](../../planning/vnext/V17_DRAWING_QUALITY_PLAN.md) · [Criteria fixed before the attempts](../../planning/vnext/V17_DRAWING_EVALUATION.md) · [Developer workflow](PROTOCOL.md)

## What the readers saw

| Case | Result for candidate | Visible evidence and next review |
| --- | --- | --- |
| Portrait · pencil | Loss | Smoother cheek, but the raised lids exposed more iris and changed the relaxed glance. A dark jaw and lower curl interrupted the lit side. Recheck lid coverage and the connected light before adding accents. |
| Grip · ink | Tie | Both preserved the opening. One reader preferred the clearer finger separation, the other the rounder fingertips in the baseline. Both picked the baseline overall. Check the nail-to-pad interval and the attachment together. |
| Cloth and metal · mixed | Loss | A long white stripe made a soft fold look metallic. A convincing bevel did not offset that. Test a broken reflected edge on the fold while preserving the specular on the cylinder. |
| Arcade · ink | Loss | Receding intervals survived. White foot edges weakened grounding and cast fragments looked like extra stretchers. Check the open space behind the rails at page size. |

## Execution

The installer and public guidance came from the v1.6.0 release and development
commit `7c2832a`. The candidate and the common input helper were pinned before
selecting the four previously unused generated references. The curator fixed
three native inspection crops per case and randomized worker order and display
sides separately. Generation supplied only observation material. Workers
authored paths and areas with the assigned public package.

Each attempt used a fresh agent context and a separate working directory, the
same model and inherited effort, the same brief per pair and the same advice
on pacing. Directory separation was by instruction on a shared CPU host. The
clock includes dispatch, reading, authoring, correction, inspection and final
rendering. The cap applies to committed actions including revisions. Actual
time, actions and unmetered token use can vary. There was no best-of selection.

Readers in independent model contexts first inspected the 640 px pages,
then fixed crops and native pages. They received the reference without build
labels or animation. Both votes were locked before decoding. No critical flag required adjudication.
Repeated v1.6.0 mug studies served as calibration only. The two blinded calibration votes were ties.

These are observations from one pair per subject. They cannot estimate a general
win rate or separate the effects of the guide, renderer-independent tooling
and author variation. Future confirmatory attempts need fresh subjects.
Reference images, placement data, session files, review packets and assignment
keys are private.

## Attempt accounting

| Case | Build | Actions | Inspections | Wall s | Replay | Export s | Decoded / distinct |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: |
| A | 1.6.0 | 985 | 11 | 1141 | fast | 353.89 | 24 / 24 |
| A | 1.7.0.dev0 | 941 | 8 | 1401 | fast | 534.70 | 24 / 24 |
| B | 1.6.0 | 605 | 7 | 496 | fast | 6.72 | 24 / 24 |
| B | 1.7.0.dev0 | 681 | 9 | 450 | fast | 12.17 | 24 / 24 |
| C | 1.6.0 | 427 | 4 | 601 | canonical | 560.88 | 24 / 24 |
| C | 1.7.0.dev0 | 563 | 6 | 572 | canonical | 715.32 | 24 / 24 |
| D | 1.6.0 | 1,000 | 6 | 494 | fast | 9.09 | 24 / 24 |
| D | 1.7.0.dev0 | 1,053 | 8 | 589 | fast | 10.41 | 24 / 24 |

### Reproduction

The eight eligible attempts used 6,255 committed actions and approximately 95.7 summed worker-minutes. Each final drawing reopened on both installations with matching RGBA pixels. All 192 canonical sample checks passed and all eight GIFs met their final-frame tolerances. Decoding yielded 192 frames and 192 within-run distinct frames in total. The mixed graphite and ink histories required canonical replay.
The run-specific audit checked each requested cursor with the matching
installation and repeated the final render across installations. Independent
cursor checks ran concurrently for some of the larger drawings. The developer
module contains a sequential implementation of the same checks. Two exact
canonical frames can be different while their palette approximations coincide.

The earlier 1,538-action control reproduced seven crops, three canonical stages
and 112 original decoded frames with the new wheel on each dependency pair.
Use the private source replay as control, since the README is edited media.
The active suite passed 1,077 tests separately on Python 3.12 with
Pillow 12.3.0 / NumPy 2.2.6 and Pillow 13.0.0 / NumPy 2.3.5. The installed
example, package boundary, documentation and instruction graph passed.
No historical suite was migrated into active CI.

### A correction after votes were locked

A separate fork of the arcade drawing compared two prepared edits from the
same base. Removing two shadow fragments freed part of the space behind the
chair. Removing three and joining the visible feet to their cast shadows also
closed the white slits. The latter six-action edit produced the exact preview
PNG on reinspection. The original checkpoint and its loss stand. This is an
unblinded correction example. The retained drawing scripts contain no direct
calls to the new comparison helper. The matched results do not establish the
effect of that helper in isolation.

### Fixed-input checks

On a separate open calibration scene, two explicit edits at the same base
compared a wide white cut with a narrower reflection stopping at the edge
of the metal. The broad cut broke the fabric shadow. Applying the chosen
four-action edit and inspecting again gave the exact preview PNG. The signed
separation probe distinguished a zero and a reversal on explicit visible pairs.
Its incremental correction value remains unproven, so it stays in development.

The table below uses detached one-pixel translations of an existing ink accent
in the earlier control. The first comparison ran after resume and preparation
in a fresh process for each size. The median covers three further calls.
One alternative writes a PNG and a render manifest. CPU contention varied.
These observations characterize cost on this host only.

| Alternatives | First s | Warm median s | Peak process MiB | Work ceiling px | Outputs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 10.65 | 6.57 | 192.8 | 18,871,440 | 2 |
| 2 | 14.85 | 14.46 | 205.8 | 25,161,920 | 4 |
| 4 | 23.68 | 21.31 | 211.3 | 37,742,880 | 8 |

All twelve comparisons preserved the current finish and checkpoint bytes.
The shared alternative matched its standalone guarded preview. The API does
not rank edits. The public renderer and default budgets remain unchanged.

### Broad pencil calibration outside the paired study

Both portrait workers reported difficulty keeping wide marks light. On a
separate blank sheet, the [fixed contact control](graphite.py) compared isolated
horizontal 4B marks, pressure 0.78, three requested widths, six requested
opacities and a 32 × 4 px center patch relative to paper. The v1.6.0 and
development wheels produced byte-identical PNGs within each profile.

| Requested width | Default at 0.006 / 0.8 | Optional normalized at 0.006 / 0.8 |
| ---: | ---: | ---: |
| 4 | 0.074 / 0.673 | 0.008 / 0.673 |
| 18 | 0.631 / 0.777 | 0.006 / 0.694 |
| 46 | 0.815 / 0.820 | 0.006 / 0.709 |

Run `python dev/benchmarks/drawing_quality/graphite.py OUTPUT` in each
installation with a fresh directory. These are measured values at the specified
locations, with paper and hand variation. Test the existing normalized option
on a fresh, separately scoped portrait study before considering any change to
the default. Both scored portraits retained canonical v11.

# v1.6.0 drawing review and authoring

The source version is 1.6.0.dev0. The published baseline is v1.5.1. No stable promotion
or publication is selected. Preserve the baseline renderer, mixed profiles, layered
composition and historical fixtures.

## Observed work

A private 1195×1316 seated-figure line study used the installed 1.5.1 wheel and the
public mixed-media API at 2× supersampling. The 710 explicit marks include dark clothing,
white rim lights, articulated hand plates and fine hair lines. Inspect the whole figure
before judging small turns. The bent fingertip constrains the space below the chin.
An endpoint comparison alone missed the overly rounded return on the initial jaw.
The upload, coordinates, artwork and inspection images stay outside this repository.

The editor needs to preserve the original study, review one visible contour at output
scale, vary the local contact without rounding every corner, and return to a full-page
inspection after editing. A duplicate checkpoint alone could not reopen prior inspections
in a different directory. Use a session fork to keep the linked evidence together.

## How to repeat the checks

- Run `python dev/benchmarks/authoring_scale.py --count 5000 --profile pencil` once
  per installed version. Use `--profile mixed` to exercise graphite in a mixed profile.
  Match action and state hashes before comparing times.
- Run `python dev/benchmarks/drawing_preview/run.py --supersample 2` in the candidate
  environment, then repeat at 4×. Compare the complete render cropped to the same
  viewport with each preview. Record cold and edited timings separately.
- Run the test suite including contour, pressure, fork and frame count cases.
  Observe the real frame count in addition to verifying sampled cursors and final pixels.
- Use the explicit local span and sample visibility rules in the observation guide.
  Preserve limitations and reinspect full pages. A successful measurement says nothing
  about the aesthetic quality of the unmeasured regions.

## Local observations

| Work | Reference path | Development path |
|---|---:|---:|
| 5,000 graphite marks with one checkpoint, 256² | 12.56 s | 4.30 s |
| 5,000 graphite marks in a mixed profile, 256² | 8.86 s | 3.66 s |
| Edited 256² view on 2048² graphite page, 2× | 3.426 s | 0.082 s |
| Edited 256² view on 2048² graphite page, 4× | 7.030 s | 0.080 s |

The first two rows are individual serial development measurements. The last two
are medians of three comparisons against full rendering and cropping with the same
renderer, 257 marks, Pillow 13.0.0 and NumPy 2.3.5. They exclude mutation and disk
I/O. The renderer produced equal RGBA crops. These are workload-specific timings.
A 10,000-mark layered graphite batch on a 256² page took 7.78 s, a single replacement
5.84 s, and resume 6.03 s. Full checkpoint work remains substantial.

## Limits and follow-up

A local preview can fall back to canonical rendering for untested resize backends,
interleaved materials or layers requiring isolated composition. The preview is never
finish evidence. The new sampling helper preserves explicit inputs as ordinary points
and pressures. Keep original anchors separately when further parametric edits matter.
An exact sample count refers to history positions. The existing page and GIF limits apply.
Further scope includes selection masks, blend modes, and PSD exchange. Do not infer
a general likeness gain from this one artist-directed study.

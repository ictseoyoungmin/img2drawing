# Render profile and replay

Final output and process replay must depict the same authored drawing under one persisted
rendering contract.

Use the public session output operations for final PNG rendering, cursor rendering, and timelapse
export. Do not switch pressure behavior, supersampling, paper/material parameters, or renderer
identity merely to make one artifact look better.

Optional editable-layer delivery is documented in [Layers and exchange](../api/layers-and-exchange.md).
Its canonical merged image is exact; separately downsampled layer rasters have a measured
recomposition difference. Preserve the native checkpoint and retained inspection evidence
for continued stroke editing. Layer histories currently use canonical timelapse replay.

## Inspection shares the persisted profile

`inspect()` uses the same persisted material authority as `render_final()`: paper tooth/scale/seed,
background, graphite, renderer identity, and seed domain come from the bound profile rather than
renderer defaults. Inspection is nevertheless a derived evidence raster. It is always rendered at
1x canvas space for registration/ROI/measurement geometry and defaults to 3x internal
supersampling; final/replay export use the profile's persisted `output_scale` and `supersample`.

When a test or workflow requires pixel identity between the inspection raw drawing and a 1x final
render, request the profile supersampling explicitly:

```python
session.inspect(supersample=session.render_profile.supersample)
```

Do not change the persisted profile between inspection and export merely to improve one artifact.

## Timelapse export

Plan the sampling interval before exporting. You can also call this method on a proposed
profile before session creation, using the expected number of actions.

```python
plan = session.render_profile.estimate_timelapse(session.history_cursor, every_n=4)
print(plan["frame_count"], plan["pixel_work"], plan["minimum_every_n"])
```

The default pixel budget is 20,000,000. Work per frame equals canvas width × height ×
`(output_scale * supersample) ** 2`. A 1024×1536 page at scale 1 and supersample 4
needs 50,331,648 working pixels for just two endpoints. In a new mixed drawing,
`RenderProfile.mixed_media(1024, 1536, supersample=2)` needs 12,582,912 for those
two frames. Keep the persisted profile for an existing session.

If `within_budget` is false, use at least `minimum_every_n` in every_n mode if that
sampling meets the delivery goal. A value of None means no interval can fit even
the required endpoints. Explicitly set a suitable `max_pixel_work` when warranted.
The estimate does not predict GIF bytes or per-frame composition work.

There is exactly one timelapse operation:

```python
result = session.export_timelapse("out/timelapse", every_n=4)
result.gif_path          # action 0 -> latest GIF
result.final_path        # independently rendered canonical_final.png
result.manifest_path     # replay_manifest.json (backend, sampling, frame hashes)
```

Do not look for, import, or write another replay/timelapse exporter. `export_timelapse()` picks the
exact incremental backend when the history supports it and ffmpeg is available, and otherwise
renders every frame canonically for the whole export; both consume the bound `RenderProfile`, and
the export checks lossless endpoint pixels against `canonical_final.png` and the decoded GIF
against its documented color tolerance. `backend="canonical"`
forces full per-frame PNG rendering; `materialize_frames=True` also writes PNG frames on the fast
backend. Persistent patch and palette caches under the output directory are disposable acceleration
state, never drawing authority.

Opaque-background ink-only mixed histories (including areas, white paint, tones and edits)
are eligible for incremental replay. A bounded memory-only ink patch cache reuses the
canonical kernels with lossless bit-packed binary alpha (32 MiB retained payload, 2048
entries; live build/decode memory is separate). The exact RGB delta pack avoids a PNG
sequence unless requested.
Any graphite/eraser action, including retired graphite, requires canonical mixed replay;
transparent backgrounds also require canonical staging. Explicit `fast` rejects these
cases. Use `auto` or `canonical` without changing the persisted profile. The existing
pixel-work and GIF byte budgets still apply. See [mixed-media API](../api/mixed-media.md).

Replay is end-to-end: sampling always includes cursor 0 and the latest authored cursor. Coarser
`every_n` sampling is allowed; removing the beginning or final state is not.

### Choose an exact number of sampled states

For an export with a fixed frame allowance, pass `mode="frame_count"` and
`target_frames` to the estimator and exporter. Omit `every_n`. The default sampling
policy remains one frame every four actions plus both endpoints.

```python
# Choose the work limit for this machine before committing to an export.
options = dict(mode="frame_count", target_frames=6, max_pixel_work=20_000_000)
plan = session.render_profile.estimate_timelapse(session.history_cursor, **options)
if plan["within_budget"]:
    replay = session.export_timelapse("out/six", **options)
else:
    print(plan["max_target_frames"], plan["pixel_work"])
```

Request 2 through `session.history_cursor + 1` distinct states (only 1 at cursor 0).
The exporter rounds evenly spaced positions to the nearest action, resolving ties
forward. Six samples over 16 actions use cursors 0, 3, 6, 10, 13 and 16. Undo keeps
the redo tail out of this sequence. Check the selected cursors in the manifest's
`frames` records. A count of history samples does not guarantee distinct images
when actions have no visible effect.

`max_target_frames` is the largest valid count under the chosen pixel budget, or
None if the endpoints alone exceed it. At 2048×2048 and 2× supersampling, the two
endpoints need 33,554,432 working pixels and six frames need 100,663,296. Both
exceed the default. Over-budget exports fail before creating an output directory.
Choose a smaller count that fits, or raise the budget explicitly if appropriate.

### GIF display policy

GIF is a display artifact, not the lossless PNG authority. The encoder and final
color check composite alpha over white; PNG keeps its original RGBA pixels.
With transparent paper, `auto` uses canonical RGBA frame staging and explicit
`fast` fails with the reason rather than dropping alpha in its RGB delta pack.

Both encoders honor the bound `gif_palette_colors`, `gif_loop`, and
`gif_disposal`. New profiles default to disposal 1, which permits compact rectangle
encoding. Disposal 2 or 3 requires independent full opaque GIF frames and can
materially increase file size. Existing profiles retain their stored disposal and
digest, including legacy default 2. For those sessions increase `every_n` or explicitly
raise `max_gif_bytes` if needed. The color-fidelity budget still applies.

## Renderer identity

A session's `RenderProfile` binds the renderer identity and its contract digest. A checkpoint bound
to a renderer this package cannot reproduce exactly (for example a pre-1.1 `v9`/`v10` profile, or a
history containing retired region-fill actions) fails closed instead of being silently re-rendered;
replay it with the release that produced it.

## Explicit opacity-normalized contact profile

`RenderProfile.canonical(width, height)` retains exact Pencil v11 behavior.
For a **new** session that needs controllable light graphite deposits, an explicit
opt-in is available:

```python
from img2drawing import DrawingSession, RenderProfile
profile = RenderProfile.opacity_normalized(width, height)
session = DrawingSession.create(subject=subject, output_dir=output_dir,
                                render_profile=profile)
```

The variant `11-opacity-normalized-v1` uses the same pencil engine but integrates
authored contact alpha over traveled distance, constrains continuity floors to
local alpha, and deposits nothing at zero opacity. Intentional overlapping
passes still accumulate. It is not a universal linear opacity guarantee:
pressure, grade, geometry, grain, overlap and sampling all affect the result.
It has a separate immutable renderer contract digest, checked on resume; existing
v11 checkpoints are **not** silently migrated, and v11 remains the default.
Use the same bound variant for inspection, preview, final and GIF replay.
Do not use profile switching as a correction to a finished drawing.

| Profile selection for a new session | Capability |
|---|---|
| `canonical(w, h)` | Default legacy v11 graphite and exact replay |
| `opacity_normalized(w, h)` | Normalized contact alpha, constant ordered lift (v1) |
| `opacity_normalized(w, h, pressure_lift=True)` | Also explicit pressure-shaped lift (v2) |
| `opacity_normalized(w, h, contact_width=True)` | Also independently authored arc contact width; includes v2 lift (v3) |

All normalized options are explicit, digest-bound contracts, not automatic quality
improvements. Choose only the capabilities needed for the task. See the
[stroke-dynamics](../markmaking/stroke-dynamics.md) and
[broad-graphite](../markmaking/broad-graphite.md) leaves for authoring limits.


## Agent-facing handoff and recovery

### Compare independent edits

Use `fork_session` to branch a live drawing into a new or empty directory separate
from the source. This works before or after inspection, with or without layers.
For a saved drawing, resume the original checkpoint with its evidence in place first.

```python
from img2drawing.session import fork_session

candidate = fork_session(session, "candidate")
candidate.render_final("candidate/before.png")
# Apply edits to candidate, inspect again and compare with the unchanged session.
```

The fork retains the session ID, active cursor, redo history, inspection records and
their named sheet artifacts. It verifies the new checkpoint by resuming it.
`DrawingSession.resume(..., output_dir=...)` expects evidence already at that
location. It does not copy files. Forking skips unrelated files, requires direct
paths without symlinks and refuses to overwrite existing files.

The original reference stays external. For an identical copy at another path,
pass `subject=...`. Supply the same reference when reopening an observed fork.
Inspection sheets and overlays can include the reference image. Keep them private
when the source is private.

### Package a handoff

When the user needs the project, put the authored script(s), session checkpoint, reference
location, outputs, environment/dependency instructions and replay manifest together in a
discoverable project directory. Document commands from the stated working directory, and test
them when feasible. Do not imply that a PNG alone contains the drawing history.

Use a fresh output folder when upgrading an older replay that lacks managed file hashes.
A new export stages its files and verifies the GIF before publishing the manifest last.
Only unchanged files identified by the previous manifest can be replaced or pruned.
`clean=False` retains unused managed files. An aborted export can still warm the cache.
If a device failure interrupts publication, preserve any remaining `.img2drawing-publish`
directory for recovery. Export to a new location while inspecting the previous bundle.

If the Fast GIF's global palette fails final-frame fidelity, export retries with local frame
palettes under the persisted profile and the same tolerance. If that fails, report the error
and use `session.render_final()` for an independent PNG at a new location.

For long exports, pass `progress=callback` to `session.export_timelapse()`. The callback
receives dictionaries with `phase` (`render`, `encode`, `verify`, or `retry`) and `completed`/`total` sampled
frames. Callbacks execute synchronously while the session is locked; use them for reporting,
not session mutation. Exceptions in the callback abort the export.


## Memory-bounded palette recovery

If FFmpeg's global-palette fast GIF fails final-frame fidelity, the exporter
re-reads the exact delta pack and encodes each frame with its own local palette.
The decoder, quantizer, and GIF writer consume **one frame at a time**; they do
not retain a list of decoded or indexed frames and do not spool a PNG sequence.
The canonical GIF writer also streams its input PNG frames. The staged GIF is verified against the independent
canonical final PNG using the unchanged tolerance and file-size budget before publication.

The manifest's authoritative GIF hash is `gif.sha256`; the fast encoding
record's `gif_sha256` refers to the **same final file**. An unsuccessful FFmpeg
attempt is explicitly kept under `fast.encode.initial_attempt`. Retry time is
included in final encoding and pipeline performance figures.

Progress callbacks report render frames, encode 0→1, verify 0→1 and, when
necessary, retry frames 0→N. A completed retry frame count is not an
all-phases-complete signal; the final verify event closes the operation.

In supported pencil histories, explicit ordered path-lift marks are eligible for Fast replay. The append path
uses the canonical graphite-lifting function; non-append or out-of-layer-order
changes with an active/retired lift conservatively recomposite the full canvas
from cached graphite patches in canonical order. This preserves pixels but can
increase editing/replay cost. Legacy unmarked raw erasers remain ineligible.

Pressure-shaped lift and contact-width variants have not completed independent visual
acceptance or large-session performance gates.

## Exact local preview between edits

Use `img2drawing.inspection.DrawingPreview` to see the current drawing at the session's
output resolution. Keep one view open while correcting a small area. The box uses integer
output pixels and excludes its right and bottom edges. Multiply canvas coordinates by
`session.render_profile.output_scale` when needed.

```python
from img2drawing.inspection import DrawingPreview

with DrawingPreview(session) as view:
    with view.image((0, 0, 256, 256)) as detail:
        detail.save("detail.png")
    # Edit the session, then request the same box to refresh changed pixels.
    with view.image((0, 0, 256, 256)) as revised:
        revised.save("revised.png")
    print(view.last_update)
```

Use an in-bounds box or omit it for the whole page. Each result is a caller-owned RGBA
image. The view retains at most one viewport, up to 32 MiB of pixels and 16,384 mark
digests with bounds. `max_cache_bytes=0` disables retention. Temporary mark patches and
full-page fallback renders can require more memory.

`last_update["mode"]` reports `region` for a fresh view, `dirty` for a changed area,
`reuse` for unchanged pixels, or `canonical` for a full render and crop. Graphite-only
and ink-only pages support local recomposition, including neutral layer conversions.
Isolated layers, interleaved media, legacy spatial erasers and unverified resampling
backends use the canonical path. Preview writes no session evidence. Return to the whole
drawing and use fresh `session.inspect()` evidence before finishing.

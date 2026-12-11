# Value, edge, and graphite

Read the whole at delivery size. Choose one mismatch, two nearby anchors and
one relationship to protect, such as a thin light between two dark forms.
Zoom in to locate its owner. Repair displaced geometry before changing value.

## Value

Group large value families before texture. Preserve reserved lights inside darker masses
instead of erasing them back after indiscriminate fill. A value region should correspond to
an observed or intentionally declared region, not a cloud of independent dark strokes.

## Edge

Use harder edges where the subject shows a decisive boundary or contact and softer edges
where form turns, atmosphere, hair, or material calls for a transition. Edge hierarchy
should agree with overlap and depth.

## Graphite marks

Vary pressure and width according to function. Construction can remain lighter; decisive
contour/contact may carry more weight; accents should be selective. Do not simulate
fidelity by scribbling many identical dark strokes over a weak boundary.

When value obscures shape, repair shape first, then rebuild the value region.

## Local value continuity

An area-average value or total coverage cannot show whether a turning plane has acquired
unobserved alternating bright and dark bands. When the whole-form read suggests this problem,
select an ordered chain of small visible patches along the same observed plane or clump.
Keep the correspondence explicit, including independently selected subject and canvas boxes.
Compare the direction and magnitude of adjacent changes. If an interior patch
darkens because a contour entered it, resample inside the plane and check the
contour separately. Preserve genuine highlights, shadow boundaries and occlusions.

```python
from img2drawing.inspection import TonalPatch, inspect_tonal_patches

# Choose actual subject/canvas rectangles yourself, in order along the observed form.
patches = [TonalPatch(label, subject_box, canvas_box) for label, subject_box, canvas_box in observed_patches]
report = inspect_tonal_patches(session, patches, cursors=[before_cursor, after_cursor])
```

The boxes are (left, top, right, bottom), in original subject and unscaled canvas pixels.
Use 2–64 unique labels, 1–8 distinct valid cursors, and optionally a declared deadband
(default 8/255). The report gives per-patch mean and 10/50/90 percentiles, adjacent signed
changes, opposite directions, total absolute adjacent variation, and direction reversals
(ignoring deadband-flat steps). The chain summary is equally weighted by patch, not image area.
Reference values are grayscale darkness; drawing values are relative to blank paper. The
inspection is read-only, with existing verified render-cache semantics. For saved PNG-only
comparisons use `compare_tonal_patches(subject, drawing, paper, patches, output_scale=1)`;
it explicitly reports unverified external image provenance. Neither function certifies a
likeness, assigns a correction, authorizes pixel copying, or issues an artistic PASS.

On a smooth observed plane, reopen invented ribbon-like marks instead of darkening the
whole region to reach a mean. Rebuild the underlying value family with explicitly authored
light, controlled deposits and preserve actual soft turns. Use selective stronger contact
only where an observed boundary warrants it; render and reassess both the local chain and
whole form. Route material defects through the existing markmaking residual path only if
correctly placed explicit strokes still fail the intended contact.

## Inspect a turning value family in two directions

When a broad turning surface reads flat or tubular, inspect an across-form patch chain at a
representative visible section and a separate along-form chain through successive visible
sections. Choose corresponding patches yourself; include a light-facing plane, turn and
shadow only where actually visible, and distinguish a contact shadow at an overlap from a
soft form turn. Do not force a symmetric or fixed number of bands. Use the existing
`inspect_tonal_patches` separately on each chain at the same before/after cursors. Check
relative value order and unexpected reversals in both directions; also inspect the boundary
ownership and whole-form read at the requested output scale. A smooth single chain or a
stronger highlight does not compensate for a missing turn or an invented overlap.

If the wide dark family fails, preview retirement and replacement of that family with
explicit strokes of controlled width, density and pressure. Reserve the larger light plane
first; add a local lift only for an observed narrow residual light. Do not repair a flat
volume by adding more bright marks to its center.

## Keeping broad pencil marks light

On default Pencil v11 a broad mark can stay dark even at very low opacity.
Check a few actual contacts before extending them across a lit plane. If their
cores merge, [compare a lighter family](#compare-a-broad-pencil-family) or
retire excess overlap. Watch for gaps where the pressure falls away.

For a **new session only**, consider the optional
[opacity-normalized profile](../output/render-profile-and-replay.md#explicit-opacity-normalized-contact-profile)
when light deposits need finer control. Calibrate again on its paper. Keep the
requested style and the bound profile throughout editing, inspection and replay.

## Reserve narrow light intervals before rebuilding dark marks

For a narrow light edge on a dark plane, explicitly decide which visible light interval
belongs to the object, and where the surrounding graphite contacts must stop. Work in
small reviewed value families. Broad pressure troughs around thin hardware can
break a continuous plane into alternating cells.
Wide rounded strokes across adjacent bays may produce isolated oval shadows; fine adjacent
marks can retain a brighter seam but may introduce coarse repetitive texture. Neither is
a universal material recipe. Use a local three-patch comparison (light center and the two
adjacent dark shoulders) plus a whole-plane reading; high contrast alone is not a pass.
If changing the family, preview retirement and explicit new marks together using the
mixed stroke-edit batch. Reject candidates that erase ownership edges, cross occluders,
create false bright gaps, or replace continuous dark tone with mechanical striping.

For thin light hardware or reflected hair highlights, an alternative to leaving
white gaps between graphite strokes is an explicitly observed ordered lift
through the opt-in normalized profile. Construct a coherent dark mass with
strokes aligned to the material/form, then use small reviewed eraser paths
(see stroke dynamics). Prefer a restrained value family over a repetitive
cross-grain hatch; do not infer an unobserved line, treat the whole plane as a
uniform raster fill, or use strong lifts as a substitute for correct geometry.
Inspect both contact ends and surviving marks. If rounded ends create scallops,
reconsider the contact paths and soften their contribution rather than outlining
every endpoint. A bright highlight alone does not certify natural form.

### Compare explicit tonal alternatives without applying them

For a referenced session, `img2drawing.authoring.inspect_tonal_proposals` compares
each named alternative independently against the same paper, current drawing,
reference and patch chains. Use stroke edit mappings (`edits`, `retire_ids`,
`additions`, `erasures`) or a prepared `ElementEditProposal` per name. A single
comparison can include both. See the [runnable mixed example](../api/layers-and-exchange.md#compare-tonal-edits).

Use 1–4 alternatives, 1–8 chains, up to eight optional `TonalAreaPlan` objects
and a fresh directory. Budget `(alternatives + 2) × width × height ×
(output_scale × supersample)²` against `max_pixel_work` (default 100,000,000).
The helper returns preview images, receipts, chain relations and area changes
without ranking or applying edits. A lighter patch could also mean white ink
covered a mark. Check the actual action and visible boundary.

For a side-by-side sheet, optionally pass `review_patches` as a list or tuple
of 1–4 distinctly labeled `TonalPatch` pairs. Use subject pixels and unscaled
canvas coordinates. Let the detail boxes include neighboring forms while the
measured patches stay inside each plane.

Open `report["comparison"]["image"]`. Read the reference, unchanged page
and previews across the top, then each detail row. Numbers follow `edit_order`
and `detail_order` in the same record. Check exact edges in the native PNGs.
The sheet includes the reference, so handle it with the same privacy as the subject.

Compare the previews at page size. Keep the original if neither option helps.
For stroke mappings, apply the chosen exact batch with the preview cursor,
state and action digest guards. For prepared edits, pass the original proposal
to `apply_element_edits`. Reinspect the full page after applying.

### Compare a broad pencil family

This runnable swatch makes its own reference. Two wide strokes overpower
a short accent. Try reducing opacity alone, then compare a second preview
with narrower contact and lighter pressure. In real work choose the marks,
pressure samples and boxes from the observed form. Inspect all four columns
before deciding whether to apply an edit.

```python
# graphite-turn-comparison
from pathlib import Path
from tempfile import mkdtemp
from img2drawing import DrawingIntent, DrawingSession, ReferenceAuthority, RenderProfile
from img2drawing.authoring import StrokeEdit, apply_stroke_edits, inspect_tonal_proposals
from img2drawing.inspection import TonalPatch

out = Path(mkdtemp())
profile = RenderProfile.canonical(96, 64)
paths = {"turn": ((24, 9), (38, 21), (43, 32), (42, 41), (32, 54)),
         "shade": ((40, 20), (44, 25), (46, 32), (45, 40), (41, 47))}

def swatch(s, width, pressure, opacity):
    oid = s.observe("Pale turn left of a short dark contact")
    for name, points in paths.items():
        s.draw(points, stroke_id=name, role="value", tool="continuous_pencil",
               grade="4B", pressure=pressure, observation_id=oid,
               tool_overrides={"width": width, "opacity": opacity})
    s.draw(((63, 24), (66, 32), (64, 39)), stroke_id="contact", observation_id=oid,
           pressure=(.6, .9, .6), tool="continuous_pencil", grade="4B",
           tool_overrides={"width": 8, "opacity": .85})

ref = DrawingSession.create(
    canvas=(96, 64), output_dir=out / "ref", render_profile=profile,
    intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"),
    reference_authority=ReferenceAuthority.imaginative(("A soft turn and a dark accent",)),
)
swatch(ref, 16, (.01, .17, .34, .15, .01), .008)
ref.render_final(out / "ref.png")
s = DrawingSession.create(subject=out / "ref.png", output_dir=out / "work",
                          render_profile=profile)
swatch(s, 22, (.1, .42, .76, .31, .09), .5)
review = dict(reason="Lighten both marks and keep contact",
              observation_id=s.observe("The turn is darker than the accent"))

def family(pressure=None, **material):
    edits = [StrokeEdit(name, s.current_stroke(name).points, pressure=pressure,
                        material_overrides=material) for name in ("turn", "shade")]
    return {"edits": edits}

options = {"opacity": family(opacity=.008),
           "release": family(pressure=(.01, .17, .34, .15, .01), width=16, opacity=.008)}
patches = [TonalPatch(label, box, box) for label, box in (
    ("paper", (18, 30, 24, 34)), ("turn", (41, 30, 44, 34)),
    ("shade", (45, 30, 48, 34)), ("contact", (64, 30, 67, 34)))]
detail = TonalPatch("overlap", (28, 18, 72, 48), (28, 18, 72, 48))
report = inspect_tonal_proposals(s, options, {"across": patches}, out / "choices",
                                 review_patches=(detail,), **review)
print(report["comparison"]["image"], report["comparison"]["edit_order"])
views = {"unchanged": report["baseline"]}
views.update({name: item["chains"] for name, item in report["proposals"].items()})
for name, chains in views.items():
    print(name, [round(p["drawing"]["mean_darkness"], 3) for p in chains["across"]["patches"]])

chosen = "release"  # Fixed for this swatch. Choose None to keep the current drawing.
if chosen is not None:
    preview = report["proposals"][chosen]["preview"]
    apply_stroke_edits(s, **options[chosen], **review,
                       expected_cursor=preview["base_cursor"],
                       expected_state_hash=preview["base_state_hash"],
                       expected_action_digest=preview["action_digest"])
    checked = s.render_final(out / "after.png")
    assert checked.pixel_sha256 == preview["pixel_sha256"]
s.inspect(supersample=profile.supersample)
```

Here the opacity-only preview still competes with the accent. The second
preview leaves a pale turn and preserves the dark contact. Check for an
unwanted seam on the actual page even when the patch values look right.

## Strip inspection of repeated tonal bands

When stripes or abrupt stroke shoulders recur within one visibly continuous plane,
choose matching subject and canvas rectangles spanning that plane, excluding true
boundaries. `TonalBandProbe(label, subject_box, canvas_box, axis="x", bins=16)` divides
them into explicit equal-width vertical strips (use `axis="y"` for horizontal strips).
`inspect_tonal_bands(session, probe, cursors=..., cached_renders=...)` uses the same
canonical patch inspection and validated cached renders. `probe.patches()` can also
be passed as a chain to `inspect_tonal_proposals`; `probe.summarize(chain_result)`
then reports local turns, absolute second differences and unmatched turn positions.
This avoids hand-defining dozens of adjacent boxes, not the duty to identify a form.
An unmatched turn may reflect incorrect registration, a true fold, or a misplaced
highlight. Treat the quantities as diagnostic evidence, not a loss to minimize, and
review the actual image before committing a replacement family. Do not erase real
folds merely to flatten the measured signal. For oblique or curving planes choose
explicit TonalPatch chains instead of an axis-aligned strip probe.

## Inspect selected contact overlap

When strip evidence suggests a false rail or gap, use `inspect_contact_overlap` from
`img2drawing.inspection` with 2–12 **current graphite stroke IDs**, a canvas box,
`axis="x"` or `"y"` and 4–64 bins. Match the box and strip direction to the existing
TonalBandProbe. The runtime builds isolated canonical supersampled deposit patches
with the persisted profile; reports coverage, multiple-contact fractions, pair overlap
and analytical alpha union. It ignores unselected strokes and ordered lifts; it is
not final color, inferred causal attribution, or an overlap target. Preserve observed
folds, compare the whole form, and preview an explicitly authored replacement before
accepting a change. An optional raster-work budget bounds inspection size.

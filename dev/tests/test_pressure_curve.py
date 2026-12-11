"""Artist-selected corners and narrow pressure accents on explicit strokes."""

import math

from PIL import Image
import pytest

from img2drawing import DrawingIntent, DrawingSession, ReferenceAuthority, RenderProfile
from img2drawing.authoring import pressure_along_path, retune_stroke, sample_pressure_curve


ANCHORS = ((5, 30), (84, 30), (85, 31), (86, 21))
KNOTS = ((0, .1), (.215, .1), (.23, .95), (.245, .1), (1, 0))


def test_short_turn_and_pressure_peak_survive_coarse_spacing():
    length = 79 + math.sqrt(2) + math.sqrt(101)
    for spacing in (.7, 3, 100):
        pts, pressures = sample_pressure_curve(
            ANCHORS, pressure_knots=KNOTS, corners=(1, 2), spacing=spacing)
        assert pts[0] == ANCHORS[0] and pts[-1] == ANCHORS[-1]
        assert all(pts.count(a) == 1 for a in ANCHORS)
        assert all(0 < math.dist(a, b) <= spacing + 1e-12 for a, b in zip(pts, pts[1:]))
        assert max(x for x, y in pts) == 86
        assert max(pressures) == .95
        assert pts[pressures.index(.95)] == pytest.approx((5 + .23*length, 30))
        assert pressures == pytest.approx(pressure_along_path(pts, KNOTS))


def test_symmetric_peak_and_taper_resolve_to_one_apex():
    anchors = ((0, 40), (60, 0), (120, 40))
    knots = ((0, 0), (.5, 1), (1, 0))
    pts, p = sample_pressure_curve(anchors, pressure_knots=knots)
    assert pts[p.index(1)] == anchors[1]
    assert p[0] == p[-1] == 0
    assert min(math.dist(a, b) for a, b in zip(pts, pts[1:])) > .1
    assert p == pytest.approx(p[::-1])
    assert (pts, p) == sample_pressure_curve(anchors, pressure_knots=knots)


def test_corner_isolates_incoming_spline_from_outgoing_changes():
    anchors = ((0, 24), (11, 20), (25, 15), (29, 30), (31, 11))
    def incoming(tip):
        pts, p = sample_pressure_curve((*anchors[:3], *tip), corners=[2],
                                       pressure_knots=[(0, .5), (1, .5)])
        assert set(p) == {.5}
        return pts[:pts.index(anchors[2])+1]
    assert incoming(anchors[3:]) == incoming([(46, 4)])


def test_centripetal_interpolation_on_uneven_straight_intervals():
    anchors = [(0, 5), (90, 5), (91, 5), (92, 5)]
    pts, p = sample_pressure_curve(anchors, pressure_knots=((0, 0), (1, 1)))
    assert all(a[0] < b[0] for a, b in zip(pts, pts[1:]))
    assert all(anchor in pts for anchor in anchors)
    assert p == pytest.approx([x/92 for x, y in pts])


@pytest.mark.parametrize("options", [
    {"anchors": [(0, 2), (0, 2)]}, {"anchors": [(0, 2), (float("nan"), 2)]},
    {"anchors": [(i, i) for i in range(1025)]},
    {"corners": [0]}, {"corners": [3]}, {"corners": [True]}, {"corners": [1, 1]},
    {"pressure_knots": [(0, 0), (.4, 1), (.4, 0), (1, 0)]},
    {"pressure_knots": [(0, .1), (1, 1.1)]},
    {"spacing": True}, {"spacing": 0}, {"spacing": float("inf")}, {"spacing": 1e-320},
    {"tolerance": 0}, {"tolerance": float("nan")},
])
def test_reject_invalid_curve(options):
    with pytest.raises(ValueError):
        sample_pressure_curve(**{"anchors": ANCHORS, "pressure_knots": KNOTS, **options})


def test_combined_sample_limit_includes_pressure_events():
    anchors = ((0, 0), (16383, 0))
    pts, _ = sample_pressure_curve(anchors, pressure_knots=((0, 1), (1, 1)), spacing=1)
    assert len(pts) == 16384
    with pytest.raises(ValueError, match="sample budget"):
        sample_pressure_curve(anchors, pressure_knots=((0, 1), (.5, .2), (1, 1)), spacing=1)


@pytest.mark.parametrize("mixed", [False, True])
def test_pressure_curve_preserves_explicit_samples_and_replay(tmp_path, mixed):
    size = (120, 72)
    factory = RenderProfile.mixed_media if mixed else RenderProfile.canonical
    s = DrawingSession.create(
        canvas=size, output_dir=tmp_path / "native",
        reference_authority=ReferenceAuthority.imaginative(("inclined seam with a turn",)),
        intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"),
        render_profile=factory(*size),
    )
    oid = s.observe("Turn at the third anchor then release")
    points, pressure = sample_pressure_curve(
        [(8, 48), (30, 20), (62, 13), (85, 43), (112, 52)],
        corners=(2,), pressure_knots=[(0, .2), (.3, .85), (.85, .6), (1, 0)])
    sid = s.draw(points, pressure=pressure, tool="continuous_pencil", observation_id=oid)
    retune_stroke(s, sid, reason="give the seam more weight", tool_overrides={"width": 5})
    actual = tmp_path / "actual.png"
    s.render_final(actual)
    reopened = DrawingSession.resume(s.checkpoint_path)
    stroke = reopened.current_stroke(sid)
    assert tuple(stroke.points) == points
    assert stroke.pressure_authored and tuple(stroke.pressure) == pressure
    replay = reopened.export_timelapse(tmp_path / "replay", backend="canonical")
    with Image.open(actual) as before, Image.open(replay.final_path) as after:
        assert before.convert("RGBA").tobytes() == after.convert("RGBA").tobytes()
        assert before.convert("L").getextrema()[0] < 230

"""Synthetic controls for a development probe. No geometric or artistic verdict."""
import json

import pytest
from img2drawing.inspection import Registration
from img2drawing.observation import Landmark, LandmarkSet
from dev.benchmarks.drawing_quality.separation import compare_projected_gap


def points(space, *, size=(100, 100), visibility="observed", **changes):
    coords = dict(a=(1, 3), b=(41, 3), p=(8, 10), q=(8, 13))
    coords.update(changes)
    return LandmarkSet(space, size, tuple(
        Landmark(name, xy, "manual control", visibility if name == "q" else "observed")
        for name, xy in coords.items()))


def compare(ref, draw, **changes):
    args = dict(registration=Registration.identity(ref.size), axis=("a", "b"),
                pair=("p", "q"), normalizer=("a", "b"))
    args.update(changes)
    return compare_projected_gap(ref, draw, **args)


@pytest.mark.parametrize("gap", [3, 0, -3])
def test_signed_order_and_tangential_shift(gap):
    ref = points("subject")
    before = ref.to_dict()
    result = compare(ref, points("canvas", q=(10, 10+gap)))
    assert result.value["drawing"] == {"normal_px": gap, "along_px": 2}
    assert result.value["normalized_normal_delta"] == pytest.approx((gap-3)/40)
    assert result.provenance["artistic_verdict"] == "NOT_EVALUATED"
    json.dumps(result.to_dict(), allow_nan=False)
    assert before == ref.to_dict()


def test_rotation_and_translation_are_distinct():
    ref = points("subject")
    moved = points("canvas", a=(6, 5), b=(46, 5), p=(13, 12), q=(13, 15))
    assert compare(ref, moved).value["delta"] == {"normal_px": 0, "along_px": 0}
    reversed_view = points("canvas", a=(41, 3), b=(1, 3))
    result = compare(ref, reversed_view).value
    assert abs(result["axis_delta_degrees"]) == 180
    assert result["drawing"]["normal_px"] == -3


def test_anisotropic_mapping_precedes_projection():
    ref = points("subject", b=(41, 33))
    draw = points("canvas", size=(200, 100), a=(2, 3), b=(82, 33), p=(16, 10), q=(16, 13))
    result = compare(ref, draw, registration=Registration.fit(ref.size, draw.size, mode="stretch"))
    assert result.value["delta"] == {"normal_px": 0, "along_px": 0}


@pytest.mark.parametrize("visibility", ["uncertain", "inferred"])
@pytest.mark.parametrize("side", ["subject", "canvas"])
def test_require_both_visible(visibility, side):
    args = {side: {"visibility": visibility}}
    with pytest.raises(ValueError, match="observed"):
        compare(*(points(view, **args.get(view, {})) for view in ("subject", "canvas")))


@pytest.mark.parametrize("params", [
    {"pair": ("p", "p")}, {"pair": "pq"}, {"axis": ("a",)},
    {"registration": Registration((100,100),(100,100), offset=(-3,0))},
    {"registration": Registration.identity((10,10))}])
def test_bad_correspondence(params):
    with pytest.raises(ValueError):
        compare(points("subject"), points("canvas"), **params)


def test_collapsed_span_or_axis_rejected():
    with pytest.raises(ValueError):
        compare(points("subject", q=(8, 10)), points("canvas"), normalizer=("p","q"))
    with pytest.raises(ValueError):
        compare(points("subject"), points("canvas", b=(1, 3)))

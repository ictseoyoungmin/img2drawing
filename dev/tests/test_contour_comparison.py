"""Hand-placed visible interval measurements in canvas space."""
import json
import math

import pytest
from img2drawing.inspection import Registration
from img2drawing.observation import Landmark, LandmarkSet, compare_contours


def marks(space, coords, size=(120, 100), uncertain=None):
    return LandmarkSet(space, size, tuple(
        Landmark(n, p, "visible rim", "uncertain" if n == uncertain else "observed")
        for n, p in coords.items()))


straight = {"a": (10, 20), "b": (90, 20)}
subject = marks("subject", straight)
canvas = marks("canvas", straight)
identity = Registration.identity(subject.size)


def check(ref=subject, drawing=canvas, **options):
    args = dict(registration=identity, reference_labels=["a", "b"],
                drawing_labels=["a", "b"], normalizer=("a", "b"), samples=5)
    return compare_contours(ref, drawing, **{**args, **options})


def test_translation_is_separate_from_change_of_bow():
    m = check(drawing=marks("canvas", {"a":(13,24), "b":(93,24)}))
    assert m.value["rms_px"] == m.value["max_distance_px"] == 5
    assert m.value["normalized_rms"] == 5/80
    assert m.value["max_abs_bow_px"] == 0
    assert m.value["samples"][2]["normal_px"] == 4
    assert json.loads(json.dumps(m.to_dict(), allow_nan=False))["provenance"]["inference"] is False


def test_sampling_measures_between_matching_ends_at_independent_arc_lengths():
    draft = marks("canvas", {"a":(10,20), "middle":(50,10), "b":(90,20)})
    row = check(drawing=draft, drawing_labels=("a","middle","b")).value
    assert row["max_abs_bow_px"] == 10 and row["max_abs_bow_index"] == 2
    assert row["samples"][2]["bow_px"] == -10
    assert row["samples"][3]["actual"] == [70,15]
    assert row["rms_px"] == pytest.approx(math.sqrt(30))
    assert row["drawing_length_px"] > row["reference_length_px"]
    reverse = check(drawing=draft, reference_labels=("b","a"),
                    drawing_labels=("b","middle","a")).value
    assert reverse["samples"][2]["bow_px"] == 10


def test_registered_contours_allow_different_sample_density():
    view = Registration.fit((120,100),(240,300),mode="stretch")
    ref = marks("subject", {"a":(10,20),"corner":(10,60),"b":(70,60)})
    image = marks("canvas", {"a":(20,60),"mid":(20,120),"k":(20,180),
                             "b":(140,180)}, size=(240,300))
    row = check(ref,image,reference_labels=("a","corner","b"),
                drawing_labels=("a","mid","k","b"),registration=view).value
    assert row["max_distance_px"] == 0
    assert row["normalizer_px"] == pytest.approx(math.hypot(120,120))


@pytest.mark.parametrize("kwargs", [
    {"samples":2},{"samples":1026},{"samples":True},{"samples":3.5},
    {"reference_labels":"ab"},{"drawing_labels":["b","a"]},
    {"reference_labels":["a","a","b"]},{"normalizer":("a","a")},
    {"registration":Registration.identity((121,100))},
    {"registration":Registration((120,100),(120,100),offset=(-20,0))},
    {"drawing":marks("canvas",straight,uncertain="b")},
    {"drawing":marks("canvas",{"a":(0,0),"b":(0,0)})},
    {"ref":marks("subject",{"a":(1,1),"b":(1,1)})},
    {"drawing":marks("canvas",{"a":(10,20),"m":(12,20),"b":(10,20)}),
     "drawing_labels":["a","m","b"]},
])
def test_rejects_ambiguous_or_unbounded_intervals(kwargs):
    with pytest.raises(ValueError):
        check(**kwargs)

"""Development-only projected gaps between explicitly observed, ordered anchors."""

from math import dist, isfinite

from img2drawing.inspection import Measurement
from img2drawing.observation import compare_axes


def compare_projected_gap(reference, drawing, *, registration, axis, pair, normalizer):
    """Report directed separation in screen space, with no contact inference.

    Axis and pair labels keep their order in each view. Axis tilt is reported
    independently since reversing the axis also changes the sign of the gap.
    """
    def labels(names):
        if (not isinstance(names, (tuple, list)) or len(names) != 2
                or not all(isinstance(n, str) and n.strip() for n in names)
                or names[0] == names[1]):
            raise ValueError("two distinct, ordered labels required")
        return tuple(names)

    axis, pair, normalizer = map(labels, (axis, pair, normalizer))
    angle = compare_axes(reference, drawing, registration=registration,
                         axis=axis, directed=True)

    def mapped(name):
        p = registration.map_subject_to_canvas(reference.observed(name))
        if not all(0 <= x <= limit for x, limit in zip(p, drawing.size)):
            raise ValueError("mapped anchor outside canvas")
        return p

    span = dist(*(mapped(n) for n in normalizer))
    if not isfinite(span) or span <= 0:
        raise ValueError("a nonzero mapped reference span is required")

    def offsets(get):
        a, b, p, q = (get(n) for n in (*axis, *pair))
        length = dist(a, b)
        if not isfinite(length) or length <= 0:
            raise ValueError("axis has no direction")
        tx, ty = ((v-u)/length for u, v in zip(a, b))
        dx, dy = q[0]-p[0], q[1]-p[1]
        return {"normal_px": tx*dy-ty*dx, "along_px": tx*dx+ty*dy}

    expected, actual = offsets(mapped), offsets(drawing.observed)
    delta = {key: actual[key]-value for key, value in expected.items()}
    scaled = delta["normal_px"]/span
    if not all(map(isfinite, [scaled, *delta.values()])):
        raise ValueError("nonfinite separation")
    return Measurement(
        "projected_gap", {"reference": expected, "drawing": actual, "delta": delta,
                          "normalizer_px": span, "normalized_normal_delta": scaled,
                          "axis_delta_degrees": angle.value["signed_delta_degrees"]},
        "canvas", {"axis": list(axis), "pair": list(pair), "normalizer": list(normalizer),
                   "registration": registration.to_dict()},
        {"operation": "explicit transverse and tangential separation", "inference": False,
         "artistic_verdict": "NOT_EVALUATED"},
    )

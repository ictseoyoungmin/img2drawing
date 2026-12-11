"""Compare a single visible contour between two independently marked images."""
from __future__ import annotations

from bisect import bisect_right
import math
from typing import Sequence

from ..inspection import Measurement, Registration
from .landmarks import LandmarkSet, _mapped, _registered, _segment


def _labels(names):
    if isinstance(names, (str, bytes)) or not isinstance(names, Sequence) or not 2 <= len(names) <= 256:
        raise ValueError("select 2 to 256 ordered contour landmarks")
    names = tuple(names)
    if any(not isinstance(n, str) for n in names) or len(set(names)) != len(names):
        raise ValueError("contour labels must be distinct strings")
    return names


def _distances(points):
    distances = [0.0]
    for a, b in zip(points, points[1:]):
        nxt = distances[-1] + math.dist(a, b)
        if not math.isfinite(nxt) or nxt <= distances[-1]:
            raise ValueError("each contour interval must have positive finite length")
        distances.append(nxt)
    if points[0] == points[-1]:
        raise ValueError("compare an open visible interval with separate endpoints")
    return distances


def _at(points, distances, fraction):
    d = fraction * distances[-1]
    i = min(len(points) - 2, bisect_right(distances, d) - 1)
    a, b = points[i:i+2]
    t = (d - distances[i]) / (distances[i+1] - distances[i])
    return tuple((1-t)*x + t*y for x, y in zip(a, b))


def compare_contours(reference: LandmarkSet, drawing: LandmarkSet, *,
                     registration: Registration, reference_labels: Sequence[str],
                     drawing_labels: Sequence[str], normalizer: Sequence[str],
                     samples: int = 33) -> Measurement:
    """Measure two open polylines at equal fractions of their own projected lengths.

    End labels must match in both sets, in order. Interior samples need no one-to-one
    pairing. Signed offsets use the reference chord normal (-dy, dx) in screen axes.
    Bow subtracts the linear interpolation of endpoint offsets. It describes the
    part of the transverse error that moving the two ends alone cannot explain.
    The operator identifies a single uninterrupted, visible edge on each image.
    """
    _registered(reference, drawing, registration)
    ra, da = _labels(reference_labels), _labels(drawing_labels)
    if (ra[0], ra[-1]) != (da[0], da[-1]):
        raise ValueError("use matching endpoint labels in the same direction")
    if type(samples) is not int or not 3 <= samples <= 1025:
        raise ValueError("samples must be an integer from 3 to 1025")
    _segment(reference, normalizer)
    span = math.dist(*(_mapped(reference, n, registration) for n in normalizer))
    if not math.isfinite(span) or span <= 0:
        raise ValueError("normalizer must have positive finite length")
    expected = [_mapped(reference, n, registration) for n in ra]
    actual = [drawing.observed(n) for n in da]
    if any(not (0 <= x <= reference_limit) for p in expected
           for x, reference_limit in zip(p, drawing.size)):
        raise ValueError("registered reference interval falls outside the canvas")
    er, ar = _distances(expected), _distances(actual)
    chord = math.dist(expected[0], expected[-1])
    nx = (expected[0][1] - expected[-1][1]) / chord
    ny = (expected[-1][0] - expected[0][0]) / chord
    rows = []
    for i in range(samples):
        t = i / (samples - 1)
        p, q = _at(expected, er, t), _at(actual, ar, t)
        dx, dy = q[0]-p[0], q[1]-p[1]
        rows.append({"fraction": t, "expected": list(p), "actual": list(q),
                     "delta": [dx, dy], "distance_px": math.hypot(dx, dy),
                     "normal_px": nx*dx + ny*dy})
    start, end = rows[0]["normal_px"], rows[-1]["normal_px"]
    for row in rows:
        t = row["fraction"]
        row["bow_px"] = row["normal_px"] - ((1-t)*start + t*end)
    worst = max(range(samples), key=lambda i: rows[i]["distance_px"])
    bend = max(range(samples), key=lambda i: abs(rows[i]["bow_px"]))
    rms = math.hypot(*(row["distance_px"] for row in rows)) / math.sqrt(samples)
    normalized = rms / span
    if not math.isfinite(normalized):
        raise ValueError("normalizer too small for a finite comparison")
    return Measurement("contour_comparison", {
        "reference_length_px": er[-1], "drawing_length_px": ar[-1],
        "normalizer_px": span, "rms_px": rms, "normalized_rms": normalized,
        "max_distance_px": rows[worst]["distance_px"], "max_distance_index": worst,
        "max_abs_bow_px": abs(rows[bend]["bow_px"]), "max_abs_bow_index": bend,
        "samples": rows,
    }, "canvas", {"reference_labels": list(ra), "drawing_labels": list(da),
                  "normalizer": list(normalizer), "samples": samples,
                  "registration": registration.to_dict()},
        {"operation": "explicit open contours at equal arc fractions", "inference": False})

"""Pin an artist's anchors, corners and pressure events on a single open stroke."""

from __future__ import annotations

from bisect import bisect_left
import math
import sys

from ..core.material import MAX_PATH_POINTS, _number, _points, _sequence
from ..core.pen import MAX_CONTROLS, _flatten_bezier, _pressure_knots


def _controls(anchors, corners):
    """Convert centripetal Catmull–Rom spans to a cubic Bézier chain.

    With parameter steps sqrt(chord length), the shared derivative is the
    sum of the two unit chords times h_left*h_right/(h_left+h_right).
    A corner or endpoint instead uses the one-sided chord on each span.
    """
    lengths = [math.dist(a, b) for a, b in zip(anchors, anchors[1:])]
    steps = [math.sqrt(d) for d in lengths]
    directions = [((b[0]-a[0])/d, (b[1]-a[1])/d)
                  for a, b, d in zip(anchors, anchors[1:], lengths)]
    tangents = {}
    for i in range(1, len(anchors)-1):
        if i not in corners:
            left, right = steps[i-1], steps[i]
            scale = left * right / (left + right)
            tangents[i] = tuple((u+v)*scale for u, v in zip(directions[i-1], directions[i]))

    controls = [anchors[0]]
    for i, h in enumerate(steps):
        chord = tuple(u*h for u in directions[i])
        for j, sign in ((i, 1), (i+1, -1)):
            tangent = tangents.get(j, chord)
            controls.append(tuple(x + sign*h*d/3 for x, d in zip(anchors[j], tangent)))
        controls.append(anchors[i+1])
    return controls


def _align_knots(knots, positions):
    # Summing lengths on either side of a symmetric apex can put the .5
    # event a few ulps away from its vertex. Emit one exact apex in that case.
    aligned = []
    for t, p in knots:
        i = bisect_left(positions, t)
        if i:
            nearest = min(positions[i-1:i+1], key=lambda s: abs(t-s))
            if abs(t-nearest) <= 16*math.ulp(1.):
                t = nearest
        if aligned and t <= aligned[-1][0]:
            raise ValueError("pressure knots are too close to resolve")
        aligned.append((t, p))
    return aligned


def _sample(vertices, knots, spacing):
    distances = [0.]
    for a, b in zip(vertices, vertices[1:]):
        distances.append(distances[-1] + math.dist(a, b))
    total = distances[-1]
    if total / spacing > MAX_PATH_POINTS - 1:
        raise ValueError("pressure curve sample budget exceeded")
    positions = [s / total for s in distances]
    if any(a >= b for a, b in zip(positions, positions[1:])):
        raise ValueError("pressure curve has an unresolved interval")
    knots = _align_knots(knots, positions)

    points, pressures = [vertices[0]], [knots[0][1]]

    def extend(b, pb):
        a, pa = points[-1], pressures[-1]
        count = max(1, math.ceil(math.dist(a, b) / spacing))
        if count > MAX_PATH_POINTS - len(points):
            raise ValueError("pressure curve sample budget exceeded")
        for i in range(1, count):
            u = i / count
            points.append((a[0]+(b[0]-a[0])*u, a[1]+(b[1]-a[1])*u))
            pressures.append(pa+(pb-pa)*u)
        points.append(b)
        pressures.append(pb)

    # Walk both ordered sets once. Insert every pressure change before
    # subdividing the remaining straight intervals to the requested spacing.
    j = 1
    for i, t1 in enumerate(positions[1:]):
        a, b = vertices[i], vertices[i+1]
        t0 = positions[i]
        while knots[j][0] < t1:
            t, p = knots[j]
            u = (t-t0)/(t1-t0)
            extend((a[0]+(b[0]-a[0])*u, a[1]+(b[1]-a[1])*u), p)
            j += 1
        if knots[j][0] == t1:
            pressure = knots[j][1]
            j += 1
        else:
            t, p = knots[j-1]
            end, q = knots[j]
            pressure = p + (q-p)*((t1-t)/(end-t))
        extend(b, pressure)
    if any(a == b for a, b in zip(points, points[1:])):
        raise ValueError("pressure curve has an unresolved sample")
    return tuple(points), tuple(pressures)


def sample_pressure_curve(anchors, *, pressure_knots, corners=(), spacing=3.0, tolerance=.15):
    """Return point and pressure tuples for an explicit open graphite path.

    Anchors are ordered canvas (x, y) pairs. Mark hard turns with zero-based
    interior anchor indices in corners. Smooth spans use centripetal Catmull–Rom
    interpolation and adaptive flattening. Each (normalized arc length, pressure)
    knot is sampled exactly on the flattened curve, including tapered endpoints.
    Spacing is a maximum step in logical pixels. Neither spacing nor pressure
    changes the underlying polyline. The session stores only explicit samples.
    """
    anchors = _points(anchors, "curve anchors", MAX_CONTROLS, 2)
    knots = _pressure_knots(pressure_knots)
    turns = _sequence(corners, "corners", len(anchors)-2)
    if (any(type(i) is not int or not 0 < i < len(anchors)-1 for i in turns)
            or len(set(turns)) != len(turns)):
        raise ValueError("corners must be distinct interior anchor indices")
    spacing = _number(spacing, "spacing", math.ulp(0.), sys.float_info.max)
    tol = _number(tolerance, "curve tolerance", .005, 1.)
    vertices = _flatten_bezier(_controls(anchors, set(turns)), tol)
    return _sample(vertices, knots, spacing)

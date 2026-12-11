"""Reproducible graphite workloads. Run the same script against each installed wheel."""
import argparse
import hashlib
import json
import statistics
import time

import numpy
import PIL

from img2drawing import __version__
from img2drawing.core.contact_width import ContactWidthProfile
from img2drawing.core.ir import Stroke, StrokeIR
from img2drawing.render import pencil


CASES = {
    "thin": ((1.2, 2.6, 4.5), "11"),
    "transition": ((5.6, 6.6, 8.8), "11"),
    "wide": ((12., 16., 22.), "11"),
    "wide_v3": ((12., 16., 22.), "11-opacity-normalized-v3"),
}


def sample(widths, version):
    strokes = []
    for i in range(12):
        height = i * 11 + 20
        points = [(10 + j*29, height + ((j*i) % 5 - 2)*.75 + j*j*(.15 if i % 3 else -.145))
                  for j in range(8)]
        state = dict(pressure=.58, hardness=.15+(i % 4)*.27, taper_in=.25,
                     taper_out=(.03, .95, .4)[i % 3], jitter=.04, grain=.45)
        if version.endswith("v3") and i % 2 == 0:
            widths_along_path = ContactWidthProfile(((0, .3), (.5, 1), (1, .7)))
            state["provenance"] = dict(metadata=widths_along_path.metadata())
        strokes.append(Stroke(points, width=widths[i % len(widths)], opacity=.45+i*.04,
                              stroke_id=f"s{i}", pressure=[.2+((j*7+i) % 9)*.08 for j in range(8)],
                              tool_state=state))
    return StrokeIR(240, 160, strokes, {})


def measure(case):
    widths, version = CASES[case]
    ir = sample(widths, version)
    wall, cpu, digests = [], [], set()
    for _ in range(6):
        start, tick = time.perf_counter(), time.process_time()
        with pencil.render_image(ir, supersample=4, renderer_version=version) as image:
            cpu.append(time.process_time() - tick)
            wall.append(time.perf_counter() - start)
            digests.add(hashlib.sha256(image.tobytes()).hexdigest())
    if len(digests) != 1:
        raise RuntimeError(f"{case} produced different pixels across runs")
    return dict(case=case, package=__version__, renderer=version, numpy=numpy.__version__,
                pillow=PIL.__version__, pixel_sha256=digests.pop(), warmup_s=wall[0],
                median_s=statistics.median(wall[1:]), median_cpu_s=statistics.median(cpu[1:]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES)
    args = parser.parse_args()
    for name in [args.case] if args.case else CASES:
        print(json.dumps(measure(name)), flush=True)

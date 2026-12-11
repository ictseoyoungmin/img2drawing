"""Run after installing the package, e.g. python dev/benchmarks/drawing_preview/run.py.

The control and the preview both return an in-memory 256² RGBA crop from
the same 2048² page and session snapshot. Timings exclude authoring and disk
output. Report each sample and verify the entire crop after every revision.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy
import PIL

from img2drawing import DrawingIntent, DrawingSession, ReferenceAuthority, RenderProfile, __version__
from img2drawing.inspection import DrawingPreview
from img2drawing.render import render_image


BOX = (900, 900, 1156, 1156)


def run(root, supersample, edits):
    p = replace(RenderProfile.canonical(2048, 2048), supersample=supersample)
    s = DrawingSession.create(
        canvas=(2048, 2048), output_dir=root, render_profile=p,
        reference_authority=ReferenceAuthority.imaginative(("Grid of short strokes",)),
        intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"),
    )
    s.draw_many([((x, y), (x+27, y+8), (x+50, y+26))
                 for y in range(32, 2048, 128) for x in range(32, 2048, 128)])
    sid = s.draw(((954, 990), (1090, 1017)))
    print(json.dumps(dict(version=__version__, pillow=PIL.__version__, numpy=numpy.__version__,
                          canvas=[2048, 2048], supersample=supersample, marks=257, box=BOX)))
    with DrawingPreview(s) as preview:
        for i in range(edits + 1):
            if i:
                s.replace_stroke(sid, ((954, 990), (1090, 1017 + i % 32)), stroke_id=sid,
                                 reason="Change one endpoint")
            start = perf_counter()
            with render_image(p.prepared_ir(s.current_ir()), **p.renderer_kwargs()) as full:
                expected = full.crop(BOX)
            control = perf_counter() - start
            start = perf_counter()
            with expected, preview.image(BOX) as actual:
                elapsed = perf_counter() - start
                pixels = actual.tobytes()
                if expected.tobytes() != pixels:
                    raise RuntimeError("preview differs from canonical crop")
            print(json.dumps(dict(step=i, control_s=control, preview_s=elapsed,
                                  speedup=control/elapsed, sha256=sha256(pixels).hexdigest(),
                                  **preview.last_update)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supersample", type=int, choices=(2, 4), default=2)
    parser.add_argument("--edits", type=int, default=3)
    args = parser.parse_args()
    with TemporaryDirectory() as root:
        run(Path(root), args.supersample, args.edits)

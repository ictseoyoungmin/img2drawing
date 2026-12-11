"""Run against each installed wheel. Compare frame records and GIFs before timing."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from unittest.mock import patch

import numpy
import PIL
from PIL import Image

from img2drawing import DrawingSession, RenderProfile, __version__
from img2drawing.authoring import InkAction, InkElement, InkPath, apply_ink_actions
from img2drawing.render import mixed, pencil


def _fixture(root):
    reference = root / "ref.png"
    Image.new("RGB", (256, 192), "white").save(reference)
    profile = RenderProfile.mixed_media(256, 192, supersample=2)
    session = DrawingSession.create(subject=reference, output_dir=root / "session",
                                    render_profile=profile)
    oid = session.observe({"fixture": "mixed explicit repeated strokes"})

    def graphite(i):
        x, y = 6 + (i % 9) * 22, 9 + (i // 9) * 16
        return dict(points=[(x, y), (x+17, y+30), (x+26, y+11), (x+40, y+20)],
                    stroke_id=f"g{i}", action_id=f"ga{i}", role="structure",
                    tool="continuous_pencil", grade="4B", pressure=(.43, 1., .76, .36),
                    tool_overrides={"width": 9., "opacity": .83, "jitter": .12},
                    observation_id=oid)

    def ink(i):
        x, y = 6 + (i % 9) * 22, 9 + (i // 9) * 16
        sid = f"i{i}"
        mark = InkPath(((x, y+5), (x+11, y+17), (x+21, y+9)), (.12, 1., .3), .16, 3)
        return InkAction(f"ia{i}", "ink.add", sid, InkElement(sid, mark, "structure", "test"),
                         oid, "explicit mixed synthetic marks", "add")

    for i in range(8):
        session.draw_many([graphite(i * 10 + j) for j in range(10)])
        apply_ink_actions(session, [ink(i * 5 + j) for j in range(5)])
    return session


def measure():
    counts = Counter()

    def count(name, fn):
        def build(*args, **kwargs):
            counts[name] += 1
            return fn(*args, **kwargs)
        return build

    with TemporaryDirectory() as folder:
        root = Path(folder)
        session = _fixture(root)
        with (patch.object(pencil, "build_patch", count("graphite", pencil.build_patch)),
              patch.object(mixed, "build_ink_patch", count("ink", mixed.build_ink_patch))):
            wall, cpu = perf_counter(), process_time()
            m = session.export_timelapse(root / "replay", backend="auto", mode="every_n",
                                         every_n=5, max_pixel_work=25 * 256 * 192 * 4).manifest
            cpu, wall = process_time() - cpu, perf_counter() - wall
    if (len(m["frames"]) != 25 or m["backend"]["selected"] != "canonical"
            or not m["final"]["last_frame_pixel_match"] or not m["gif"]["within_tolerance"]):
        raise RuntimeError("mixed control changed or failed replay verification")
    records = json.dumps([m["frames"], m["gif"], m["final"]], sort_keys=True)
    return dict(package=__version__, numpy=numpy.__version__, pillow=PIL.__version__,
                builds=counts, cpu_s=cpu, wall_s=wall, frames=len(m["frames"]),
                records_sha256=hashlib.sha256(records.encode()).hexdigest(),
                gif_sha256=m["gif"]["sha256"])


if __name__ == "__main__":
    print(json.dumps(measure()))

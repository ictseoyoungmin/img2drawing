"""Compare the same synthetic authoring workload with two installed versions.

Run under each isolated Python installation with matching dependencies, e.g.
    python dev/benchmarks/authoring_scale.py --count 5000 --profile pencil
    python dev/benchmarks/authoring_scale.py --count 1000 --profile mixed --layers
    python dev/benchmarks/authoring_scale.py --count 100 --profile pencil --layers

Use the first two durations for authoring including durable checkpoints. Compare
state and action hashes before interpreting speed. The canvas is deliberately
small to separate authoring and recovery cost from high-resolution rendering.
"""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time

from img2drawing import (
    DrawingIntent, DrawingSession, ReferenceAuthority, RenderProfile, __version__,
)


def measure(directory, *, count, profile, layers):
    factory = RenderProfile.mixed_media if profile == "mixed" else RenderProfile.canonical
    session = DrawingSession.create(
        canvas=(256, 256), output_dir=directory / "source",
        reference_authority=ReferenceAuthority.imaginative(("Synthetic strokes",)),
        intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"),
        render_profile=factory(256, 256),
    )
    if layers:
        session.enable_layers()
    marks = [((i % 224, i % 229), (i % 224 + 4, i % 229 + 6)) for i in range(count)]
    start, cpu_start = perf_counter(), process_time()
    ids = session.draw_many(marks)
    drawn, cpu_drawn = perf_counter(), process_time()
    session.replace_stroke(ids[count // 2], ((12, 16), (18, 25)), reason="Change slope")
    edited, cpu_edited = perf_counter(), process_time()
    other = DrawingSession.resume(session.checkpoint_path, output_dir=directory / "resume")
    resumed, cpu_resumed = perf_counter(), process_time()
    if session.drawing_state_hash() != other.drawing_state_hash():
        raise RuntimeError("checkpoint resume changed the drawing")
    data = json.loads(session.checkpoint_path.read_text(encoding="utf-8"))
    return {
        "version": __version__, "profile": profile, "layers": layers, "count": count,
        "draw_many_s": drawn - start, "replace_one_s": edited - drawn,
        "resume_s": resumed - edited, "checkpoint_bytes": session.checkpoint_path.stat().st_size,
        "draw_many_cpu_s": cpu_drawn - cpu_start, "replace_one_cpu_s": cpu_edited - cpu_drawn,
        "resume_cpu_s": cpu_resumed - cpu_edited, **data["digests"],
    }


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--profile", choices=("pencil", "mixed"), default="pencil")
    parser.add_argument("--layers", action="store_true")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    with TemporaryDirectory() as root:
        print(json.dumps(measure(Path(root), **vars(args)), sort_keys=True))

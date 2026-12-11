"""A fixed open control for broad graphite. Run outside the held-out comparison."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from img2drawing import DrawingIntent, DrawingSession, RenderProfile, __version__

SIZE = 600, 300
WIDTHS = (4, 18, 46)
OPACITIES = (.006, .02, .05, .15, .4, .8)


def _marks(observation):
    # Synthetic test grid only. The mark IDs and placement are fixed across profiles.
    for j, width in enumerate(WIDTHS):
        for i, opacity in enumerate(OPACITIES):
            yield dict(points=[(x + i * 100, 50 + j * 100) for x in (15, 50, 85)],
                       stroke_id=f"row{j}col{i}", part="probe", role="value", layer=0,
                       observation_id=observation, source_observation="fixed isolated graphite contact",
                       tool="continuous_pencil", grade="4B", pressure=[.78] * 3,
                       tool_overrides={"width": width, "opacity": opacity})


def _gray(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("L"), dtype=float)


def compare_contacts(destination):
    """Measure relative paper darkening in a 32 by 4 px patch at each stroke center."""
    out = Path(destination)
    out.mkdir(parents=True, exist_ok=False)
    readings = {}
    with TemporaryDirectory() as tmp:
        blank = Path(tmp) / "blank.png"
        Image.new("RGB", SIZE, "white").save(blank)
        for name, profile in (("default", RenderProfile.canonical(*SIZE)),
                              ("normalized", RenderProfile.opacity_normalized(*SIZE))):
            session = DrawingSession.create(
                subject=blank, render_profile=profile, output_dir=Path(tmp) / name, canvas=SIZE,
                intent=DrawingIntent(finish_intent="subject", style_profile="custom:pencil"))
            oid = session.observe("Open control for the effective center of individual horizontal graphite deposits")
            session.draw_many(list(_marks(oid)))
            paper = _gray(session.render_at(0, out / f"{name}-blank.png").path)
            drawing = _gray(session.render_final(out / f"{name}.png").path)
            delta = (paper - drawing) / paper
            readings[name] = [
                [round(float(delta[y-2:y+2, x-16:x+16].mean()), 3) for x in range(50, 600, 100)]
                for y in range(50, 300, 100)]
    data = dict(version=__version__, widths=WIDTHS, opacities=OPACITIES, readings=readings)
    (out / "readings.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", help="Fresh output folder outside the repository")
    print(json.dumps(compare_contacts(parser.parse_args().output), indent=2))

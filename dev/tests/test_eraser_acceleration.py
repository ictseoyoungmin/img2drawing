"""Sparse erasing retains the dense renderer's page coordinates and work charges."""

import hashlib

import numpy as np
import pytest
from PIL import Image

from img2drawing.core.ir import Stroke
from img2drawing.render import eraser


# Raw RGBA after two passes from 1.7.0.dev1, checked on Pillow 12.3 and 13.
@pytest.mark.parametrize("contract,digest", [
    ("ordered-graphite-lift-v1",
     "3bc0a75d4ff417be4d7596e403aa2c09eaedd5b6f5b96395cfafd89caeccadbb"),
    ("ordered-graphite-pressure-lift-v1",
     "cb45e9ab3427f36b640ab8335483350f5f29dbac9c324d7a308a44a100d43121"),
])
def test_repeated_lift_and_cropped_run_match_dense_pixels(contract, digest):
    state = {"tool": "soft_eraser", "hardness": .21, "grain": .62,
             "erase_strength": .81, "path_lift_contract": contract}
    stroke = Stroke([(1, 6), (27, 49), (68, 1)], width=9.1,
                    pressure=[.2, .83, .41], tool_state=state)
    options = dict(factor=3., hi_size=(205, 170), tooth=.82,
                   paper_scale=.49, paper_seed=0xFFFFFFFF)
    box = (39, 18, 167, 107)
    y, x = np.indices((170, 205))
    alpha = ((x * 19 + y * 31) % 256).astype(np.uint8)
    alpha[(x + 2 * y) % 5 == 0] = 0
    with Image.new("RGBA", options["hi_size"], (37, 21, 17, 0)) as canvas:
        with Image.fromarray(alpha) as channel:
            canvas.putalpha(channel)
        with canvas.crop(box) as local:
            charged, local_charged = [], []
            for _ in range(2):
                eraser.erase(canvas, stroke, allow_pressure_lift=True,
                             reserve_work=charged.append, **options)
                eraser.erase_local(local, stroke, origin=box[:2],
                                   reserve_work=local_charged.append, **options)
            with canvas.crop(box) as crop:
                assert crop.tobytes() == local.tobytes()
            assert charged == [205 * 170] * 2
            assert local_charged == [205 * 170 + local.width * local.height] * 2
        assert hashlib.sha256(canvas.tobytes()).hexdigest() == digest


def test_both_fields_visit_only_occupied_contacts_across_row_blocks(monkeypatch):
    y, x = np.indices((541, 503))
    alpha = ((x * 53 + y * 7) % 256).astype(np.uint8)
    footprint = ((x * 13 + y * 47) % 256).astype(np.uint8)
    footprint[(x + y) % 29 != 0] = 0
    alpha[(x + 3 * y) % 5 == 0] = 0
    alpha.flags.writeable = False
    sample = eraser.paper_field_at
    counts = []

    def counted(lx, ly, **kwargs):
        counts.append(lx.size)
        return sample(lx, ly, **kwargs)

    monkeypatch.setattr(eraser, "paper_field_at", counted)
    options = dict(stroke=Stroke([(5, 2), (41, 4)], pressure=[.1, .92]),
                   factor=3., origin=(91, 72), tooth=.53, paper_scale=.94, paper_seed=7717)
    result = eraser._lift_alpha(alpha, footprint, **options)
    assert sum(counts) == 2 * np.count_nonzero((alpha > 0) & (footprint > 0))
    # Dense v1.7.0.dev1 alpha including contacts beyond the first row block.
    assert hashlib.sha256(result.tobytes()).hexdigest() == (
        "0a48c605a2453f071fddece2f9bbbf64536599a9a10d36da64e532615a931469")
    counts.clear()
    footprint[alpha > 0] = 0
    np.testing.assert_array_equal(eraser._lift_alpha(alpha, footprint, **options), alpha)
    assert not counts

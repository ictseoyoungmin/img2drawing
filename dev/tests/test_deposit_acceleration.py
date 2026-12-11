"""Exact contact and texture checks for the shared graphite patch builder."""

import hashlib
from unittest.mock import patch

import numpy as np
import pytest

from img2drawing.core.contact_width import ContactWidthProfile
from img2drawing.core.ir import Stroke
from img2drawing.render import deposit, load_contact_profile, paper


def test_paper_hash_matches_masked_integer_arithmetic():
    def masked(x, y, seed):
        n = (x * 0x9E3779B1 + y * 0x85EBCA77 + seed) & 0xFFFFFFFF
        n = ((n ^ (n >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
        n = ((n ^ (n >> 15)) * 0x846CA68B) & 0xFFFFFFFF
        return (n ^ (n >> 16)) & 0x00FFFFFF

    x = [-19, 0, 1, 0xFFFFFFFF, 2**35 + 17]
    y = [32, -27, 5, 1, 0]
    seed = 0xF1234567
    expected = np.array([masked(a, b, seed) for a, b in zip(x, y)], dtype=np.float32)
    actual = paper._hash01(np.array(x), np.array(y), seed)
    np.testing.assert_array_equal(actual, expected / np.float32(0x00FFFFFF))


def test_sparse_texture_coordinates_preserve_dense_order_and_values():
    yy, xx = np.indices((45, 62))
    active = (xx * 7 + yy * 11) % 23 < 2
    origin, factor = (27, 112), 3.0
    lx, ly = deposit._active_coordinates(active, origin, factor)
    settings = dict(paper_scale=0.73, paper_seed=0xFFFFFFFF)
    dense = paper.paper_field(active.shape, factor=factor, global_origin=origin, **settings)
    np.testing.assert_array_equal(paper.paper_field_at(lx, ly, **settings), dense[active])
    np.testing.assert_array_equal(
        paper.pixel_hash_tooth(lx, ly),
        paper.pixel_hash_tooth((xx + origin[0]) / factor, (yy + origin[1]) / factor)[active],
    )


_CURVE = [(9, 30), (41, 7), (54, 20)]


# Raw RGBA patch digests from v1.7.0.dev0, checked on NumPy 2.2.6 / Pillow 12.3
# and NumPy 2.3.5 / Pillow 13. Include duplicate points, clipping, a narrowed
# broad stroke that falls back to the authored core, and an empty off-page mask.
@pytest.mark.parametrize("version,width,points,knots,digest", [
    ("11", 2.1, [(16, 8), (16, 8), (42, 37)], None,
     "d082f9e2db11549d7cfa36174a1d481b007ca879a9893ededd59ceb902e45bb6"),
    ("11", 6.3, _CURVE, None,
     "e0bfc928cf21cf2d934dbca6cd87ceff0b808782287c69639f70f41e6fce474e"),
    ("11", 15.0, [(-9, 3), (28, 17), (7, 9)], None,
     "1283a6ad0013616c05ef6c4542f8e7188e262aefc90ca7fbd957d9b4025eca90"),
    ("11-opacity-normalized-v1", 12.0, _CURVE, None,
     "1427a31d6d80b325defefa5eea565e3078421de0d9f7abe59363c58ea30e4a10"),
    ("11-opacity-normalized-v2", 8.3, _CURVE, None,
     "a52ae1440768a7173c6b3a63db38c53a06252e3255431bf868492e6185a924ad"),
    ("11-opacity-normalized-v3", 18.0, _CURVE, ((0, .15), (.5, 1), (1, .35)),
     "17be17e4dd60f9d162af6d2f41226a110663673a12824dc4bfcbb7cc9107d0eb"),
    ("11-opacity-normalized-v3", 16.0, _CURVE, ((0, .15), (1, .15)),
     "8596cdbfceb88b8992d9a4a70ec116adc7302e18be584236ff1ee5c10302a568"),
    ("mixed-media-v1", 20.0, [(11, 70), (40, 87), (53, 66)], None,
     "46ef3b65d9fe48403a844b26daec953452c82e30cd764cf328b0537d811deabb"),
])
def test_one_pressure_pass_matches_previous_patch(version, width, points, knots, digest):
    state = {"taper_in": 0.28, "taper_out": 0.94, "hardness": 0.34, "grain": 0.37}
    if knots is not None:
        state["provenance"] = {"metadata": ContactWidthProfile(knots).metadata()}
    stroke = Stroke(points, width=width, opacity=0.83, pressure=[0.23, 0.93, 0.41],
                    tool_state=state, stroke_id="material")
    with patch.object(deposit, "_pressure_samples", wraps=deposit._pressure_samples) as sample:
        _, layer = deposit.build_patch(
            stroke, factor=3.0, hi_size=(195, 132), tooth=0.7, paper_scale=1.4,
            paper_seed=0xFFFFFFFF, graphite=(36, 34, 32), profile=load_contact_profile(version),
        )
    with layer:
        sample.assert_called_once()
        assert hashlib.sha256(layer.tobytes()).hexdigest() == digest

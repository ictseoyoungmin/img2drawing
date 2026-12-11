"""Replay planning must agree with the actual endpoint-inclusive sampling rule."""

from dataclasses import replace

import pytest

from img2drawing import RenderProfile
from img2drawing.timelapse import sample_cursors


def test_large_page_estimate_before_session_creation():
    profile = RenderProfile.canonical(1024, 1536)
    original = profile.digest()
    estimate = profile.estimate_timelapse(1)
    assert estimate["minimum_pixel_work"] == estimate["pixel_work"] == 50_331_648
    assert estimate["minimum_every_n"] is None
    assert not estimate["within_budget"]
    assert profile.digest() == original
    mixed = RenderProfile.mixed_media(1024, 1536, supersample=2)
    plan = mixed.estimate_timelapse(1178, every_n=16)
    assert plan["frame_count"] == 75
    assert plan["pixel_work"] == 75 * 6_291_456
    assert plan["minimum_every_n"] == 589
    assert mixed.estimate_timelapse(1178, every_n=589)["within_budget"]


def test_estimate_tracks_endpoint_sampling_and_tight_bounds():
    profile = replace(RenderProfile.canonical(20, 15), output_scale=2, supersample=3)
    pixels = 20 * 15 * 36
    for cursor in range(21):
        for step in range(1, 25):
            for mode in ("action", "every_n"):
                expected = len(sample_cursors(cursor, mode, step))
                plan = profile.estimate_timelapse(cursor, mode=mode, every_n=step,
                                                   max_pixel_work=expected * pixels)
                assert plan["frame_count"] == expected
                assert plan["pixel_work"] == expected * pixels
                assert plan["within_budget"]
                assert not profile.estimate_timelapse(
                    cursor, mode=mode, every_n=step, max_pixel_work=expected * pixels - 1
                )["within_budget"]
                minimum = plan["minimum_every_n"]
                assert len(sample_cursors(cursor, every_n=minimum)) <= expected
                if minimum > 1:
                    assert len(sample_cursors(cursor, every_n=minimum - 1)) > expected


@pytest.mark.parametrize("options", [
    {"final_cursor": -1}, {"final_cursor": True}, {"mode": "snapshot"},
    {"every_n": 0}, {"every_n": 1.5}, {"max_pixel_work": 0},
])
def test_invalid_estimate(options):
    with pytest.raises(ValueError):
        RenderProfile.canonical(10, 10).estimate_timelapse(**{"final_cursor": 1, **options})

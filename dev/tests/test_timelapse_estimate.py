"""Replay planning must agree with the actual endpoint-inclusive sampling rule."""

from dataclasses import replace
import shutil

from PIL import Image
import pytest

from img2drawing import DrawingIntent, DrawingSession, ReferenceAuthority, RenderProfile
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


def test_frame_count_hits_every_distinct_count_and_balances_gaps():
    profile = RenderProfile.canonical(64, 48)
    pixels = 64 * 48 * profile.supersample ** 2
    for end in range(1, 41):
        for count in range(2, end+2):
            options = dict(mode="frame_count", target_frames=count)
            cursors = sample_cursors(end, **options)
            assert len(cursors) == len(set(cursors)) == count
            assert cursors[0] == 0 and cursors[-1] == end
            gaps = [b-a for a, b in zip(cursors, cursors[1:])]
            assert min(gaps) >= 1 and max(gaps)-min(gaps) <= 1
            assert all(abs(v - i*end/(count-1)) <= .5 for i, v in enumerate(cursors))
            plan = profile.estimate_timelapse(end, max_pixel_work=count*pixels, **options)
            assert plan["within_budget"]
            assert plan["frame_count"] == plan["max_target_frames"] == count
            low = profile.estimate_timelapse(end, max_pixel_work=count*pixels-1, **options)
            assert not low["within_budget"]
            assert low["max_target_frames"] == (None if count == 2 else count-1)
    assert sample_cursors(10, "frame_count", target_frames=5) == [0, 3, 5, 8, 10]
    # Planning uses integer arithmetic and never constructs the frame list.
    end = 10**25 + 1
    assert sample_cursors(end, "frame_count", target_frames=3) == [0, (end+1)//2, end]
    huge = profile.estimate_timelapse(end, mode="frame_count", target_frames=end+1)
    assert huge["pixel_work"] == (end+1)*pixels and not huge["within_budget"]


def test_frame_count_high_resolution_preflight():
    p = RenderProfile.mixed_media(2048, 2048, supersample=2)
    opts = dict(mode="frame_count", target_frames=6)
    plan = p.estimate_timelapse(16, **opts)
    assert plan["minimum_pixel_work"] == 33_554_432 and plan["max_target_frames"] is None
    assert plan["pixel_work"] == 100_663_296
    assert p.estimate_timelapse(16, max_pixel_work=plan["pixel_work"], **opts)["within_budget"]
    assert 6 not in {len(sample_cursors(16, every_n=n)) for n in range(1, 18)}
    assert sample_cursors(16, **opts) == [0, 3, 6, 10, 13, 16]
    assert p.estimate_timelapse(16, max_pixel_work=10**9)["max_target_frames"] == 17


@pytest.mark.parametrize("args", [
    {"target_frames": None}, {"target_frames": True}, {"target_frames": 2.0},
    {"target_frames": 1}, {"target_frames": 0}, {"target_frames": 5},
    {"target_frames": 2, "every_n": 4}, {"target_frames": 2, "mode": "action"},
    {"target_frames": 2, "mode": "every_n"}, {"target_frames": 2, "final_cursor": 0},
    {"target_frames": 1, "final_cursor": False},
])
def test_ambiguous_and_invalid_counts_match_estimate_errors(args):
    options = {"mode": "frame_count", "final_cursor": 3, **args}
    with pytest.raises(ValueError):
        sample_cursors(**options)
    with pytest.raises(ValueError):
        RenderProfile.canonical(64, 48).estimate_timelapse(**options)


def _session(tmp_path):
    return DrawingSession.create(
        canvas=(80, 56), output_dir=tmp_path / "session",
        reference_authority=ReferenceAuthority.imaginative(("short parallel strokes",)),
        intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"),
    )


def test_one_frame_empty_and_legacy_default(tmp_path):
    session = _session(tmp_path)
    first = session.export_timelapse(tmp_path / "empty", backend="canonical",
                                     mode="frame_count", target_frames=1)
    assert [f["cursor"] for f in first.manifest["frames"]] == [0]
    session.draw_many([[(4, 2+i*5), (44, 2+i*5)] for i in range(9)])
    normal = session.export_timelapse(tmp_path / "normal", backend="canonical")
    assert [f["cursor"] for f in normal.manifest["frames"]] == [0, 4, 8, 9]
    assert normal.manifest["sampling"]["every_n"] == 4
    assert "target_frames" not in normal.manifest["sampling"]


@pytest.mark.parametrize("backend", ["canonical", "fast"])
def test_exact_count_export_uses_active_prefix_and_agrees_at_all_cursors(tmp_path, backend):
    if backend == "fast" and not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg unavailable")
    s = _session(tmp_path)
    s.draw_many([[(4+i*4, 8), (8+i*4, 46)] for i in range(17)], tool="form_pencil")
    s.undo()
    original = s.checkpoint_path.read_bytes()
    out = tmp_path / "replay"
    opts = dict(mode="frame_count", target_frames=6, backend=backend)
    pixels = s.render_profile.estimate_timelapse(16)["pixels_per_frame"]
    with pytest.raises(ValueError, match="target_frames=5"):
        s.export_timelapse(out, **opts, max_pixel_work=6*pixels-1)
    with pytest.raises(ValueError, match="Changing target_frames cannot fit"):
        s.export_timelapse(out, **opts, max_pixel_work=2*pixels-1)
    with pytest.raises(ValueError, match="every_n"):
        s.export_timelapse(out, **opts, every_n=4)
    assert not out.exists()

    result = s.export_timelapse(out, **opts, max_pixel_work=6*pixels, materialize_frames=True)
    m = result.manifest
    assert m["sampling"]["target_frames"] == 6 and m["sampling"]["every_n"] is None
    assert m["sampling"]["mode"] == "frame_count"
    assert m["budget"]["pixel_work"] == 6*pixels
    assert [frame["cursor"] for frame in m["frames"]] == [0, 3, 6, 10, 13, 16]
    for frame in m["frames"]:
        path = tmp_path / f"direct-{frame['cursor']}.png"
        s.render_at(frame["cursor"], path)
        with Image.open(path) as expected, Image.open(out / frame["file"]) as got:
            assert got.convert("RGB").tobytes() == expected.convert("RGB").tobytes()
    assert m["final"]["last_frame_pixel_match"] and s.checkpoint_path.read_bytes() == original
    with Image.open(result.gif_path) as decoded:
        assert decoded.n_frames == 6

"""Every preview is compared with a crop of the canonical session output."""
from dataclasses import replace

import PIL
from PIL import Image
import pytest

from img2drawing import DrawingIntent, DrawingSession, ReferenceAuthority, RenderProfile
from img2drawing.authoring import (
    InkAction, InkElement, apply_ink_actions, dot_screentone, fineliner, solid_ink,
)
from img2drawing.inspection import DrawingPreview


def session(tmp_path, profile):
    return DrawingSession.create(
        canvas=(profile.canvas_width, profile.canvas_height), output_dir=tmp_path / "session",
        reference_authority=ReferenceAuthority.imaginative(("Synthetic page",)),
        intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"),
        render_profile=profile,
    )


def check(s, view, tmp_path, box=None):
    before = s.checkpoint_path.read_bytes()
    with view.image(box) as actual:
        assert s.checkpoint_path.read_bytes() == before
        with Image.open(s.render_final(tmp_path / "expected.png").path) as expected:
            with expected.crop(box or (0, 0, *expected.size)) as crop:
                assert crop.mode == actual.mode == "RGBA"
                assert crop.size == actual.size
                assert crop.tobytes() == actual.tobytes()
        actual.paste("magenta", (0, 0, 1, 1))  # Caller cannot tamper with the cache.
    return view.last_update


@pytest.mark.parametrize("factory", [RenderProfile.canonical, RenderProfile.opacity_normalized,
                                     RenderProfile.mixed_media])
def test_dirty_graphite_survives_branch_and_reused_ids(tmp_path, factory):
    s = session(tmp_path, replace(factory(180, 142), supersample=2,
                                  background_rgba=(170, 175, 180, 127)))
    s.draw(((1, 1), (14, 18)), stroke_id="far", grade="2B")
    s.draw(((95, 110), (125, 90)), stroke_id="near")
    box = (50, 60, 180, 142)
    with DrawingPreview(s) as view:
        first = check(s, view, tmp_path, box)
        assert first["mode"] == "region" and first["rasterized_marks"] == 1
        assert check(s, view, tmp_path, box)["mode"] == "reuse"
        s.replace_stroke("far", ((2, 6), (12, 8)), stroke_id="far", reason="outside")
        assert check(s, view, tmp_path, box)["mode"] == "reuse"
        s.draw(((105, 80), (114, 112)), stroke_id="cross", layer=-1)
        dirty = check(s, view, tmp_path, box)
        assert dirty["mode"] == "dirty" and dirty["redrawn_box"] != box
        assert dirty["rasterized_marks"] == 2
        s.undo()
        check(s, view, tmp_path, box)
        s.redo()
        check(s, view, tmp_path, box)
        s.undo()
        s.draw(((83, 135), (173, 133)), stroke_id="cross")
        check(s, view, tmp_path, box)
        s.replace_stroke("near", ((5, 5), (18, 8)), stroke_id="near", reason="move off viewport")
        check(s, view, tmp_path, box)
        s.delete_stroke("cross", reason="remove crossing")
        check(s, view, tmp_path, box)
        assert check(s, view, tmp_path)["mode"] == "region"
    with pytest.raises(RuntimeError, match="closed"):
        view.image()
    view.close()


@pytest.mark.parametrize("pressure", [None, (.1, .9)])
def test_clipped_eraser_and_layer_transitions(tmp_path, pressure):
    s = session(tmp_path, RenderProfile.mixed_media(200, 160, supersample=2))
    oid = s.observe("Stroke under eraser")
    s.draw(((15, 45), (160, 52)), stroke_id="base")
    box = (47, 42, 100, 66)
    with DrawingPreview(s) as view:
        check(s, view, tmp_path, box)
        s.erase_path(((30, 43), (139, 51)), width=15, strength=.78, stroke_id="erase",
                     pressure=pressure, observation_id=oid, reason="restore paper")
        check(s, view, tmp_path, box)
        s.enable_layers()
        assert check(s, view, tmp_path, box)["mode"] == "reuse"
        s.update_layer("drawing", opacity=.4)
        assert check(s, view, tmp_path, box)["mode"] == "canonical"
        s.undo()
        assert check(s, view, tmp_path, box)["mode"] == "region"


def ink(s, oid, action, sid, mark, kind="ink.add", layer=0):
    obj = InkElement(sid, mark, "value", layer=layer) if mark is not None else None
    apply_ink_actions(s, [InkAction(action, kind, sid, obj, oid, "Synthetic mark", "edit")])


def shape(x, y):
    return ((x, y), (x+36, y), (x+36, y+51), (x, y+51), (x, y))


@pytest.mark.parametrize("width,height,box,ss,scale", [
    (94, 116, (8, 0, 19, 90), 2, 1), (90, 180, (27, 5, 28, 176), 4, 1),
    (90, 181, (0, 12, 89, 56), 3, 1), (92, 204, (15, 41, 184, 42), 2, 2),
    (151, 91, (39, 11, 86, 72), 3, 1),
])
def test_ink_white_tone_filter_halo_and_aspect_ratio(tmp_path, width, height, box, ss, scale):
    s = session(tmp_path, RenderProfile.mixed_media(width, height, supersample=ss, output_scale=scale,
                                                   background_rgba=(52, 81, 130, 113)))
    oid = s.observe("Crossing black and white")
    ink(s, oid, "a", "swatch", solid_ink(shape(12, 2)))
    ink(s, oid, "b", "pen", fineliner(((4, 27), (89, 30), (34, 81)), width=6,
                                      cap="square", join="miter", paint="white").resolve())
    with DrawingPreview(s) as view:
        assert check(s, view, tmp_path, box)["mode"] == "region"
        ink(s, oid, "c", "dots", dot_screentone(shape(-1, 7), pitch=5, coverage=.6,
                                                phase_origin=(.7, .3)), layer=-1)
        check(s, view, tmp_path, box)
        ink(s, oid, "d", "swatch", solid_ink(shape(29, 28)), "ink.replace", layer=2)
        check(s, view, tmp_path, box)
        ink(s, oid, "e", "dots", None, "ink.delete")
        check(s, view, tmp_path, box)
        check(s, view, tmp_path)
        s.draw(((4, 52), (33, 72)), stroke_id="pencil")
        assert check(s, view, tmp_path, box)["mode"] == "canonical"


@pytest.mark.parametrize("width,height,box,line", [
    (10, 1001, (0, 0, 10, 40), ((2, 2), (8, 31))),
    (100, 1900, (0, 0, 1, 1800), ((0, 10), (3, 42))),
])
def test_narrow_views_preserve_page_resampling_order(tmp_path, width, height, box, line):
    # The page and the padded viewport fall on opposite sides of the
    # 100:1 vertical-first threshold in Pillow 12.3, in both directions.
    s = session(tmp_path, RenderProfile.mixed_media(width, height, supersample=2))
    s.draw(line)
    with DrawingPreview(s) as view:
        assert check(s, view, tmp_path, box)["mode"] == "region"


def test_cache_bounds_and_validation(tmp_path, monkeypatch):
    s = session(tmp_path, RenderProfile.canonical(40, 32))
    s.draw(((10, 12), (15, 20)))
    with pytest.raises(ValueError, match="cache"):
        DrawingPreview(s, max_cache_bytes=32 * 1024 * 1024 + 1)
    with DrawingPreview(s, max_cache_bytes=64) as view:
        for bad in ((0, 0, True, 8), (20, 10, 20, 11), (-1, 2, 3, 4), (0, 0, 42, 3), (0, 1)):
            with pytest.raises(ValueError, match="box"):
                view.image(bad)
        assert check(s, view, tmp_path)["cache_bytes"] == 0
        assert check(s, view, tmp_path, (0, 1, 4, 5))["cache_bytes"] == 64
        monkeypatch.setattr(PIL, "__version__", "unknown")
        assert check(s, view, tmp_path, (0, 1, 4, 5))["mode"] == "canonical"


def test_fault_drops_cache_and_keeps_session_untouched(tmp_path, monkeypatch):
    from img2drawing.inspection import preview
    s = session(tmp_path, RenderProfile.canonical(48, 48))
    s.draw(((2, 2), (7, 14)))
    with DrawingPreview(s) as view:
        check(s, view, tmp_path)
        s.draw(((11, 16), (26, 25)))
        before = s.checkpoint_path.read_bytes()

        def fail(*args, **kwargs):
            raise OSError("test render failure")
        with monkeypatch.context() as m:
            m.setattr(preview, "build_patch", fail)
            with pytest.raises(OSError, match="test render failure"):
                view.image()
        assert s.checkpoint_path.read_bytes() == before and view.last_update is None
        assert check(s, view, tmp_path)["mode"] == "region"


def test_offscreen_marks_still_count_against_composite_budget(tmp_path, monkeypatch):
    from img2drawing.render import mixed
    s = session(tmp_path, RenderProfile.mixed_media(64, 96, supersample=2, screentones=False))
    oid = s.observe("Opaque paper and small ink swatch outside the view")
    ink(s, oid, "first", "swatch", solid_ink(shape(2, 2)))
    box = (58, 80, 64, 96)
    with DrawingPreview(s) as view:
        assert check(s, view, tmp_path, box)["rasterized_marks"] == 0
        old_contract = mixed.MIXED_MEDIA_CONTRACT

        class TestBudget:
            @staticmethod
            def value(key):
                if key == "max_composite_work":
                    return 64 * 96 * 4 + 10
                return old_contract.value(key)

        monkeypatch.setattr(mixed, "MIXED_MEDIA_CONTRACT", TestBudget())
        with pytest.raises(ValueError, match="composite work budget exceeded"):
            view.image(box)
        with pytest.raises(ValueError, match="composite work budget exceeded"):
            s.render_final(tmp_path / "expected.png")


def test_ink_white_overlap_moves_and_offscreen_edits_do_not_leave_stale_pixels(tmp_path):
    s = session(tmp_path, RenderProfile.mixed_media(240, 180, supersample=2, screentones=False))
    oid = s.observe("Overlapping black and white swatches")
    ink(s, oid, "first", "black", solid_ink(shape(50, 48)))
    ink(s, oid, "second", "white", solid_ink(shape(60, 58), paint="white"))
    with DrawingPreview(s) as view:
        check(s, view, tmp_path)
        ink(s, oid, "third", "white", solid_ink(shape(67, 60), paint="white"), "ink.replace")
        update = check(s, view, tmp_path)
        assert update["mode"] == "dirty" and update["rasterized_marks"] == 2
        assert update["redrawn_box"][2] < 130
        with DrawingPreview(s, max_cache_bytes=0) as uncached:
            for _ in range(2):
                assert check(s, uncached, tmp_path)["mode"] == "region"

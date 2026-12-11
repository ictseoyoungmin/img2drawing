"""Canonical mixed replay reuses deposits, never composited frames or lifts."""
from collections import Counter
from dataclasses import replace

import pytest
from PIL import Image

from img2drawing import DrawingSession, RenderProfile
from img2drawing.authoring import InkAction, InkElement, apply_ink_actions, dot_screentone, solid_ink
from img2drawing.inspection import drawing_state_hash
from img2drawing.render import mixed, pencil
from img2drawing.timelapse.patch_cache import _MixedPatchCache


def _drawing(root):
    ref = root / "ref.png"
    Image.new("RGB", (96, 72), "white").save(ref)
    profile = RenderProfile.mixed_media(96, 72, supersample=2, background_rgba=(255, 255, 255, 175))
    session = DrawingSession.create(subject=ref, output_dir=root / "drawing", render_profile=profile)
    oid = session.observe({"fixture": "mixed replay"})
    box = ((30, 8), (54, 8), (54, 67), (30, 67), (30, 8))

    def ink(aid, kind, mark=None, layer=0):
        element = None if mark is None else InkElement("i", mark, "form", "test", layer)
        action = InkAction(aid, kind, "i", element, oid, "explicit rectangle", "test")
        apply_ink_actions(session, [action])

    path = ((6, 16), (45, 28), (89, 60))
    kwargs = dict(stroke_id="g1", tool="continuous_pencil", grade="4B",
                  pressure=(.2, 1., .6), observation_id=oid)
    session.draw(path, tool_overrides={"width": 10}, **kwargs)
    session.draw(((5, 40), (73, 13)), stroke_id="g2", observation_id=oid)
    ink("black", "ink.add", solid_ink(box))
    session.draw(((4, 10), (90, 61)), stroke_id="g3", observation_id=oid)
    session.erase_path(((6, 13), (78, 51)), stroke_id="lift", width=14, pressure=(.4, .9),
                       reason="selective lift", observation_id=oid)
    session.replace_stroke("g1", path, tool_overrides={"width": 10, "grain": .9},
                           reason="same ID material edit", **kwargs)
    ink("white", "ink.replace", solid_ink(box, paint="white"), layer=2)
    session.delete_stroke("lift", reason="restore graphite", observation_id=oid)
    ink("tone", "ink.replace", dot_screentone(box, pitch=6, coverage=.4))
    session.soft_lift("g3", strength=.5, reason="edit opacity", observation_id=oid)
    ink("retire", "ink.delete")
    return session


def test_every_frame_and_independent_final_with_exact_build_counts(tmp_path, monkeypatch):
    session = _drawing(tmp_path)
    history = session._agent.history
    before = history.to_dict()
    calls = Counter()

    def counted(name, build):
        def wrapper(*args, **kwargs):
            calls[name] += 1
            return build(*args, **kwargs)
        return wrapper

    with monkeypatch.context() as patch:
        patch.setattr(pencil, "build_patch", counted("graphite", pencil.build_patch))
        patch.setattr(mixed, "build_ink_patch", counted("ink", mixed.build_ink_patch))
        result = session.export_timelapse(tmp_path / "out", mode="action", backend="auto")
    # Three initial deposits, two changed deposits and three uncached final
    # deposits. The ordered lift is recomputed and never enters this count.
    assert calls == {"graphite": 8, "ink": 3}
    assert history.to_dict() == before
    assert result.manifest["backend"]["selected"] == "canonical"
    assert "mixed graphite" in result.manifest["backend"]["fallback_reason"]
    assert result.manifest["final"]["last_frame_pixel_match"]
    assert not (tmp_path / "out" / ".cache").exists()
    profile = session.render_profile
    for frame in result.manifest["frames"]:
        ir = history.state_at(frame["cursor"])
        assert frame["drawing_state_hash"] == drawing_state_hash(ir)
        with Image.open(tmp_path / "out" / frame["file"]) as actual, pencil.render_image(
                profile.prepared_ir(ir), **profile.renderer_kwargs()) as expected:
            assert actual.mode == "RGBA"
            assert actual.tobytes() == expected.tobytes()


def test_cache_bounds_profile_inputs_and_composite_work(tmp_path, monkeypatch):
    session = _drawing(tmp_path)
    ir = session._agent.history.state_at(5)
    cache = _MixedPatchCache()
    profile = session.render_profile
    for variant in (profile, profile, replace(profile, graphite_rgb=(80, 22, 35)),
                    replace(profile, paper_seed=15), replace(profile, output_scale=2)):
        prepared = variant.prepared_ir(ir)
        budgets = []
        for active in (None, cache):
            budget = mixed._Budget()
            with mixed._render_mixed_working(prepared, budget=budget, patch_cache=active,
                                             **variant.renderer_kwargs()) as rendered:
                budgets.append((budget.work, budget.lifts, rendered.tobytes()))
        assert budgets[0] == budgets[1]
        assert budgets[0][1] == 2
    assert len(cache._entries) == 4 * 3 + 2  # Four graphite scopes, two ink grids.
    cache.clear()
    assert cache._bytes == 0 and not cache._entries
    monkeypatch.setattr(cache, "MAX_BYTES", 8)
    monkeypatch.setattr(cache, "MAX_ENTRIES", 1)
    for n, size in enumerate((9, 3, 3)):
        def build():
            return (0, 0, size, 1), Image.new("RGBA", (size, 1), (50, 25, 10, 36))
        _, patch = cache.get_or_build(n, build)
        patch.close()
        assert cache._bytes <= cache.MAX_BYTES and len(cache._entries) <= 1
    assert cache._bytes == 3 and list(cache._entries) == [1]


def test_cancelled_export_releases_cache_and_never_publishes(tmp_path, monkeypatch):
    session = _drawing(tmp_path)
    cleared = []
    clear = _MixedPatchCache.clear

    def track(cache):
        cleared.append(cache._bytes)
        clear(cache)
        assert not cache._entries

    def cancel(event):
        if event["phase"] == "render" and event["completed"] == 5:
            raise RuntimeError("cancelled")

    monkeypatch.setattr(_MixedPatchCache, "clear", track)
    with pytest.raises(RuntimeError, match="cancelled"):
        session.export_timelapse(tmp_path / "out", mode="action", progress=cancel)
    assert len(cleared) == 1 and cleared[0] > 0
    assert not list((tmp_path / "out").iterdir())

"""Detached visual context, independent of numeric patch chains."""
import hashlib
from pathlib import Path

import pytest
from PIL import Image

from dev.tests.test_guarded_tonal import inspect, move, scene, snapshot
from img2drawing.inspection import TonalPatch


def detail(label="near"):
    return TonalPatch(label, (1, 4, 11, 10), (22, 22, 32, 28))


def test_optional_sheet_uses_independent_crop_coordinates_and_no_extra_render(scene, tmp_path, monkeypatch):
    s, oid = scene
    options = {"shift": move(s, oid), "remove pencil": {"retire_ids": ["line"]}}
    plain = inspect(s, oid, tmp_path / "plain", options)
    assert "comparison" not in plain and not (tmp_path / "plain/comparison.png").exists()
    rendered = []
    original = s.render_at

    def record(cursor, out):
        rendered.append(cursor)
        return original(cursor, out)

    monkeypatch.setattr(s, "render_at", record)
    before = snapshot(s)
    report = inspect(s, oid, tmp_path / "board", options, review_patches=[
        detail("z"), TonalPatch("a", (5, 5, 6, 8), (1, 1, 5, 20))])
    assert rendered == [0, s.history_cursor]
    assert snapshot(s) == before
    assert report["baseline"] == plain["baseline"]
    meta = report["comparison"]
    path = Path(meta["image"])
    assert path == tmp_path / "board/comparison.png"
    assert meta["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert meta["edit_order"] == list(options)
    assert meta["detail_order"] == ["z", "a"] and meta["preview_only"]
    with Image.open(path) as image:
        assert image.mode == "RGB" and image.size == (4*416, 400 + 240 + 400 + 3*32)
        centers = [image.getpixel((208 + 416*i, 432 + 24 + 120)) for i in range(4)]
        assert min(centers[0]) > 245 and max(centers[1]) < 10
        assert min(centers[2]) > 225 and centers[3] == centers[1]


@pytest.mark.parametrize("patches", [
    "test", None, [1], [detail(), detail()], [detail(str(i)) for i in range(5)],
    [TonalPatch("outside", (3, 4, 97, 5), (2, 1, 6, 3))],
    [TonalPatch("empty", (2, 1, 6, 3), (1, 1, 1.1, 1.1))],
])
def test_invalid_detail_fails_before_render_or_publication(scene, tmp_path, monkeypatch, patches):
    s, oid = scene
    out = tmp_path / "missing/board"
    before = snapshot(s)
    monkeypatch.setattr(s, "render_at", lambda *_: pytest.fail("unexpected render"))
    with pytest.raises(ValueError):
        inspect(s, oid, out, {"shift": move(s, oid)}, review_patches=patches)
    assert not out.parent.exists() and snapshot(s) == before


def test_failure_writing_sheet_never_publishes_previews(scene, tmp_path, monkeypatch):
    s, oid = scene
    before = snapshot(s)
    original = Image.Image.save

    def fail_sheet(im, dest, *args, **kwargs):
        if str(dest).endswith("comparison.png"):
            raise OSError("sheet write failed")
        return original(im, dest, *args, **kwargs)

    monkeypatch.setattr(Image.Image, "save", fail_sheet)
    out = tmp_path / "child/board"
    with pytest.raises(OSError, match="sheet write failed"):
        inspect(s, oid, out, {"shift": move(s, oid)}, review_patches=[detail()])
    assert not list(out.parent.iterdir()) and snapshot(s) == before


def test_review_only_skips_paper_and_reports_outside_the_union(scene, tmp_path, monkeypatch):
    from img2drawing.authoring import inspect_tonal_proposals, tonal_preview

    s, oid = scene
    recorded = []
    old = s.render_at

    def track(n, path):
        recorded.append(n)
        return old(n, path)

    monkeypatch.setattr(s, "render_at", track)
    monkeypatch.setattr(tonal_preview, "gray", lambda *_: pytest.fail("unneeded measurement"))
    before = snapshot(s)
    # Two overlapping boxes cover just the old left edge. The new edge is outside.
    patches = [TonalPatch(str(x), (2, 2, 14, 47), (x, 0, x+15, 64)) for x in (11, 23)]
    opts = dict(observation_id=oid, reason="review both edges")
    with pytest.raises(ValueError, match="requires review_patches"):
        inspect_tonal_proposals(s, {"shift": move(s, oid)}, None, tmp_path/"bad", **opts)
    r = inspect_tonal_proposals(s, {"shift": move(s, oid)}, None, tmp_path/"visual",
                                review_patches=patches, **opts)
    assert recorded == [s.history_cursor] and snapshot(s) == before
    assert not r["baseline"] and r["proposals"]["shift"]["chains"] == {}
    changes = r["proposals"]["shift"]["changes"]
    assert changes["output_scale"] == 1
    assert changes["total"]["pixels"] > changes["outside_details"]["pixels"] > 0
    assert changes["outside_details"]["bounds"][0] >= 38
    assert changes["total"]["bounds"][0] < 38


def test_visible_difference_in_output_coordinates(tmp_path):
    from img2drawing.authoring.tonal_preview import _boxes, _changes

    base, edit = tmp_path/"base.png", tmp_path/"edit.png"
    im = Image.new("RGBA", (12, 8), (255, 255, 255, 255))
    im.save(base)
    im.putpixel((10, 5), (0, 0, 0, 0))  # White when composited.
    im.putpixel((2, 2), (0, 0, 0, 255))
    im.putpixel((5, 3), (0, 0, 0, 255))
    im.putpixel((6, 3), (255, 254, 255, 255))
    im.save(edit)
    patch = TonalPatch("both", (1, 1, 5, 4), (1, 1, 3, 2))
    boxes = _boxes([patch], (8, 12), (4, 6), 2)
    assert _changes(base, edit, boxes, 2) == {
        "output_scale": 2,
        "total": {"pixels": 3, "bounds": [2, 2, 7, 4]},
        "outside_details": {"pixels": 1, "bounds": [6, 3, 7, 4]},
    }
    assert _changes(edit, edit, boxes, 2)["total"] == {"pixels": 0, "bounds": None}

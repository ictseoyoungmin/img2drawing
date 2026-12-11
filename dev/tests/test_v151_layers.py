"""Layered split replay, bounded erasure and portable ORA publication."""

import errno
import os
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image
import pytest

from img2drawing import DrawingSession, RenderProfile
from img2drawing.authoring import (
    SemanticGroup, StrokeEdit, apply_stroke_edits, inspect_semantic_groups,
    preview_stroke_edits, record_semantic_groups,
)
from img2drawing.core.history import CanvasHistory
from img2drawing.render import eraser, layer_export
from img2drawing.timelapse.replay import ForwardHistoryReplay


PATH = ((4, 12), (20, 12), (36, 12), (50, 12))


def _session(tmp_path, mixed=True):
    ref = tmp_path / "reference.png"
    Image.new("RGB", (60, 32), "white").save(ref)
    profile = RenderProfile.mixed_media(60, 32) if mixed else RenderProfile.canonical(60, 32)
    s = DrawingSession.create(subject=ref, output_dir=tmp_path / "run", render_profile=profile)
    oid = s.observe("Horizontal line study")
    s.enable_layers()
    s.create_layer("lines", "Lines")
    s.draw(PATH, layer_id="lines", stroke_id="g", observation_id=oid)
    return s, oid


@pytest.mark.parametrize("mixed", [False, True])
def test_batch_split_anchors_and_legacy_replay(tmp_path, mixed):
    s, oid = _session(tmp_path, mixed)
    for sid in ("h", "cover"):
        s.draw(PATH, layer_id="lines", stroke_id=sid, observation_id=oid)
    original = s.drawing_state_hash()
    edits = [StrokeEdit(sid, PATH, split_at=1, new_stroke_id=sid + "2")
             for sid in ("h", "g")]
    kwargs = dict(reason="Split in place", observation_id=oid)
    preview = preview_stroke_edits(s, edits, tmp_path / "preview.png", **kwargs)
    assert s.drawing_state_hash() == original
    ids = apply_stroke_edits(s, edits, expected_action_digest=preview["action_digest"], **kwargs)
    assert len(ids) == 4
    assert s.drawing_state_hash() == preview["prospective_state_hash"]
    assert s.render_final(tmp_path / "committed.png").pixel_sha256 == preview["pixel_sha256"]
    s.undo(len(ids))
    assert s.drawing_state_hash() == original
    restored = DrawingSession.resume(s.checkpoint_path, subject=s.subject)
    restored.redo(len(ids))
    expected = ("g", "g2", "h", "h2", "cover")
    assert restored.layer_document.members["lines"] == expected
    history = restored._agent.history
    replay = ForwardHistoryReplay(history)
    for cursor in range(history.cursor + 1):
        assert replay.state_at(cursor).to_dict() == history.state_at(cursor).to_dict()

    # Existing histories have split metadata but no recorded insertion point.
    legacy = history.to_dict()
    for record in legacy["actions"]:
        record["payload"].pop("layer_insert_after", None)
    assert CanvasHistory.from_dict(legacy).layer_document.members["lines"] == (
        "g", "h", "cover", "h2", "g2")
    for key, value in (("layer_id", "drawing"), ("layer_insert_after", "cover")):
        forged = history.to_dict()
        forged["actions"][-1]["payload"][key] = value
        with pytest.raises(ValueError):
            CanvasHistory.from_dict(forged)


def test_nested_split_lineage_tracks_replacement_and_membership(tmp_path):
    s, oid = _session(tmp_path)
    groups = [SemanticGroup("line", ("g",))]
    plan = record_semantic_groups(s, groups, evidence="Trace the line")
    for source, tail in (("g", "middle"), ("middle", "end")):
        edit = StrokeEdit(source, tuple(s.current_stroke(source).points), split_at=1, new_stroke_id=tail)
        apply_stroke_edits(s, [edit], reason="Split stroke", observation_id=oid)
    for old, new in (("g", "start"), ("middle", "mid2"), ("end", "end2"), ("end2", "end3")):
        s.replace_stroke(old, s.current_stroke(old).points, stroke_id=new, reason="Revisit shape",
                         observation_id=oid)
    s = DrawingSession.resume(s.checkpoint_path, subject=s.subject)
    row = inspect_semantic_groups(s, plan)["groups"]["line"]
    assert row["current_ids"] == ["start"]
    assert row["unassigned_split_ids"] == ["mid2", "end3"]
    updated = record_semantic_groups(s, [*groups, SemanticGroup("end", ("mid2",))],
                                     evidence="Separate the end")
    rows = inspect_semantic_groups(s, updated)["groups"]
    assert rows["line"]["unassigned_split_ids"] == []
    assert rows["end"]["unassigned_split_ids"] == ["end3"]
    s.delete_stroke("mid2", reason="Remove middle")
    assert inspect_semantic_groups(s, plan)["groups"]["line"]["unassigned_split_ids"] == ["end3"]


@pytest.mark.parametrize("pressure", [None, (.1, .9)])
def test_erase_reserves_exact_clipped_bounds_before_footprint(tmp_path, monkeypatch, pressure):
    s, oid = _session(tmp_path)
    s.erase_path(((1, 12), (5, 12)), stroke_id="e", width=2, pressure=pressure,
                 observation_id=oid, reason="Local edit", layer_id="lines")
    stroke = s.current_stroke("e")
    options = dict(factor=2, hi_size=(120, 64), tooth=.4, paper_scale=1, paper_seed=1,
                   allow_pressure_lift=True)
    with Image.new("RGBA", (120, 64), "black") as image:
        budget = []
        x0, y0, x1, y1 = eraser.erase(image, stroke, reserve_work=budget.append, **options)
        assert budget == [(x1 - x0) * (y1 - y0)]
        assert x0 == 0 and budget[0] < 120 * 64

        def reject(work):
            raise ValueError("work exceeds test budget")

        def unexpected(*args):
            pytest.fail("footprint allocated before budget validation")

        monkeypatch.setattr(eraser, "_profiled_footprint", unexpected)
        monkeypatch.setattr(eraser, "_eraser_footprint", unexpected)
        with pytest.raises(ValueError, match="test budget"):
            eraser.erase(image, stroke, reserve_work=reject, **options)


def test_xml_error_leaves_no_output_and_legacy_layer_can_be_renamed(tmp_path):
    s, _ = _session(tmp_path)
    target = tmp_path / "art.ora"
    s.update_layer("lines", name="Page\x00lines")
    with pytest.raises(ValueError, match="XML"):
        s.export_openraster(target)
    assert not list(tmp_path.glob("art.*"))
    s.update_layer("lines", name='잉크 & "선" <1>')
    s.export_openraster(target)
    with ZipFile(target) as archive:
        xml = ElementTree.fromstring(archive.read("stack.xml"))
        assert xml.find("stack/layer").get("name") == '잉크 & "선" <1>'


def _no_links(*args):
    raise OSError(errno.EOPNOTSUPP, "Hard links unavailable")


def test_ora_on_volume_without_hard_links(tmp_path, monkeypatch):
    s, _ = _session(tmp_path)
    monkeypatch.setattr(os, "link", _no_links)
    target = tmp_path / "art.ora"
    result = s.export_openraster(target)
    with ZipFile(target) as archive:
        assert archive.testzip() is None
    resumed = DrawingSession.resume(target.with_suffix(".checkpoint.json"), subject=s.subject)
    assert resumed.render_final(tmp_path / "reopened.png").pixel_sha256 == result.canonical_pixel_sha256


def test_ora_copy_fallback_preserves_raced_target_and_cleans_failed_writes(tmp_path, monkeypatch):
    source, target = tmp_path / "stage", tmp_path / "published"
    source.write_bytes(b"new")
    target.write_bytes(b"unrelated")
    monkeypatch.setattr(os, "link", _no_links)
    with pytest.raises(FileExistsError):
        layer_export._publish_file(source, target)
    assert target.read_bytes() == b"unrelated"
    target.unlink()

    def fail(reader, writer):
        writer.write(b"incomplete")
        raise OSError(errno.ENOSPC, "Disk full")

    monkeypatch.setattr(layer_export.shutil, "copyfileobj", fail)
    with pytest.raises(OSError, match="Disk full"):
        layer_export._publish_file(source, target)
    assert not target.exists()

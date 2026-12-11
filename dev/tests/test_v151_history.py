"""History boundary cases for branch recovery, repair provenance and finish evidence."""

from dataclasses import replace
import json

import pytest

from img2drawing import DrawingIntent, DrawingSession, ReferenceAuthority, RenderProfile
from img2drawing.authoring import InkAction, InkArea, InkElement, apply_ink_actions


LINE = ((5, 10), (50, 15))


def _session(tmp_path, *, mixed=True, size=(64, 48), paper=(255, 255, 255, 255)):
    profile = (RenderProfile.mixed_media(*size, supersample=2) if mixed
               else RenderProfile.canonical(*size))
    return DrawingSession.create(
        canvas=size, output_dir=tmp_path / "session",
        reference_authority=ReferenceAuthority.imaginative(("test mark",)),
        intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"),
        render_profile=replace(profile, background_rgba=paper),
    )


@pytest.mark.parametrize("mixed", [False, True])
def test_rollback_and_resume_keep_sparse_generated_ids(tmp_path, mixed):
    s = _session(tmp_path, mixed=mixed)
    first = s.draw(LINE)
    s.draw(LINE)
    s.draw(LINE)
    s.undo(2)
    assert s.draw(LINE) == "h0004"
    with pytest.raises(ValueError, match="already exists"):
        s.draw(LINE, stroke_id=first)
    restored = DrawingSession.resume(s.checkpoint_path, output_dir=tmp_path / "branch")
    assert s.replace_stroke(first, LINE, reason="redraw") == "h0005"
    assert restored.replace_stroke(first, LINE, reason="redraw") == "h0005"
    assert restored.drawing_state_hash() == s.drawing_state_hash()


def test_generated_ids_skip_retired_and_current_ink(tmp_path):
    s = _session(tmp_path)
    oid = s.observe("Ink labels share the graphite ID namespace")
    mark = InkArea(((4, 4), (20, 4), (20, 20), (4, 4)))
    actions = [
        InkAction("a", "ink.add", "h0001", InkElement("h0001", mark, "form"), oid, "area", "add"),
        InkAction("b", "ink.delete", "h0001", None, oid, "area", "retire"),
        InkAction("c", "ink.add", "h0003", InkElement("h0003", mark, "form"), oid, "area", "add"),
    ]
    apply_ink_actions(s, actions)
    sid = s.draw(LINE)
    assert sid == "h0002"
    restored = DrawingSession.resume(s.checkpoint_path)
    assert restored.replace_stroke(sid, LINE, reason="redraw") == "h0004"


def test_resume_audits_correction_against_inspected_cursor(tmp_path):
    s = _session(tmp_path)
    oid = s.observe("Adjust the angle")
    s.draw(LINE, stroke_id="g", action_id="initial")
    s.inspect()
    rid = s.record_residual(
        observation_id=oid, observation="Angle too steep", scope="edge",
        severity="material", impact_rationale="Incorrect direction",
        responsible_premise="Slope", responsible_stroke_ids=("g",),
        planned_edit="Reduce slope", before_inspection_id=s.inspection_history[-1]["inspection_id"],
    )
    s.replace_stroke("g", ((5, 10), (50, 11)), stroke_id="g", action_id="accepted", reason="lift")
    s.inspect()
    s.record_correction(rid, action_ids=["accepted"], rationale="Angle corrected",
                        after_inspection_id=s.inspection_history[-1]["inspection_id"])
    s.draw(LINE, action_id="later")
    s.undo(2)
    # A valid retained correction may itself be ahead of the current cursor.
    assert DrawingSession.resume(s.checkpoint_path).history_cursor == 1
    payload = json.loads(s.checkpoint_path.read_text(encoding="utf-8"))
    payload["corrections"][0]["action_ids"] = ["later"]
    s.checkpoint_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="follows inspection"):
        DrawingSession.resume(s.checkpoint_path)
    payload["residuals"][0]["before_history_cursor"] = 0
    payload["corrections"][0].update(action_ids=["initial"], before_history_cursor=0)
    s.checkpoint_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="predates residual"):
        DrawingSession.resume(s.checkpoint_path)


def test_splice_validates_complete_path_and_preserves_redo(tmp_path):
    s = _session(tmp_path, size=(1024, 64))
    points = [(1023 * (i % 2), i) for i in range(50)]
    s.draw([points[0], *points[3:]], stroke_id="g")
    s.draw(LINE, stroke_id="later")
    s.undo()
    checkpoint = s.checkpoint_path.read_bytes()
    # Both inputs fit individually. The spliced path exceeds 50,000 pixels.
    with pytest.raises(ValueError, match="geometry budget"):
        s.replace_segment("g", 0, 1, points[:4], reason="add two turns")
    assert s.history_cursor == 1
    assert s.checkpoint_path.read_bytes() == checkpoint
    assert s.redo() == 2


def _finish(s):
    s.inspect()
    iid = s.inspection_history[-1]["inspection_id"]
    s.record_evidence_read(iid, artifact="raw_drawing")
    return s.finish(final_inspection_id=iid, rationale="Mechanical visibility check")


@pytest.mark.parametrize("alpha", [0, 123, 255])
def test_finish_checks_composed_pixels_on_translucent_paper(tmp_path, alpha):
    s = _session(tmp_path, paper=(218, 210, 185, alpha))
    s.enable_layers()
    s.create_layer("group", "Group", kind="group")
    s.move_layer("drawing", parent_id="group")
    s.draw(LINE)
    s.update_layer("group", opacity=0)
    with pytest.raises(ValueError, match="canvas is blank"):
        _finish(s)
    s.update_layer("group", opacity=1.0)
    _finish(s)
    assert DrawingSession.resume(s.checkpoint_path).finish_is_current


def test_finish_rejects_eraser_only(tmp_path):
    s = _session(tmp_path)
    s.erase_path(LINE, stroke_id="lift", width=4, reason="erase",
                 observation_id=s.observe("Lift only"))
    with pytest.raises(ValueError, match="canvas is blank"):
        _finish(s)
    assert s.finish_record is None

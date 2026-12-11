"""Batch speedups must preserve individual action boundaries and identities."""
from copy import deepcopy
import json

import pytest

from img2drawing import DrawingIntent, DrawingSession, ReferenceAuthority, RenderProfile
from img2drawing.authoring import StrokeEdit, apply_stroke_edits
from img2drawing.core.history import CanvasHistory
from img2drawing.core.layers import LayerDocument
from img2drawing.timelapse.replay import ForwardHistoryReplay


LINE = ((4, 8), (13, 11), (31, 9))


def _session(tmp_path, mixed, layers=True):
    factory = RenderProfile.mixed_media if mixed else RenderProfile.canonical
    session = DrawingSession.create(
        output_dir=tmp_path, canvas=(64, 48),
        intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"),
        reference_authority=ReferenceAuthority.imaginative(("Short lines",)),
        render_profile=factory(64, 48),
    )
    session.observe("An ascending line and a separate descending line")
    if layers:
        session.enable_layers()
        session.create_layer("upper", "Upper")
    return session


@pytest.mark.parametrize("mixed", [False, True])
@pytest.mark.parametrize("layers", [False, True])
def test_bulk_has_the_same_history_and_pixels_as_explicit_actions(tmp_path, mixed, layers):
    session = _session(tmp_path / "grouped", mixed, layers)
    control = _session(tmp_path / "control", mixed, layers)
    offset = session.history_cursor
    # Explicit names can occupy future automatic names or leave a gap.
    specs = [
        {"points": LINE, "action_id": f" vnext-{offset + 2:06d} ", "stroke_id": "h0070"},
        {"points": LINE, "layer_id": "upper" if layers else None},
        {"points": LINE, "action_id": "named"},
        {"points": LINE},
    ]
    ids = session.draw_many(iter(specs))
    assert ids == ["h0070", "h0071", "h0072", "h0073"]
    expected = [f"vnext-{offset + 2:06d}", f"vnext-{offset + 1:06d}",
                "named", f"vnext-{offset + 3:06d}"]
    for spec, aid in zip(specs, expected):
        control.draw(**{**spec, "action_id": aid})
    assert control._agent.to_dict() == session._agent.to_dict()
    assert control.render_final(tmp_path / "control.png").pixel_sha256 == (
        session.render_final(tmp_path / "batch.png").pixel_sha256)
    assert DrawingSession.resume(session.checkpoint_path).current_ir().to_dict() == (
        control.current_ir().to_dict())


@pytest.mark.parametrize("mixed", [False, True])
def test_append_runs_do_not_rebuild_document_or_replay_for_every_mark(tmp_path, mixed, monkeypatch):
    session = _session(tmp_path / "s", mixed)
    counts = {"documents": 0, "replays": 0}

    def count(cls, name, key):
        original = getattr(cls, name)

        def wrapped(*args, **kwargs):
            counts[key] += 1
            return original(*args, **kwargs)

        monkeypatch.setattr(cls, name, wrapped)

    count(LayerDocument, "__post_init__", "documents")
    count(CanvasHistory, "state_at", "replays")
    ids = session.draw_many({"points": LINE, "layer_id": "upper" if i % 2 else "drawing"}
                            for i in range(96))
    assert counts["documents"] < 16
    assert counts["replays"] < 16
    before = session.layer_document
    assert before.members == {"drawing": tuple(ids[::2]), "upper": tuple(ids[1::2])}
    counts.update(documents=0, replays=0)
    edits = [StrokeEdit(sid, ((4, 8), (14, 9), (31, 10))) for sid in ids]
    apply_stroke_edits(session, edits, observation_id=session.observation_history[0]["observation_id"],
                       reason="Raise the ends")
    assert counts["documents"] < 16
    assert counts["replays"] < 16
    assert session.layer_document == before
    assert all(s.points[-1] == (31, 10) for s in session.current_ir().strokes)


@pytest.mark.parametrize("mixed", [False, True])
def test_failed_branch_restores_redo_and_reserves_old_action_ids(tmp_path, mixed, monkeypatch):
    session = _session(tmp_path / "s", mixed)
    ids = session.draw_many([LINE] * 5)
    session.undo(2)
    checkpoint = session.checkpoint_path.read_bytes()
    before = session._agent.to_dict()
    with pytest.raises(ValueError, match="already exists"):
        session.draw_many([LINE, {"points": LINE, "stroke_id": ids[2]}])
    assert session._agent.to_dict() == before
    with monkeypatch.context() as patch:
        def unavailable(*args):
            raise OSError("out of space")
        patch.setattr(session, "_write_checkpoint", unavailable)
        with pytest.raises(OSError, match="space"):
            session.draw_many([LINE] * 3)
    assert session._agent.to_dict() == before
    assert session.checkpoint_path.read_bytes() == checkpoint
    session.redo(2)
    assert session.layer_document.members["drawing"] == tuple(ids)
    session.undo(2)
    assert session.draw_many([LINE] * 2) == ["h0006", "h0007"]
    restored = DrawingSession.resume(session.checkpoint_path)
    assert restored.draw_many([LINE] * 2) == ["h0008", "h0009"]
    names = [(a.provenance or {}).get("action_id") for a in restored._agent.history.actions]
    assert names[-4:] == [f"vnext-{n:06d}" for n in (8, 9, 10, 11)]


@pytest.mark.parametrize("mixed", [False, True])
def test_redo_corruption_and_replaced_log_are_never_hidden_by_batch_indexes(tmp_path, mixed):
    session = _session(tmp_path / "s", mixed)
    session.draw_many([LINE] * 8)
    session.undo(3)
    raw = json.loads(session.checkpoint_path.read_text())["history"]
    for alteration in ({"layer_id": "absent"}, {"stroke": raw["actions"][2]["payload"]["stroke"]},
                       {"layer_insert_after": "h0001"}):
        data = deepcopy(raw)
        data["actions"][-1]["payload"].update(alteration)
        with pytest.raises(ValueError):
            CanvasHistory.from_dict(data)
    history = CanvasHistory.from_dict(raw)
    history.state_at()
    history.actions[2] = deepcopy(history.actions[2])
    history.actions[2].payload["layer_id"] = "absent"
    with pytest.raises(ValueError, match="unknown layer"):
        history.state_at()


@pytest.mark.parametrize("mixed", [False, True])
def test_layered_lock_rejection_and_split_after_rename(tmp_path, mixed):
    session = _session(tmp_path / "s", mixed)
    aid = session.observation_history[0]["observation_id"]
    session.draw_many([{"points": LINE, "stroke_id": "a", "layer_id": "upper"},
                       {"points": LINE, "stroke_id": "b"}])
    session.update_layer("upper", locked=True)
    before = session._agent.to_dict()
    with pytest.raises(ValueError, match="locked"):
        apply_stroke_edits(session, [StrokeEdit("b", LINE), StrokeEdit("a", LINE)],
                           observation_id=aid, reason="Lock check")
    assert session._agent.to_dict() == before
    session.update_layer("upper", locked=False)
    session.replace_stroke("a", LINE, stroke_id="renamed", reason="Update")
    session.draw_many([LINE] * 3, layer_id="upper")
    old = session.layer_document
    apply_stroke_edits(session, [StrokeEdit("b", LINE), StrokeEdit("renamed", LINE, split_at=1,
                        new_stroke_id="tail")], observation_id=aid, reason="Separate sections")
    assert session.layer_document.members["upper"] == ("renamed", "tail", *old.members["upper"][1:])
    history = session._agent.history
    replay = ForwardHistoryReplay(history)
    for cursor in range(history.cursor + 1):
        assert replay.state_at(cursor).to_dict() == history.state_at(cursor).to_dict()


@pytest.mark.parametrize("mixed", [False, True])
def test_rollback_keeps_high_water_even_after_named_branch(tmp_path, mixed):
    session = _session(tmp_path / "s", mixed)
    session.draw_many([LINE] * 4)
    session.undo(3)
    session.draw(LINE, stroke_id="named")
    with pytest.raises(ValueError, match="already exists"):
        session.draw_many([LINE, {"points": LINE, "stroke_id": "named"}])
    assert session.draw_many([LINE, LINE]) == ["h0006", "h0007"]


@pytest.mark.parametrize("mixed", [False, True])
def test_large_snapshot_is_detached_from_the_next_edit(tmp_path, mixed):
    session = _session(tmp_path / "s", mixed)
    ids = session.draw_many([LINE] * 20, metadata={"anchors": {"ids": [1, 2]}})
    before = session.drawing_state_hash()
    view = session.current_ir()
    view.strokes[0].tool_state["provenance"]["metadata"]["anchors"]["ids"].clear()
    view.strokes[1].points.clear()
    view.strokes[2].pressure.clear()
    view.strokes.clear()
    assert session.drawing_state_hash() == before
    session.draw_many([LINE] * 3)
    assert session.layer_document.members["drawing"][:20] == tuple(ids)


def test_released_layered_batch_fingerprint(tmp_path):
    # Captured from the v1.5.1 wheel with authoring_scale.py --count 100 --layers.
    session = DrawingSession.create(
        canvas=(256, 256), output_dir=tmp_path / "source",
        reference_authority=ReferenceAuthority.imaginative(("Synthetic strokes",)),
        intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"),
        render_profile=RenderProfile.canonical(256, 256),
    )
    session.enable_layers()
    ids = session.draw_many([((i, i), (i + 4, i + 6)) for i in range(100)])
    session.replace_stroke(ids[50], ((12, 16), (18, 25)), reason="Change slope")
    assert json.loads(session.checkpoint_path.read_text())["digests"] == {
        "action_log_sha256": "b33246201e4ff6d67e81a8ebe1b2e1926bb2a88fc83f72b8fc0217fd08d3194b",
        "drawing_state_hash": "981c73df6fcae49671e0ab0b809bab820e4b11dae9ceed61b6884f9b64273242",
    }


def test_unsealed_mixed_path_blocks_unrelated_edit_before_append(tmp_path):
    from img2drawing.core.ir import Stroke
    session = _session(tmp_path / "s", mixed=True, layers=False)
    first, second = session.draw_many([LINE, LINE])
    history = session._agent.history
    history.state_at()  # Warm the sealed prefix, then replace one public record.
    original = history.actions[0]
    history.actions[0] = deepcopy(original)
    history.actions[0].payload["stroke"]["points"] = [[2, 2], [2, 2]]
    before = history.to_dict()
    hint = history._next_id
    with pytest.raises(ValueError, match="distinct finite"):
        history.replace_stroke(second, Stroke(list(LINE)), new_stroke_id=second)
    assert history.to_dict() == before
    assert history._next_id == hint
    history.actions[0] = original
    assert history.replace_stroke(second, Stroke(list(LINE)), new_stroke_id=second) == second
    assert history.state_at().element_order == [first, second]


@pytest.mark.parametrize("kind", ["add", "replace", "segment"])
@pytest.mark.parametrize("layers", [False, True])
def test_malformed_mixed_redo_path_rejected_on_resume(tmp_path, kind, layers):
    from img2drawing.core.digest import sha256_obj
    session = _session(tmp_path / "s", mixed=True, layers=layers)
    sid = session.draw(LINE)
    if kind == "add":
        session.draw(LINE)
    elif kind == "replace":
        session.replace_stroke(sid, LINE, stroke_id=sid, reason="Change direction")
    else:
        session.replace_segment(sid, 0, 2, LINE, lock_boundaries=False, reason="Change arc")
    session.undo()
    data = json.loads(session.checkpoint_path.read_text())
    actions = data["history"]["actions"]
    payload = actions[-1]["payload"]
    (payload if kind == "segment" else payload["stroke"])["points"] = [[2, 2], [2, 2]]
    # The active state still matches and the action hash is recomputed. Only
    # full hidden-tail validation can reject this before a future redo.
    data["digests"]["action_log_sha256"] = sha256_obj(actions)
    session.checkpoint_path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="distinct finite"):
        DrawingSession.resume(session.checkpoint_path)

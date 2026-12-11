"""Mixed comparison shares one baseline and never commits a winning edit."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image

from img2drawing import DrawingIntent, DrawingSession, RenderProfile
from img2drawing.authoring import (
    InkAction, InkElement, StrokeEdit, TonalAreaPlan, apply_element_edits,
    apply_ink_actions, inspect_tonal_proposals, prepare_element_edits,
    prepare_element_transform, solid_ink, tonal_preview,
)
from img2drawing.inspection import TonalPatch
from img2drawing.session import fork_session


def rect(x, y, w, h):
    return ((x, y), (x+w, y), (x+w, y+h), (x, y+h), (x, y))


def ink(oid, name, paint, region, holes=()):
    mark = solid_ink(region, paint=paint, holes=holes)
    return InkAction("add-" + name, "ink.add", name, InkElement(name, mark, "value"),
                     oid, "explicit sample", "compare value changes")


@pytest.fixture
def scene(tmp_path):
    ref = tmp_path / "paper.png"
    Image.new("RGB", (96, 64), "white").save(ref)
    s = DrawingSession.create(subject=ref, output_dir=tmp_path / "session",
        intent=DrawingIntent(drawing_mode="croquis", finish_intent="subject"),
        render_profile=RenderProfile.mixed_media(96, 64, supersample=2, screentones=False))
    oid = s.observe("uninterrupted graphite and ink")
    s.draw(((12, 12), (30, 12), (62, 12)), stroke_id="line", observation_id=oid)
    apply_ink_actions(s, [ink(oid, "solid", "black", rect(20, 20, 48, 26))])
    return s, oid


def move(s, oid):
    return prepare_element_transform(s, ("line", "solid"), (1, 0, 0, 1, 12, 0),
        action_ids=("move-line", "move-solid"), observation_id=oid, reason="shift pair")


def inspect(s, oid, out, proposals, **kwargs):
    patches = [TonalPatch(name, box, box) for name, box in
               (("left", (23, 26, 27, 32)), ("middle", (39, 26, 43, 32)))]
    return inspect_tonal_proposals(s, proposals, {"across": patches, "return": patches[::-1]},
        out, observation_id=oid, reason="inspect planes", **kwargs)


def snapshot(s):
    return (s.history_cursor, s.drawing_state_hash(), s.finish_is_current,
            s.checkpoint_path.read_bytes(), s.observation_history, s.inspection_history)


def test_same_base_one_render_per_alternative_and_exact_apply(scene, tmp_path, monkeypatch):
    s, oid = scene
    comparison = s.observe("verify a shared interval")
    s.inspect(supersample=2)
    iid = s.inspection_history[-1]["inspection_id"]
    s.record_evidence_read(iid, artifact="raw_drawing")
    s.finish(final_inspection_id=iid, rationale="visible mechanical fixture")
    assert s.finish_is_current
    before = snapshot(s)
    plans = [TonalAreaPlan("mass", "ink", "visible interval", rect(23, 26, 4, 6),
                           0, .5, .5, (0, 1))]
    white = ink(oid, "glint", "white", rect(21, 21, 40, 20), (rect(35, 23, 15, 15),))
    choices = {"shift": move(s, oid),
               "soften": {"edits": [StrokeEdit("line", ((12, 13), (30, 13), (62, 13)))]},
               "glint": prepare_element_edits(s, [white]),
               "lift": {"retire_ids": ["line"]}}
    # Probe both material routes and render counts, including duplicate patch chains.
    calls = []

    def count(obj, attr):
        method = getattr(obj, attr)
        def counted(*args, **kwargs):
            calls.append(attr)
            return method(*args, **kwargs)
        monkeypatch.setattr(obj, attr, counted)

    count(s, "render_at")
    count(tonal_preview, "preview_element_edits")
    count(tonal_preview, "preview_stroke_edits")
    folder = tmp_path / "new" / "compare"
    work = 6 * 96 * 64 * 4
    with pytest.raises(ValueError, match="budget"):
        inspect(s, comparison, folder, choices, max_pixel_work=work - 1)
    assert not folder.parent.exists() and not calls
    report = inspect(s, comparison, folder, choices, plans=plans, max_pixel_work=work)
    assert calls == ["render_at", "render_at", "preview_element_edits",
                     "preview_stroke_edits", "preview_element_edits", "preview_stroke_edits"]
    assert snapshot(s) == before and report["pixel_work_upper_bound"] == work
    assert report["artistic_verdict"] == "NOT_EVALUATED"
    results = report["proposals"]
    assert list(results) == list(choices)
    assert len(list(folder.iterdir())) == 8
    for i, item in enumerate(results.values(), 1):
        path = Path(item["image"])
        assert path == folder / f"candidate-{i:02d}.png"
        m = json.loads(path.with_suffix(".render.json").read_text())
        assert m["artifact"]["file"] == path.name
        assert m["artifact"]["png_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert m["artifact"]["pixel_sha256"] == item["preview"]["pixel_sha256"]
        assert item["preview"]["base_state_hash"] == before[1]
        assert item["areas"][0]["target_before"]["mean_darkness"] > .99
    assert results["soften"]["areas"][0]["target_after"]["mean_darkness"] > .99
    assert results["shift"]["areas"][0]["target_after"]["mean_darkness"] < .01
    glint = results["glint"]
    # White paint lightens the first patch but the hole leaves the second black.
    a, b = glint["chains"]["across"]["patches"]
    assert a["drawing"]["mean_darkness"] < .01 and b["drawing"]["mean_darkness"] > .99
    assert glint["areas"][0]["target_removed_mean"] > .99
    for selected in ("shift", "glint"):
        fork = fork_session(s, tmp_path / selected)
        proposal, preview = choices[selected], results[selected]["preview"]
        assert proposal.action_digest == preview["action_digest"]
        ids = apply_element_edits(fork, proposal)
        assert not fork.finish_is_current
        assert fork.drawing_state_hash() == preview["prospective_state_hash"]
        assert fork.authored_elements(element_type="ink")[-1].observation_ids[-1] == oid
        fork.undo(len(ids))
        assert fork.drawing_state_hash() == before[1]
        fork.redo(len(ids))
        reopened = DrawingSession.resume(fork.checkpoint_path, subject=s.subject)
        assert reopened.render_final(tmp_path / (selected + ".png")).pixel_sha256 == preview["pixel_sha256"]
    assert snapshot(s) == before


@pytest.mark.parametrize("case,error", [
    ("cursor", "cursor"), ("branch", "state"), ("profile", "profile"),
    ("tamper", "prepared actions"), ("locked", "locked"),
    ("observation", "unknown observation_id"), ("subject", "subject changed"),
])
def test_later_rejection_preserves_history_and_destination(scene, tmp_path, case, error):
    s, oid = scene
    proposal = move(s, oid)
    if case == "branch":
        s.undo()
        s.draw(((2, 8), (20, 13)), observation_id=oid)
        assert s.history_cursor == proposal.base_cursor
    elif case == "cursor":
        s.draw(((2, 8), (20, 13)), observation_id=oid)
    elif case == "profile":
        proposal = replace(proposal, profile_digest="0" * 64)
    elif case == "tamper":
        proposal.actions[0].metadata["changed"] = True
    elif case == "locked":
        s.enable_layers()
        s.create_layer("outer", "Hidden", kind="group")
        s.create_layer("inner", "Paint", parent_id="outer")
        s.assign_elements(["solid"], "inner")
        s.update_layer("outer", visible=False, locked=True)
        proposal = replace(proposal, base_cursor=s.history_cursor,
                           base_state_hash=s.drawing_state_hash())
    elif case == "subject":
        Image.new("RGB", (96, 64), "black").save(s.subject)
    else:
        oid = "missing"
    before = snapshot(s)
    folder = tmp_path / "out"
    with pytest.raises(ValueError, match=error):
        inspect(s, oid, folder, {"first": {"retire_ids": ["line"]}, "second": proposal})
    assert snapshot(s) == before and not folder.exists()
    assert not list(tmp_path.glob(".img2drawing-tonal-*"))


def test_ink_only_receipt_requires_comparison_and_action_observations(scene, tmp_path):
    s, oid = scene
    valid = move(s, oid)
    before = snapshot(s)
    out = tmp_path / "bad"
    for invalid in ({"proposal": valid}, valid.actions, {"unknown": 1}):
        with pytest.raises(ValueError, match="unsupported"):
            inspect(s, oid, out, {"wrapped": invalid})
    for missing in ("absent", "", None):
        with pytest.raises(ValueError, match="observation_id"):
            inspect(s, missing, out, {"typed": valid})
    other = fork_session(s, tmp_path / "other")
    only_there = other.observe("unavailable in the original")
    receipt = prepare_element_edits(other, [ink(only_there, "other", "white", rect(1, 1, 10, 10))])
    with pytest.raises(ValueError, match="recorded observation"):
        inspect(s, oid, out, {"missing": receipt})
    assert not out.exists() and snapshot(s) == before


def test_failed_publication_preserves_competing_file(scene, tmp_path, monkeypatch):
    s, oid = scene
    before = snapshot(s)
    folder = tmp_path / "receipt"
    publish = tonal_preview._publish_file

    def race(source, dest):
        if dest.name.endswith(".json"):
            dest.write_bytes(b"unrelated")
        return publish(source, dest)
    monkeypatch.setattr(tonal_preview, "_publish_file", race)
    with pytest.raises(FileExistsError):
        inspect(s, oid, folder, {"change": move(s, oid)})
    assert [p.read_bytes() for p in folder.iterdir()] == [b"unrelated"]
    with pytest.raises(FileExistsError):
        inspect(s, oid, folder, {"change": move(s, oid)})
    assert snapshot(s) == before
    assert not list(tmp_path.glob(".img2drawing-tonal-*"))


@pytest.mark.parametrize("failure", ["interrupt", "subject", "occupied"])
def test_late_preview_failure_never_publishes_a_partial_pair(scene, tmp_path, monkeypatch, failure):
    s, oid = scene
    out = tmp_path / "out"
    before = snapshot(s)
    preview = tonal_preview.preview_element_edits

    def after_second(session, proposal, path):
        assert not out.exists()
        result = preview(session, proposal, path)
        if failure == "interrupt":
            raise InterruptedError("interrupted preview")
        if failure == "subject":
            Image.new("RGB", (96, 64), "gray").save(s.subject)
        else:
            out.mkdir()  # A competing caller reserves the directory while we render.
        return result

    monkeypatch.setattr(tonal_preview, "preview_element_edits", after_second)
    errors = {"interrupt": InterruptedError, "subject": ValueError, "occupied": FileExistsError}
    with pytest.raises(errors[failure]):
        inspect(s, oid, out, {"first": {"retire_ids": ["line"]}, "next": move(s, oid)})
    if failure == "occupied":
        assert out.is_dir() and not list(out.iterdir())
    else:
        assert not out.exists()
    assert not list(tmp_path.glob(".img2drawing-tonal-*"))
    assert snapshot(s) == before


def test_guided_reserve_example(tmp_path, monkeypatch):
    """Keep the executable skill route in sync with guarded comparisons."""
    from pathlib import Path
    import re
    import tempfile
    guide = (Path(__file__).resolve().parents[2] / "skills" / "img2drawing"
             / "references" / "api" / "layers-and-exchange.md")
    example, = re.findall(r"```python\n(# mixed-tonal-comparison\n.*?)\n```",
                          guide.read_text(encoding="utf-8"), flags=re.S)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    scope = {}
    exec(compile(example, str(guide), "exec"), scope)
    proposals = scope["report"]["proposals"]
    comparison = scope["report"]["comparison"]
    assert comparison["preview_only"] and comparison["detail_order"] == ["support"]
    assert comparison["edit_order"] == ["soften", "shorten", "both"]
    with Image.open(comparison["image"]) as sheet:
        sheet.verify()

    def darkness(name, label):
        patches = proposals[name]["chains"]["turn"]["patches"]
        patch, = (p for p in patches if p["label"] == label)
        return patch["drawing"]["mean_darkness"]

    # The two ink edits both recover the light. Only one also reaches the foot.
    assert darkness("soften", "light") > .99
    assert darkness("shorten", "light") < .01
    assert darkness("both", "light") < .01
    assert darkness("shorten", "contact") < .01
    assert darkness("both", "contact") > .99
    assert scope["s"].drawing_state_hash() == proposals["both"]["preview"]["prospective_state_hash"]

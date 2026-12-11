"""Synthetic evidence only. No private artwork or evaluator outcome belongs in CI."""
import json
from pathlib import Path

from PIL import Image, PngImagePlugin
import pytest

from img2drawing import DrawingSession, DrawingIntent
from dev.benchmarks.drawing_quality import protocol as qa


@pytest.fixture
def pair(tmp_path, monkeypatch):
    monkeypatch.setitem(qa.CASES, "A", ((72, 60), "pencil", 2, 30))
    ref = tmp_path / "reference.png"
    info = PngImagePlugin.PngInfo()
    info.add_text("author", "secret")
    Image.new("RGB", (60, 60), "tan").save(ref, pnginfo=info)
    case = qa.seal_case("A", ref, prompt="Draw in pencil", primary="Which turn reads?",
                        relations=["bend", "return"], crops=[[5, 5, 20, 20], [10, 8, 25, 40]])
    builds = {arm: {"wheel": i*64, "skill": "c"*64} for arm, i in zip(qa.ARMS, "ab")}
    key = qa.assign(case, builds, dict(model="test", effort="fixed", runtime="local", hardware="cpu"))
    runs = []
    for i, arm in enumerate(key["order"]):
        root = tmp_path / arm
        s = DrawingSession.create(subject=ref, output_dir=root, canvas=(72, 60),
                                  intent=DrawingIntent(drawing_mode="free_draw", finish_intent="subject"))
        s.draw([(6, 8), (17, 22)])
        s.undo()
        s.draw([(6, 8), (18, 31 + i)])
        s.inspect(supersample=s.render_profile.supersample, registration=qa.Registration.fit((60, 60), (72, 60)))
        s.record_evidence_read("000001", artifact="raw_drawing")
        s.finish(final_inspection_id="000001", rationale="Synthetic visible diagonal")
        s.checkpoint()
        s.render_final(root / "final.png")
        runs.append(dict(arm=arm, worker=f"test-{i}", png=root / "final.png",
                         checkpoint=s.checkpoint_path, started=100, ended=130, actions=2,
                         cursor=1, audited=True, finished=True, inspections=1,
                         observations=len(s.observation_history)))
    return case, key, runs


def freeze(pair):
    case, key, args = pair
    runs = [qa.freeze_run(case, key, **kwargs) for kwargs in args]
    return qa.make_packet(case, key, case["reference"], runs,
                          Path(case["reference"]).parent / "blind")


def vote(packet, person, primary="left", overall="tie", flag=False):
    return qa.lock_review(packet, person, primary=primary, overall=overall, first_read="A turn",
                          evidence={"bend": "Visible", "return": "Shorter on left"},
                          critical={"right": ["bend"]} if flag else {})


def test_masked_round_trip_and_lock(pair):
    case, key, _ = pair
    receipt = freeze(pair)
    folder = Path(receipt["directory"])
    public = json.loads((folder / "packet.json").read_bytes())
    assert set(public) == {"binding", "primary", "relations", "files", "schema", "digest"}
    assert len(public["files"]) == 12 and "secret" not in json.dumps(public)
    for name in public["files"]:
        with Image.open(folder / name) as view:
            assert not view.info and view.mode == "RGB"
            if name.startswith("crop-1"):
                assert view.size == (15, 15)
    votes = [vote(public, "one"), vote(receipt, "two")]
    result = qa.decode(case, key, receipt, votes)
    assert result["result"] == key["sides"]["left"] and result["eligible"]
    assert not qa.decision([result]*4, mechanics=True)["supported"]
    with pytest.raises(FileExistsError):
        freeze(pair)
    with pytest.raises(ValueError, match="independent"):
        qa.decode(case, key, receipt, votes[:1]*2)
    votes[0]["primary"] = "right"
    with pytest.raises(ValueError, match="changed review"):
        qa.decode(case, key, receipt, votes)
    (folder / "whole-left.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="packet changed"):
        qa.decode(case, key, receipt, votes)


def test_blind_rule_disputes_and_abstention(pair):
    case, key, _ = pair
    receipt = freeze(pair)
    def resolve(*votes):
        return qa.decode(case, key, receipt, votes)
    a, b = vote(receipt, "1"), vote(receipt, "2", flag=True)
    assert resolve(a, b)["result"] == "inconclusive"
    assert resolve(a, b, vote(receipt, "3", flag=True))["defects"][key["sides"]["right"]] == ["bend"]
    assert not any(resolve(a, b, vote(receipt, "3"))["defects"].values())
    assert resolve(a, vote(receipt, "2", overall="right"))["result"] == "tie"
    assert resolve(a, vote(receipt, "2", primary="uncertain"))["result"] == "inconclusive"


@pytest.mark.parametrize("change", [{"actions": 1}, {"actions": True}, {"finished": False},
                                    {"started": 140}, {"ended": float("nan")}, {"inspections": 3}])
def test_run_claims_checked(pair, change):
    case, key, args = pair
    with pytest.raises(ValueError):
        qa.freeze_run(case, key, **(args[0] | change))


@pytest.mark.parametrize("change", [{"ended": 131}, {"audited": False}, {"stop": "timeout"}])
def test_failed_attempts_retained_but_blocked(pair, change):
    case, key, args = pair
    args[0].update(change)
    packet = freeze(pair)
    verdict = qa.decode(case, key, packet, [vote(packet, "a"), vote(packet, "b")])
    assert not verdict["eligible"] and verdict["result"] == "inconclusive"


def test_precommitments_and_source_receipts(pair):
    case, key, args = pair
    with pytest.raises(ValueError, match="changed case"):
        qa.freeze_run(case | {"max_seconds": 100}, key, **args[0])
    key["order"].reverse()
    with pytest.raises(ValueError, match="changed assignment"):
        freeze(pair)
    key["order"].reverse()
    packet = freeze(pair)
    args[1]["checkpoint"].write_bytes(b"replaced")
    with pytest.raises(ValueError, match="frozen artifact"):
        qa.decode(case, key, packet, [vote(packet, "a"), vote(packet, "b")])


def test_decision_thresholds():
    def result(case_id, vote, **overrides):
        fields = dict(case_id=case_id, reference=case_id, workers=[case_id+"a", case_id+"b"],
                      calibration=False, eligible=True, result=vote, conditions="same",
                      defects={"candidate": []})
        return qa._seal("verdict", **(fields | overrides))
    winners = [result(c, "candidate") for c in "ABC"]
    for vote, expected in (("candidate", True), ("tie", True), ("baseline", False),
                           ("inconclusive", False)):
        four = winners + [result("D", vote)]
        assert qa.decision(four, mechanics=True)["supported"] is expected
        assert not qa.decision(four, mechanics=False)["supported"]
    for changed in ({"reference": "A"}, {"calibration": True}, {"eligible": False},
                    {"conditions": "different"}, {"defects": {"candidate": ["bend"]}}):
        assert not qa.decision(winners + [result("D", "candidate", **changed)], mechanics=True)["supported"]


@pytest.mark.parametrize("no_ffmpeg", [False, True])
def test_replay_audits_are_bound_to_both_frozen_drawings(pair, tmp_path, monkeypatch, no_ffmpeg):
    from dev.benchmarks.drawing_quality.replay import audit_replay, check_audits

    if no_ffmpeg:
        monkeypatch.setenv("PATH", "")
    case, key, _ = pair
    receipt = freeze(pair)
    audits = [audit_replay(case, key, run, tmp_path / f"export-{i}")
              for i, run in enumerate(receipt["runs"])]
    check_audits(receipt, audits[::-1])
    assert all(a["cursors"] == [0, 1] and a["pixel_work"] == 2 * 72 * 60 * 16
               and 1 <= a["gif"]["distinct"] <= a["gif"]["decoded"] <= 2 for a in audits)
    if no_ffmpeg:
        assert all(a["backend"]["selected"] == "canonical" for a in audits)
    with pytest.raises(ValueError, match="matching replay"):
        check_audits(receipt, [audits[0]] * 2)
    with pytest.raises(FileExistsError):
        audit_replay(case, key, receipt["runs"][0], tmp_path / "export-0")
    audits[1]["cursors"][0] = 1
    with pytest.raises(ValueError, match="changed audit"):
        check_audits(receipt, audits)


def test_normalized_portrait_requires_explicit_case_and_changes_binding(tmp_path):
    ref = tmp_path / "reference.png"
    Image.new("RGB", (60, 60), "white").save(ref)
    args = dict(prompt="portrait", primary="gaze", relations=["lid", "cheek"],
                crops=[(1, 1, 20, 12), (2, 9, 22, 32)])
    legacy = qa.seal_case("A", ref, **args)
    normalized = qa.seal_case("A", ref, normalized_portrait=True, **args)
    assert legacy == qa.seal_case("A", ref, normalized_portrait=False, **args)
    assert normalized["profile"] == qa.RenderProfile.opacity_normalized(768, 960).digest()
    assert legacy["digest"] != normalized["digest"]
    for case, flag in (("A", 1), ("B", True), ("C", True), ("D", True)):
        with pytest.raises(ValueError, match="normalized portrait"):
            qa.seal_case(case, ref, normalized_portrait=flag, **args)

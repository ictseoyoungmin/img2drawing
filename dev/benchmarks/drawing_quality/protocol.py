"""Private, digest-bound comparison records. Only the masked packet leaves the curator."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps

from img2drawing import DrawingSession, RenderProfile
from img2drawing.inspection import Registration


# Canvas, final visible medium, committed actions, wall seconds.
CASES = {"A": ((768, 960), "pencil", 1200, 1800),
         "B": ((1024, 1024), "ink", 1200, 1800),
         "C": ((1024, 1280), "mixed", 1600, 2400),
         "D": ((1280, 960), "ink", 1800, 2700)}
ARMS = ("baseline", "candidate")
SIDES = ("left", "right")
CHOICES = (*SIDES, "tie", "uncertain")


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def file_digest(path):
    with Path(path).open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
        return digest.hexdigest()


def _seal(kind, **data):
    body = json.loads(json.dumps(data, allow_nan=False))
    body["schema"] = "img2drawing.drawing_quality." + kind + ".v1"
    return dict(body, digest=_digest(body))


def _check(kind, record):
    body = dict(record)
    expected = body.pop("digest", None)
    _require(body.get("schema") == "img2drawing.drawing_quality." + kind + ".v1"
             and _digest(body) == expected, "invalid or changed " + kind)


def seal_case(case_id, reference, *, prompt, primary, relations, crops, calibration=False,
              normalized_portrait=False):
    """Freeze the private brief. Crop coordinates are registered canvas pixels."""
    _require(case_id in CASES and type(calibration) is bool, "unknown case or calibration")
    _require(type(normalized_portrait) is bool and (not normalized_portrait or case_id == "A"),
             "normalized portrait is available only for A")
    size, medium, actions, seconds = CASES[case_id]
    _require(_text(prompt) and _text(primary) and isinstance(relations, (list, tuple))
             and relations and all(map(_text, relations)) and len(set(relations)) == len(relations),
             "supply a prompt, primary question and distinct relation names")
    _require(2 <= len(crops) <= 3, "choose two or three crops")
    for box in crops:
        _require(len(box) == 4 and all(type(n) is int for n in box)
                 and 0 <= box[0] < box[2] <= size[0] and 0 <= box[1] < box[3] <= size[1],
                 "invalid crop")
    _require(len(set(map(tuple, crops))) == len(crops), "duplicate crop")
    profile = (RenderProfile.canonical(*size) if medium == "pencil" else
               RenderProfile.mixed_media(*size, supersample=2, screentones=False))
    if normalized_portrait:
        profile = RenderProfile.opacity_normalized(*size)
    with Image.open(reference) as im:
        registration = Registration.fit(im.size, size).to_dict()
    return _seal("case", case_id=case_id, prompt=prompt, primary=primary, relations=relations,
                 calibration=calibration, reference=str(Path(reference).resolve()),
                 reference_digest=file_digest(reference), profile=profile.digest(),
                 registration=registration, medium=medium, crops=crops,
                 max_actions=actions, max_seconds=seconds)


def assign(case, builds, environment):
    """Draw worker order and display mapping independently. Keep this record private."""
    _check("case", case)
    _require(set(builds) == set(ARMS), "both builds required")
    for build in builds.values():
        _require(set(build) == {"wheel", "skill"} and all(
            isinstance(d, str) and re.fullmatch("[a-f0-9]{64}", d) for d in build.values()),
            "wheel and skill SHA-256 required")
    _require(case["calibration"] or builds["baseline"] != builds["candidate"],
             "held-out builds must differ")
    _require(all(_text(environment.get(field)) for field in ("model", "effort", "runtime", "hardware")),
             "incomplete environment")
    def permutation():
        return ARMS if secrets.randbits(1) else ARMS[::-1]
    return _seal("assignment", case=case["digest"], builds=builds, environment=environment,
                 nonce=secrets.token_hex(16), order=permutation(), sides=dict(zip(SIDES, permutation())))


def _binding(case, key):
    _check("case", case)
    _check("assignment", key)
    _require(key["case"] == case["digest"] and file_digest(case["reference"]) == case["reference_digest"],
             "case or reference mismatch")


def freeze_run(case, key, arm, *, worker, png, checkpoint, started, ended, actions, cursor,
               audited, finished, inspections, observations, limits="", stop="complete"):
    """Check retained session evidence. Unverifiable attempts cannot win."""
    _binding(case, key)
    _require(arm in ARMS and _text(worker) and _text(stop) and isinstance(limits, str),
             "invalid worker or stop reason")
    _require(all(type(t) in (int, float) and math.isfinite(t) for t in (started, ended))
             and 0 <= started < ended, "invalid wall times")
    _require(all(type(n) is int and n >= 0 for n in (actions, cursor, inspections, observations))
             and type(audited) is bool and type(finished) is bool, "invalid count or status")
    checkpoint, png = Path(checkpoint).resolve(), Path(png).resolve()
    opened = DrawingSession.resume(checkpoint, subject=case["reference"])
    ledger = json.loads(checkpoint.read_bytes())["executed_action_ids"]
    _require(len(set(ledger)) == len(ledger) == actions >= cursor == opened.history_cursor
             and opened.render_profile.digest() == case["profile"]
             and finished == opened.finish_is_current
             and len(opened.inspection_history) == inspections
             and len(opened.observation_history) == observations, "session evidence mismatch")
    output = file_digest(png)
    if finished:
        _require(opened.inspection_history[-1]["drawing_artifact_sha256"] == output,
                 "final PNG differs from inspected drawing")
    ir = opened.current_ir()
    medium_ok = {"ink": bool(ir.ink_elements) and not ir.strokes,
                 "pencil": bool(ir.strokes) and not ir.ink_elements,
                 "mixed": bool(ir.strokes and ir.ink_elements)}[case["medium"]]
    eligible = (audited and finished and cursor > 0 and medium_ok and stop == "complete"
                and actions <= case["max_actions"] and ended-started <= case["max_seconds"])
    return _seal("run", assignment=key["digest"], arm=arm, worker=worker, started=started,
                 ended=ended, actions=actions, cursor=cursor, audited=audited, finished=finished,
                 inspections=inspections, observations=observations, limits=limits, stop=stop,
                 eligible=eligible, medium_ok=medium_ok, session=opened.session_id,
                 checkpoint=str(checkpoint), checkpoint_digest=file_digest(checkpoint),
                 png=str(png), png_digest=output, replay_samples=min(24, cursor+1))


def _check_run(run, key):
    _check("run", run)
    _require(run["assignment"] == key["digest"] and all(
        file_digest(run[name]) == run[name + "_digest"] for name in ("png", "checkpoint")),
        "run binding or frozen artifact mismatch")


def _views(path, side, case, folder):
    size = tuple(case["registration"]["canvas_size"])
    with Image.open(path) as im:
        _require(side == "reference" or im.size == size and im.format == "PNG",
                 "drawing size or format mismatch")
        # New RGB canvases drop filenames, text, EXIF, palettes and color profiles.
        page = Image.new("RGB", im.size, "white")
        rgba = im.convert("RGBA")
        page.paste(rgba, mask=rgba.getchannel("A"))
    if side == "reference":
        page = ImageOps.pad(page, size, method=Image.Resampling.LANCZOS, color="white")
    page.save(folder / f"full-{side}.png")
    for i, box in enumerate(case["crops"], 1):
        page.crop(tuple(box)).save(folder / f"crop-{i}-{side}.png")
    page.thumbnail((640, 640), Image.Resampling.LANCZOS)
    page.save(folder / f"whole-{side}.png")


def make_packet(case, key, reference, runs, directory):
    """Return private receipt. Hand reviewers ONLY the new directory."""
    _binding(case, key)
    _require(file_digest(reference) == case["reference_digest"], "changed reference")
    runs = list(runs)
    for run in runs:
        _check_run(run, key)
    _require(len(runs) == 2 and {run["arm"] for run in runs} == set(ARMS)
             and all(runs[0][k] != runs[1][k] for k in ("worker", "session", "png", "checkpoint"))
             and Path(runs[0]["checkpoint"]).parent != Path(runs[1]["checkpoint"]).parent,
             "distinct arms, workers, sessions and work roots required")
    dest = Path(directory).resolve()
    if dest.exists():
        raise FileExistsError(dest)
    images = {run["arm"]: run["png"] for run in runs}
    with TemporaryDirectory(dir=dest.parent) as temp:
        folder = Path(temp)
        _views(reference, "reference", case, folder)
        for side in SIDES:
            _views(images[key["sides"][side]], side, case, folder)
        files = {p.name: file_digest(p) for p in folder.glob("*.png")}
        packet = _seal("packet", binding=_digest([key["digest"], sorted(r["digest"] for r in runs)]),
                       primary=case["primary"], relations=case["relations"], files=files)
        (folder / "packet.json").write_text(json.dumps(packet, indent=2), encoding="utf-8")
        folder.rename(dest)
    return _seal("receipt", assignment=key["digest"], runs=runs, directory=str(dest),
                 public=packet)


def lock_review(packet, reviewer_id, *, primary, overall, first_read, evidence, critical=None):
    """Record a blinded read. A disputed critical relation needs an independent third read."""
    public = packet.get("public", packet)
    _check("packet", public)
    _require(_text(reviewer_id) and _text(first_read) and primary in CHOICES and overall in CHOICES,
             "invalid reviewer, first read or vote")
    _require(set(evidence) == set(public["relations"]) and all(map(_text, evidence.values())),
             "evidence required for each sealed relation")
    critical = {} if critical is None else critical
    _require(set(critical) <= set(SIDES) and all(isinstance(names, (list, tuple))
             and len(names) == len(set(names)) and set(names) <= set(evidence)
             for names in critical.values()), "unknown critical relation or side")
    return _seal("review", packet=public["digest"], reviewer=reviewer_id, first_read=first_read,
                 primary=primary, overall=overall, evidence=evidence, critical=critical)


def decode(case, key, packet, reviews):
    """Apply the sealed rule to judgments. Third reader resolves only disputed defects."""
    _binding(case, key)
    _check("receipt", packet)
    public = packet["public"]
    folder = Path(packet["directory"])
    _require(packet["assignment"] == key["digest"]
             and json.loads((folder / "packet.json").read_bytes()) == public
             and all(file_digest(folder / name) == digest for name, digest in public["files"].items()),
             "blind packet changed or reassigned")
    for run in packet["runs"]:
        _check_run(run, key)
    for review in reviews:
        _check("review", review)
        _require(review["packet"] == public["digest"], "review for another packet")
    _require(len(reviews) in (2, 3) and len({r["reviewer"] for r in reviews}) == len(reviews),
             "two independent reviews and optional adjudication required")
    pending = any("uncertain" in (r["primary"], r["overall"]) for r in reviews)
    defects = {arm: [] for arm in ARMS}
    for side, arm in key["sides"].items():
        for name in case["relations"]:
            flags = [name in r["critical"].get(side, ()) for r in reviews]
            if flags[0] != flags[1] and len(flags) == 2:
                pending = True
            elif sum(flags) >= 2:
                defects[arm].append(name)
    eligible = all(r["eligible"] for r in packet["runs"])
    winner = "tie"
    for side in SIDES:
        if all(r["primary"] == side and r["overall"] in (side, "tie") for r in reviews[:2]):
            winner = key["sides"][side]
    return _seal("verdict", case_id=case["case_id"], reference=case["reference_digest"],
                 calibration=case["calibration"], eligible=eligible, defects=defects,
                 result="inconclusive" if pending or not eligible else winner,
                 conditions=_digest([key["builds"], key["environment"]]),
                 workers=[r["worker"] for r in packet["runs"]], receipt=packet["digest"],
                 reviews=[r["digest"] for r in reviews])


def decision(verdicts, *, mechanics):
    """Require a separate mechanical audit. Missing and unaudited pairs block promotion."""
    for verdict in verdicts:
        _check("verdict", verdict)
    complete = (len(verdicts) == 4 and {v["case_id"] for v in verdicts} == set(CASES)
                and len({v["reference"] for v in verdicts}) == 4
                and len({w for v in verdicts for w in v["workers"]}) == 8
                and len({v["conditions"] for v in verdicts}) == 1
                and all(not v["calibration"] and v["eligible"]
                        and v["result"] != "inconclusive" for v in verdicts))
    wins = sum(v["result"] == "candidate" for v in verdicts)
    losses = sum(v["result"] == "baseline" for v in verdicts)
    defects = sum(len(v["defects"]["candidate"]) for v in verdicts)
    return {"complete": complete, "wins": wins, "losses": losses, "candidate_defects": defects,
            "supported": complete and mechanics is True and wins >= 3 and losses == defects == 0}

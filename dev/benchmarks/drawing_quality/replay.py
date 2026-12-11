"""Reopen one frozen drawing and audit sampled replay independently of masked voting."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image, ImageChops, ImageSequence, ImageStat

from img2drawing import DrawingSession
from .protocol import _binding, _check, _check_run, _require, _seal, file_digest


def _pixels(path, mode):
    with Image.open(path) as image:
        return hashlib.sha256(image.convert(mode).tobytes()).hexdigest()


def _decoded(gif_path, png, metadata):
    """Measure the final decoded frame and count unique RGB images after coalescing."""
    _require(metadata["sha256"] == file_digest(gif_path), "changed GIF")
    seen = set()
    with Image.open(gif_path) as gif, Image.open(png) as final:
        _require(gif.format == "GIF" and gif.size == final.size, "invalid GIF dimensions")
        for i, frame in enumerate(ImageSequence.Iterator(gif), 1):
            last = frame.convert("RGB")
            seen.add(hashlib.sha256(last.tobytes()).digest())
        diff = ImageChops.difference(last, final.convert("RGB"))
        peak = max(hi for _, hi in diff.getextrema())
        mean = sum(ImageStat.Stat(diff).mean) / 3
    limits = metadata["tolerance"]
    _require(metadata["within_tolerance"] and peak <= limits["max_channel_error"]
             and mean <= limits["mean_channel_error"]
             and peak == metadata["final_frame_max_channel_error"]
             and abs(mean - metadata["final_frame_mean_channel_error"]) < 1e-6,
             "decoded GIF exceeds declared error or differs from report")
    return dict(decoded=i, distinct=len(seen), peak=peak, mean=mean)


def audit_replay(case, key, run, directory):
    """Use the matching installation. Keep records and all paths private until decoding."""
    _binding(case, key)
    _check_run(run, key)
    _require(run["finished"] and run["cursor"] > 0, "no frozen finish to audit")
    started = perf_counter()
    s = DrawingSession.resume(run["checkpoint"], subject=case["reference"])
    profile = s.render_profile
    _require(s.finish_is_current and s.session_id == run["session"]
             and s.history_cursor == run["cursor"] and profile.digest() == case["profile"],
             "checkpoint does not match frozen finish")
    count = min(24, s.history_cursor + 1)
    work = (count * profile.canvas_width * profile.canvas_height
            * (profile.output_scale * profile.supersample) ** 2)
    args = dict(mode="frame_count", target_frames=count, max_pixel_work=work)
    estimate = profile.estimate_timelapse(s.history_cursor, **args)
    _require(estimate["within_budget"] and estimate["pixel_work"] == work
             and estimate["frame_count"] == count == run["replay_samples"], "replay estimate changed")
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=False)
    tick = perf_counter()
    replay = s.export_timelapse(out, **args, backend="auto", fps=10)
    cost = perf_counter() - tick
    m = json.loads(replay.manifest_path.read_bytes())
    frames = m["frames"]
    steps = count - 1
    expected = [(i * s.history_cursor + steps // 2) // steps for i in range(count)]
    _require(m["session_id"] == s.session_id and m["render_profile_digest"] == profile.digest()
             and m["budget"]["pixel_work"] == work and [f["cursor"] for f in frames] == expected,
             "wrong session, profile, work or sampled cursors")
    _require(m["final"]["last_frame_pixel_match"]
             and m["final"]["png_sha256"] == file_digest(replay.final_path)
             and m["final"]["pixel_sha256"] == _pixels(run["png"], "RGBA")
             == _pixels(replay.final_path, "RGBA"), "canonical final differs from inspected PNG")
    with TemporaryDirectory() as tmp:
        for frame in frames:
            path = Path(tmp) / f"{frame['cursor']}.png"
            artifact = s.render_at(frame["cursor"], path)
            mode = frame["pixel_hash_mode"]
            _require(mode in ("RGB", "RGBA") and _pixels(path, mode) == frame["pixel_sha256"]
                     and (artifact.drawing_state_hash == frame["drawing_state_hash"]
                          or (m["backend"]["selected"] == "fast"
                              and frame["drawing_state_hash"] is None)),
                     f"sample mismatch at cursor {frame['cursor']}")
    decoded = _decoded(replay.gif_path, run["png"], m["gif"])
    _binding(case, key)
    _check_run(run, key)
    return _seal("audit", run=run["digest"], manifest=file_digest(replay.manifest_path),
                 backend=m["backend"], cursors=expected, pixel_work=work, gif=decoded,
                 export_seconds=cost, total_seconds=perf_counter() - started)


def check_audits(receipt, audits):
    """Keep one audit per frozen run, including both arms of a tie."""
    _check("receipt", receipt)
    records = list(audits)
    for record in records:
        _check("audit", record)
    _require(len(records) == 2 and {a["run"] for a in records}
             == {r["digest"] for r in receipt["runs"]}, "two matching replay audits required")

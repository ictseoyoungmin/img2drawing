"""Transactional replay publication, ownership boundaries and cache reuse."""

import json
from pathlib import Path
import shutil

import pytest
from PIL import Image

from img2drawing import DrawingSession
from img2drawing.core.digest import sha256_file


@pytest.fixture
def drawing(tmp_path):
    subject = tmp_path / "subject.png"
    Image.new("RGB", (64, 48), "white").save(subject)
    s = DrawingSession.create(subject=subject, output_dir=tmp_path / "drawing")
    s.draw([(4, 8), (40, 16)])
    s.draw([(5, 20), (42, 26)])
    return s


def _contents(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_prune_only_generated_unchanged_files(drawing, tmp_path):
    out = tmp_path / "replay"
    first = drawing.export_timelapse(out, mode="action", backend="canonical")
    old = out / first.manifest["frames"][1]["file"]
    note = first.frame_dir / "notes.txt"
    note.write_bytes(b"keep")
    edited = old.with_suffix(".render.json")
    edited.write_bytes(b"edited")

    drawing.export_timelapse(out, every_n=2, backend="canonical", clean=False)
    assert old.is_file()
    last = drawing.export_timelapse(out, every_n=2, backend="canonical")
    assert not old.exists()
    assert note.read_bytes() == b"keep"
    assert edited.read_bytes() == b"edited"
    assert json.loads(last.manifest_path.read_text()) == last.manifest
    for name, digest in last.manifest["managed_sha256"].items():
        assert sha256_file(out / name) == digest


@pytest.mark.parametrize("clean", [True, False])
def test_collision_with_modified_file_keeps_all_outputs(drawing, tmp_path, clean):
    out = tmp_path / "replay"
    result = drawing.export_timelapse(out, backend="canonical")
    result.final_path.write_bytes(b"edited final")
    before = _contents(out)
    with pytest.raises(FileExistsError, match="modified"):
        drawing.export_timelapse(out, backend="canonical", clean=clean)
    assert _contents(out) == before


@pytest.mark.parametrize("event", ["verify", "publish"])
def test_abort_even_at_last_step_restores_previous_bundle(drawing, tmp_path, event, monkeypatch):
    out = tmp_path / "replay"
    first = drawing.export_timelapse(out, backend="canonical")
    before = _contents(out)
    drawing.draw([(12, 38), (48, 39)])
    replace = Path.replace

    def fail_before_manifest(path, target):
        if event == "publish" and target == first.manifest_path:
            raise OSError("interrupted publish")
        return replace(path, target)

    def callback(report):
        if event == "verify" and report["phase"] == "verify" and report["completed"]:
            raise OSError("interrupted verify")

    monkeypatch.setattr(Path, "replace", fail_before_manifest)
    with pytest.raises(OSError, match="interrupted " + event):
        drawing.export_timelapse(out, mode="action", backend="canonical", progress=callback)
    assert _contents(out) == before
    assert not list(out.glob(".*"))


@pytest.mark.parametrize("name", ["../other.txt", "/other.txt", "frames/../other.txt",
                                   r"frames\..\other.txt", "frames/other.png", "notes.txt"])
def test_previous_receipt_cannot_claim_arbitrary_paths(drawing, tmp_path, name):
    out = tmp_path / "replay"
    result = drawing.export_timelapse(out, backend="canonical")
    other = tmp_path / "other.txt"
    other.write_bytes(b"keep")
    result.manifest["managed_sha256"][name] = sha256_file(other)
    result.manifest_path.write_text(json.dumps(result.manifest))
    before = _contents(out)
    with pytest.raises(ValueError, match="invalid managed"):
        drawing.export_timelapse(out, backend="canonical")
    assert other.read_bytes() == b"keep" and _contents(out) == before


def test_frames_symlink_cannot_redirect_publishing(drawing, tmp_path):
    out = tmp_path / "replay"
    result = drawing.export_timelapse(out, backend="canonical")
    other = tmp_path / "other"
    result.frame_dir.rename(other)
    try:
        result.frame_dir.symlink_to(other, target_is_directory=True)
    except OSError:
        pytest.skip("no symlink privileges")
    before = _contents(other)
    with pytest.raises(FileExistsError, match="symlink"):
        drawing.export_timelapse(out, mode="action", backend="canonical")
    assert _contents(other) == before


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="Fast replay needs ffmpeg")
def test_fast_transaction_uses_persistent_cache_and_published_paths(drawing, tmp_path):
    out = tmp_path / "replay"
    first = drawing.export_timelapse(out, backend="fast", materialize_frames=True)
    assert first.manifest["fast"]["cache_state"] == "cold"
    second = drawing.export_timelapse(out, backend="fast")
    fast = second.manifest["fast"]
    assert fast["cache_state"] == "warm"
    assert fast["encode"]["palette_cache_hit"]
    assert fast["encode"]["gif"] == str(second.gif_path)
    assert fast["encode"]["palette"] == str(out / "palette.png")
    assert ".replay-" not in second.manifest_path.read_text()
    assert not list(second.frame_dir.glob("*.png"))
    assert second.gif_path.is_file() and second.final_path.is_file()


def test_replay_budget_reports_feasible_interval_or_endpoint_floor(drawing, tmp_path):
    out = tmp_path / "replay"
    pair = drawing.render_profile.estimate_timelapse(2)["minimum_pixel_work"]
    with pytest.raises(ValueError, match="every_n=2 or higher"):
        drawing.export_timelapse(out, mode="action", max_pixel_work=pair)
    with pytest.raises(ValueError, match="Changing every_n cannot fit"):
        drawing.export_timelapse(out, every_n=200, max_pixel_work=pair - 1)
    assert not out.exists()
    valid = drawing.export_timelapse(out, backend="canonical", every_n=2, max_pixel_work=pair)
    assert valid.manifest["budget"]["pixel_work"] == pair


def test_unowned_gif_and_legacy_export_are_not_replaced(drawing, tmp_path):
    out = tmp_path / "replay"
    out.mkdir()
    (out / "timelapse.gif").write_bytes(b"user file")
    with pytest.raises(FileExistsError, match="unrelated"):
        drawing.export_timelapse(out, backend="canonical")
    assert (out / "timelapse.gif").read_bytes() == b"user file"

    legacy = tmp_path / "legacy"
    first = drawing.export_timelapse(legacy, backend="canonical")
    first.manifest.pop("managed_sha256")
    first.manifest_path.write_text(json.dumps(first.manifest))
    before = _contents(legacy)
    with pytest.raises(FileExistsError, match="legacy"):
        drawing.export_timelapse(legacy, backend="canonical")
    assert _contents(legacy) == before

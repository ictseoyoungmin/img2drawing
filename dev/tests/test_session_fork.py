"""A candidate takes its retained inspection set and leaves the original untouched."""

import json
import shutil

from PIL import Image
import pytest

from img2drawing import DrawingIntent, DrawingSession, ReferenceAuthority
from img2drawing.session import fork_session


def _source(root):
    ref = root / "reference.png"
    Image.new("RGB", (56, 48), "white").save(ref)
    s = DrawingSession.create(output_dir=root / "old", subject=ref)
    s.draw([(4, 8), (28, 12)])
    s.inspect()
    s.record_evidence_read("000001", artifact="raw_drawing")
    return s


def _files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_fork_observed_with_custom_paths_undo_and_evidence(tmp_path):
    s = _source(tmp_path)
    s.draw([(9, 9), (23, 20)])
    s.inspect(out_dir="detail/full")
    s.undo()
    private = s.output_dir / "inspections/000001/private.txt"
    private.write_text("keep local")
    old = _files(s.output_dir)
    output = tmp_path / "new"
    output.mkdir()
    ref = tmp_path / "same-content.png"
    shutil.copyfile(s.subject, ref)
    fork = fork_session(s, output, subject=ref)
    assert s.drawing_state_hash() == fork.drawing_state_hash()
    assert fork.inspection_history == s.inspection_history
    assert fork.subject == ref and fork.session_id == s.session_id
    assert json.loads(fork.checkpoint_path.read_text())["subject"]["name"] == ref.name
    assert fork.history_cursor == 1 and fork.checkpoint_path.parent == output
    assert len(_files(output)) == 13
    assert not list(output.rglob("private.txt")) and not list(output.rglob("reference.png"))
    assert fork.redo() == 2
    fork.record_evidence_read("000002", artifact="sheet")
    fork.inspect()
    assert s.history_cursor == 1 and _files(s.output_dir) == old
    s.output_dir.rename(tmp_path / "moved")
    again = DrawingSession.resume(fork.checkpoint_path, subject=ref)
    assert again.drawing_state_hash() == fork.drawing_state_hash()
    assert again.inspection_history[-1]["inspection_id"] == "000003"


def test_fork_imaginative_without_and_with_inspection(tmp_path):
    s = DrawingSession.create(
        canvas=(50, 40), output_dir=tmp_path / "old",
        reference_authority=ReferenceAuthority.imaginative(("seam",)),
        intent=DrawingIntent(reference_mode="imaginative", drawing_mode="free_draw"))
    a = fork_session(s, tmp_path / "a")
    a.draw([(1, 2), (14, 20)])
    a.inspect()
    b = fork_session(a, tmp_path / "b")
    assert b.subject is None and b.drawing_state_hash() == a.drawing_state_hash()
    assert len(_files(b.output_dir)) == 4 and s.history_cursor == 0


def test_fork_refuses_unrelated_files_and_destinations(tmp_path):
    s = _source(tmp_path)
    target = tmp_path / "candidate"
    target.mkdir()
    (target / "notes").write_text("keep")
    with pytest.raises(FileExistsError):
        fork_session(s, target)
    with pytest.raises(ValueError, match="separate"):
        fork_session(s, s.output_dir / "copy")
    assert (target / "notes").read_text() == "keep"
    with pytest.raises(ValueError, match="subject"):
        fork_session(s, tmp_path / "bad", subject=target / "notes")
    assert not (tmp_path / "bad").exists()


@pytest.mark.parametrize("damage", ["missing", "integrity", "extra", "path", "measurements"])
def test_fork_closes_over_only_trusted_evidence(tmp_path, damage):
    s = _source(tmp_path)
    folder = s.output_dir / "inspections/000001"
    manifest = folder / "inspection.json"
    if damage == "missing":
        (folder / "inspection_sheet.png").unlink()
    elif damage == "integrity":
        Image.new("RGB", (56, 48), "red").save(folder / "raw_drawing.png")
    elif damage == "measurements":
        (folder / "measurements.json").write_text("{}")
    else:
        data = json.loads(manifest.read_text())
        data["artifacts"]["secret" if damage == "extra" else "sheet"] = "../private.txt"
        manifest.write_text(json.dumps(data))
    target = tmp_path / "empty"
    target.mkdir()
    with pytest.raises((ValueError, FileNotFoundError)):
        fork_session(s, target)
    assert not list(target.iterdir())


def test_symlink_artifact_and_destination_do_not_escape(tmp_path):
    s = _source(tmp_path)
    outside = tmp_path / "other"
    outside.mkdir()
    link = tmp_path / "dest"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError, match="symlink"):
        fork_session(s, link / "sub")
    sheet = s.output_dir / "inspections/000001/inspection_sheet.png"
    sheet.unlink()
    sheet.symlink_to(s.subject)
    with pytest.raises(ValueError, match="symlink"):
        fork_session(s, outside)
    assert not list(outside.iterdir())


def test_racing_checkpoint_survives_failed_publication(tmp_path, monkeypatch):
    s = _source(tmp_path)
    out = tmp_path / "other"
    original = shutil.copyfileobj
    def race(reader, writer):
        original(reader, writer)
        (out / "session.checkpoint.json").write_bytes(b"owner")
    monkeypatch.setattr(shutil, "copyfileobj", race)
    with pytest.raises(FileExistsError):
        fork_session(s, out)
    assert _files(out) == {"session.checkpoint.json": b"owner"}

"""Copy one checkpoint and its retained inspection evidence for independent edits."""

from __future__ import annotations

from contextlib import suppress
import json
import os
from pathlib import Path
import shutil

from PIL import Image

from .drawing_session import DrawingSession


_DRAWING = {"manifest": "inspection.json", "raw_drawing": "raw_drawing.png",
            "sheet": "inspection_sheet.png"}
_OBSERVED = {**_DRAWING, "measurements": "measurements.json",
             "registered_drawing": "registered_drawing.png", "contrast_overlay": "contrast_overlay.png"}


def _direct(path):
    if path.is_symlink() or any(parent.is_symlink() for parent in path.parents):
        raise ValueError(f"session fork does not follow symlinks: {path}")
    return path.resolve()


def _inspection_files(root, records, subject_hash):
    """Only files with a known sheet-v1 role can be carried along."""
    for record in records:
        name = record["manifest"]
        relative = Path(name)
        if (relative.is_absolute() or relative.drive or "\\" in name
                or any(part in ("", ".", "..") or ":" in part for part in name.split("/"))):
            raise ValueError("invalid inspection path")
        manifest = _direct(root / relative)
        manifest.relative_to(root)
        if not manifest.is_file():
            raise FileNotFoundError(manifest)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        expected = _DRAWING if subject_hash is None else _OBSERVED
        if (data.get("format") != "inspection-sheet/v1" or data.get("artifacts") != expected
                or data.get("subject_sha256") != subject_hash):
            raise ValueError(f"unexpected inspection artifacts or subject: {manifest}")
        for filename in expected.values():
            path = _direct(manifest.parent / filename)
            if path.parent != manifest.parent or not path.is_file():
                raise FileNotFoundError(path)
            if filename == "measurements.json":
                measurements = json.loads(path.read_text(encoding="utf-8"))
                if (measurements.get("format") != "inspection-measurements/v1"
                        or any(measurements.get(key) != data.get(key)
                               for key in ("drawing_state_hash", "drawing_artifact_sha256",
                                           "subject_sha256", "measurements"))):
                    raise ValueError(f"inspection measurements mismatch: {path}")
            yield path


def fork_session(session: DrawingSession, output_dir: str | Path, *,
                 subject: str | Path | None = None) -> DrawingSession:
    """Resume a copy in a new or empty directory outside the current session.

    Keep the same session identity, active cursor and redo tail. Only the native
    checkpoint and retained inspection sets travel. Supply the same reference
    separately when moving an observed fork to another machine.
    """
    with session._lock:
        source = _direct(session.output_dir)
        target = _direct(Path(output_dir))
        if target.is_relative_to(source) or source.is_relative_to(target):
            raise ValueError("fork destination must be separate from the source session")
        if target.exists() and (not target.is_dir() or any(target.iterdir())):
            raise FileExistsError(f"fork requires a new or empty directory: {target}")
        payload = session._checkpoint_payload()
        checkpoint = target / "session.checkpoint.json"
        payload["artifacts"] = {"checkpoint": checkpoint.name, "inspection_root": "."}
        selected = session.subject if subject is None else Path(subject)
        if payload["subject"] is not None:
            payload["subject"]["name"] = selected.name
        records = payload["inspection_history"]
        session._validate_inspection_history(records)
        files = list(_inspection_files(source, records, session._subject_sha256))
        created, dirs = [], []

        def reserve(path):
            _direct(path.parent).relative_to(target)
            handle = path.open("xb")
            created.append((path, os.fstat(handle.fileno())))
            return handle

        try:
            if not target.exists():
                target.mkdir(parents=True)
                dirs.append(target)
            made = {target}
            for old in files:
                new = target / old.relative_to(source)
                parent = target
                for part in new.parent.relative_to(target).parts:
                    parent = parent / part
                    if parent not in made:
                        _direct(parent.parent).relative_to(target)
                        parent.mkdir()
                        dirs.append(parent)
                        made.add(parent)
                _direct(old).relative_to(source)
                with old.open("rb") as reader, reserve(new) as writer:
                    shutil.copyfileobj(reader, writer)
                if new.suffix == ".png":
                    with Image.open(new) as image:
                        image.verify()
            list(_inspection_files(target, records, session._subject_sha256))
            with reserve(checkpoint) as writer:
                writer.write(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False,
                                        allow_nan=False).encode("utf-8"))
            return DrawingSession.resume(checkpoint, subject=selected)
        except BaseException:
            # Never recursively remove a destination. A competing file may have arrived.
            for path, identity in reversed(created):
                with suppress(OSError, ValueError):
                    _direct(path).relative_to(target)
                    if os.path.samestat(path.lstat(), identity):
                        path.unlink()
            for path in reversed(dirs):
                with suppress(OSError, ValueError):
                    _direct(path).relative_to(target)
                    path.rmdir()
            raise

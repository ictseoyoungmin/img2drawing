"""The single timelapse export: action-ordered frames and GIF from one history and profile.

``backend="auto"`` (the default) uses the exact incremental fast path whenever the history is
eligible and ffmpeg is available, and otherwise renders every frame canonically for the whole
export. Both paths render an independent canonical final PNG and refuse to finish unless the
last frame matches it pixel-for-pixel.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable

from PIL import Image

from .._version import __version__
from ..core.digest import sha256_file
from ..render.artifact import _render_history_at, action_log_sha256, render_history_at, rgb_sha256
from ..render.profile import RenderProfile, _DEFAULT_EVERY_N, _SAMPLING_MODES, _replay_sampling
from .delta_pack import DeltaPackWriter, iter_frames, read_info
from .frames import FastFrameSource, InkFrameSource, inspect_fast_path_eligibility
from .gif import encode_gif, gif_final_frame_error, save_gif, save_gif_frames
from .patch_cache import _MixedPatchCache

REPLAY_EXPORT_SCHEMA = "img2drawing.replay_export.v2"
BACKENDS = ("auto", "fast", "canonical")
SAMPLING_MODES = _SAMPLING_MODES

_CANONICAL_GIF_TOLERANCE = {"max_channel_error": 24, "mean_channel_error": 2.0}
_FAST_GIF_TOLERANCE = {"max_channel_error": 32, "mean_channel_error": 4.0}


@dataclass(frozen=True)
class ReplayExport:
    manifest: dict[str, Any]
    manifest_path: Path
    gif_path: Path
    final_path: Path
    frame_dir: Path


def sample_cursors(final_cursor: int, mode: str = "every_n", every_n: int | None = None,
                   *, target_frames: int | None = None) -> list[int]:
    """Sample from 0 to final_cursor, including both endpoints (default step 4).

    With mode="frame_count" choose exactly target_frames distinct positions
    by rounding equal intervals to the nearest cursor, half steps forward.
    """
    count, step = _replay_sampling(final_cursor, mode, every_n, target_frames)
    if step is not None:
        return [*range(0, final_cursor, step), final_cursor]
    if count == 1:
        return [0]
    intervals = count - 1
    return [(i * final_cursor + intervals // 2) // intervals for i in range(count)]


def _frame_record(history, index: int, cursor: int, **fields: Any) -> dict[str, Any]:
    action = None if cursor == 0 else history.actions[cursor - 1]
    return {
        "frame_index": index,
        "cursor": cursor,
        "action_seq": None if action is None else action.seq,
        "action": None if action is None else action.action,
        "part": None if action is None else action.part,
        "role": None if action is None else action.role,
        **fields,
    }


def _canonical_duration_ms(history, cursor: int, *, final: bool) -> int:
    if final:
        return 900
    if cursor == 0:
        return 180
    if history.actions[cursor - 1].action in {
        "stroke.delete", "stroke.soft_lift", "stroke.segment_replace", "stroke.segment_soft_lift",
    }:
        return 180
    return 120


class GifFidelityError(RuntimeError):
    """The encoded GIF does not meet the documented final-frame tolerance."""


def _check_gif(gif_path: Path, final_path: Path, tolerance: dict, max_gif_bytes: int) -> dict[str, Any]:
    gif_bytes = gif_path.stat().st_size
    if gif_bytes > int(max_gif_bytes):
        raise ValueError(f"replay GIF size budget exceeded: {gif_bytes:,} bytes, limit {int(max_gif_bytes):,}. "
                         "Increase every_n, lower target_frames or explicitly raise max_gif_bytes. "
                         "Disposal 2/3 requires full frames.")
    max_error, mean_error = gif_final_frame_error(gif_path, final_path)
    within = max_error <= tolerance["max_channel_error"] and mean_error <= tolerance["mean_channel_error"]
    if not within:
        raise GifFidelityError(
            f"encoded GIF final frame exceeds documented color tolerance: "
            f"max={max_error} (limit {tolerance['max_channel_error']}), "
            f"mean={mean_error:.4f} (limit {tolerance['mean_channel_error']})"
        )
    return {
        "file": gif_path.name,
        "sha256": sha256_file(gif_path),
        "bytes": gif_bytes,
        "final_frame_max_channel_error": max_error,
        "final_frame_mean_channel_error": mean_error,
        "tolerance": tolerance,
        "within_tolerance": within,
    }


def _export_canonical(history, profile: RenderProfile, output: Path, cursors: list[int], progress=None) -> tuple[list, Path, dict]:
    frame_dir = output / "frames"
    frame_dir.mkdir(parents=True, exist_ok=True)
    frames: list[dict[str, Any]] = []
    frame_paths: list[Path] = []
    durations: list[int] = []
    cache = None
    # Cursor zero is blank. Only mixed graphite/ink exports with at least
    # two later samples can reuse a deposit between frames.
    if profile.is_mixed_media and len(cursors) > 2:
        kinds = {item.action for item in history.actions[:history.cursor]}
        if {"stroke.add", "ink.add"} <= kinds and not any(
                kind.startswith(("document.", "layer.")) for kind in kinds):
            cache = _MixedPatchCache()
    try:
        for index, cursor in enumerate(cursors):
            path = frame_dir / f"frame_{index:04d}_cursor_{cursor:04d}.png"
            artifact = _render_history_at(history, cursor, path, profile, patch_cache=cache)
            duration = _canonical_duration_ms(history, cursor, final=index == len(cursors) - 1)
            frames.append(_frame_record(
                history, index, cursor,
                duration_ms=duration,
                file=path.relative_to(output).as_posix(),
                png_sha256=artifact.png_sha256,
                pixel_sha256=artifact.pixel_sha256,
                pixel_hash_mode="RGBA",
                drawing_state_hash=artifact.drawing_state_hash,
            ))
            frame_paths.append(path)
            durations.append(duration)
            if progress is not None:
                progress({"phase": "render", "completed": index + 1, "total": len(cursors)})
    finally:
        if cache is not None:
            cache.clear()
    gif_path = output / "timelapse.gif"
    if progress is not None:
        progress({"phase": "encode", "completed": 0, "total": 1})
    save_gif(frame_paths, durations, gif_path, colors=profile.gif_palette_colors,
             loop=profile.gif_loop, disposal=profile.gif_disposal)
    if progress is not None:
        progress({"phase": "encode", "completed": 1, "total": 1})
    timing = {"policy": "per-action", "initial_ms": 180, "ordinary_action_ms": 120,
              "edit_action_ms": 180, "final_hold_ms": 900}
    return frames, gif_path, timing


def _export_fast(history, profile: RenderProfile, output: Path, cursors: list[int], *, fps: int,
                 cache_dir: Path, materialize_frames: bool, rectangle: bool, progress=None) -> tuple[list, Path, dict, dict]:
    source = (InkFrameSource(history,profile) if profile.is_mixed_media else
              FastFrameSource(history, profile, persistent_cache_dir=cache_dir / "patches"))
    out_size = (profile.canvas_width * profile.output_scale, profile.canvas_height * profile.output_scale)
    pack_path = output / "frames.idp"
    frame_hashes: list[str] = []
    state_hashes: list[str | None] = []
    t0 = time.perf_counter()
    try:
        with DeltaPackWriter(pack_path, width=out_size[0], height=out_size[1], frame_count=len(cursors), level=1) as writer:
            for index, cursor in enumerate(cursors):
                info = source.advance_to(cursor)
                frame = source.image()
                try:
                    rects = [(0, 0, frame.width, frame.height)] if index == 0 else info["output_regions"]
                    writer.write_frame(frame, rects)
                    frame_hashes.append(rgb_sha256(frame))
                    state_hashes.append(source.state_hash if isinstance(source,InkFrameSource) else None)
                    if progress is not None:
                        progress({"phase": "render", "completed": index + 1, "total": len(cursors)})
                finally:
                    frame.close()
        render_pack_sec = time.perf_counter() - t0
        source_stats = dict(source.stats)
        cache_stats = dict(source.renderer.stats)
        persistent = dict(source.renderer.persistent)
    finally:
        source.close()

    if progress is not None:
        progress({"phase": "encode", "completed": 0, "total": 1})
    encode = encode_gif(pack_path, output, int(fps), palette_cache_dir=cache_dir / "palettes",
                        rectangle=bool(rectangle), colors=profile.gif_palette_colors,
                        loop=profile.gif_loop, disposal=profile.gif_disposal)
    if progress is not None:
        progress({"phase": "encode", "completed": 1, "total": 1})

    files: list[str | None] = [None] * len(cursors)
    if materialize_frames:
        frame_dir = output / "frames"
        frame_dir.mkdir(parents=True, exist_ok=True)
        for index, (cursor, image) in enumerate(zip(cursors, iter_frames(pack_path))):
            path = frame_dir / f"frame_{index:04d}_cursor_{cursor:04d}.png"
            try:
                image.save(path)
            finally:
                image.close()
            files[index] = f"frames/{path.name}"

    frame_ms = max(1, int(round(1000.0 / float(fps))))
    frames = [
        _frame_record(
            history, index, cursor,
            duration_ms=frame_ms, file=files[index], png_sha256=None,
            pixel_sha256=frame_hashes[index], pixel_hash_mode="RGB", drawing_state_hash=state_hashes[index],
        )
        for index, cursor in enumerate(cursors)
    ]
    pack_info = read_info(pack_path)
    hits, misses, builds = persistent["disk_hits"], persistent["disk_misses"], cache_stats["cache_misses"]
    cache_state = (
        "warm" if hits > 0 and misses == 0 and builds == 0
        else "cold" if hits == 0 and builds > 0
        else "not-applicable" if hits == 0 and builds == 0
        else "mixed"
    )
    fast = {
        "engine": ("ink-only-exact-delta-pack-v1" if profile.is_mixed_media else
                   "local-first-exact-delta-pack-v1"),
        "img2drawing_version": __version__,
        "cache_state": cache_state,
        "performance": {
            "render_pack_sec": render_pack_sec,
            "encode_sec": float(encode["total_encode_sec"]),
            "pipeline_sec": render_pack_sec + float(encode["total_encode_sec"]),
        },
        "pack": {
            "file": pack_path.name,
            "bytes": pack_path.stat().st_size,
            "patches": pack_info.patches_total,
            "compressed_patch_bytes": pack_info.compressed_patch_bytes,
        },
        "frame_source_stats": source_stats,
        "patch_cache_stats": cache_stats,
        "persistent_patch_cache": persistent,
        "encode": encode,
    }
    timing = {"policy": "constant-fps", "fps": int(fps), "frame_ms": frame_ms}
    return frames, Path(encode["gif"]), timing, fast


_MANIFEST = "replay_manifest.json"
_ARTIFACTS = {"canonical_final.png", "canonical_final.render.json",
              "timelapse.gif", "frames.idp", "palette.png"}
_FRAME = re.compile(r"frames/frame_[0-9]{4,}_cursor_[0-9]{4,}\.(?:png|render\.json)")


def _owned_files(output: Path) -> dict[str, str]:
    """Only unchanged, previously published files can be replaced or pruned.

    A manifest is data, never an arbitrary list of paths to remove. Older
    exports lack ownership digests and are preserved for manual relocation.
    """
    receipt = output / _MANIFEST
    if receipt.is_symlink():
        raise FileExistsError(f"refusing symlink replay manifest: {receipt}")
    if not receipt.exists():
        return {}
    if not receipt.is_file():
        raise FileExistsError(f"replay manifest is not a regular file: {receipt}")
    try:
        record = json.loads(receipt.read_text(encoding="utf-8"))
        if record["schema"] != REPLAY_EXPORT_SCHEMA:
            raise ValueError
        managed = record["managed_sha256"]
        if not isinstance(managed, dict) or "timelapse.gif" not in managed:
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise FileExistsError(
            f"unrecognized or legacy replay manifest: {receipt}. Use a new output directory."
        ) from exc
    owned = {_MANIFEST: sha256_file(receipt)}
    for name, digest in managed.items():
        if name not in _ARTIFACTS and not _FRAME.fullmatch(name):
            raise ValueError("invalid managed replay filename")
        path = output / name
        if not path.is_symlink() and path.is_file() and sha256_file(path) == digest:
            owned[name] = digest
    return owned


def _publish(staged: Path, output: Path, manifest: dict, *, clean: bool) -> ReplayExport:
    """Publish a verified bundle with the manifest last and restore on failure."""
    # The lock and rollback files share a filesystem with the destination.
    # Keep backups available if even the rollback fails (e.g. device loss).
    backup = output / ".img2drawing-publish"
    backup.mkdir()
    moved, published = [], []
    frame_dir = output / "frames"
    created_frames = False
    try:
        if frame_dir.is_symlink() or frame_dir.resolve() != output.resolve() / "frames":
            raise FileExistsError(f"refusing symlink replay frames directory: {frame_dir}")
        old = _owned_files(output)
        files = {}
        for path in staged.rglob("*"):
            if path.is_dir() and not path.is_symlink():
                continue
            name = path.relative_to(staged).as_posix()
            if path.is_symlink() or (name not in _ARTIFACTS and not _FRAME.fullmatch(name)):
                raise ValueError("invalid staged replay filename")
            files[name] = sha256_file(path)
            dest = output / name
            if name not in old and (dest.is_symlink() or dest.exists()):
                raise FileExistsError(f"replay would overwrite an unrelated or modified file: {dest}")

        managed = {} if clean else {name: digest for name, digest in old.items() if name != _MANIFEST}
        managed.update(files)
        manifest["managed_sha256"] = managed
        (staged / _MANIFEST).write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        if (staged / "frames").is_dir() and not frame_dir.exists():
            frame_dir.mkdir()
            created_frames = True

        # Withdraw the previous receipt before changing the bundle.
        for name in old:
            if clean or name in files or name == _MANIFEST:
                dest = output / name
                saved = backup / name
                saved.parent.mkdir(exist_ok=True)
                dest.rename(saved)
                moved.append((saved, dest))
        for name in (*files, _MANIFEST):
            dest = output / name
            # Exclusive reservation works on filesystems without hard links.
            dest.touch(exist_ok=False)
            published.append(dest)
            (staged / name).replace(dest)
    except BaseException:
        for path in reversed(published):
            path.unlink(missing_ok=True)
        for saved, dest in reversed(moved):
            saved.rename(dest)
        if created_frames:
            frame_dir.rmdir()
        shutil.rmtree(backup)
        raise
    shutil.rmtree(backup)
    return ReplayExport(manifest, output / _MANIFEST, output / "timelapse.gif",
                        output / "canonical_final.png", frame_dir)


def export_timelapse(
    history,
    profile: RenderProfile,
    out_dir: str | Path,
    *,
    session_id: str,
    mode: str = "every_n",
    every_n: int | None = None,
    target_frames: int | None = None,
    backend: str = "auto",
    max_pixel_work: int = 20_000_000,
    max_gif_bytes: int = 25_000_000,
    clean: bool = True,
    materialize_frames: bool = False,
    cache_dir: str | Path | None = None,
    fps: int = 12,
    rectangle: bool = True,
    progress: Callable[[dict[str, Any]], None] | None = None,
) -> ReplayExport:
    """Export ``history`` action 0 → latest as ``timelapse.gif`` plus a replay manifest.

    Set ``mode="frame_count"`` and ``target_frames`` for exactly that many sampled
    cursors, including both endpoints. Omit ``every_n`` in this mode.
    ``backend``: ``"auto"`` picks the exact fast path when eligible and ffmpeg exists,
    ``"fast"`` requires it, ``"canonical"`` re-renders every frame as PNG. Frame PNGs are
    always written by the canonical path and only on request (``materialize_frames``) by
    the fast path. Only verified bundles are published. Existing files must be
    owned by an earlier export with matching hashes. Use a fresh directory for
    legacy bundles. Set ``clean=False`` to retain older, unused replay files.
    """

    if backend not in BACKENDS:
        raise ValueError(f"backend must be one of {BACKENDS}")
    if int(fps) != fps or fps < 1:
        raise ValueError("fps must be a positive integer")
    if int(max_gif_bytes) < 1:
        raise ValueError("max_gif_bytes must be >= 1")
    profile.validate_history(history)
    if profile.gif_loop > 65535:
        raise ValueError("GIF loop must be in [0,65535]")
    estimate = profile.estimate_timelapse(
        history.cursor, mode=mode, every_n=every_n, target_frames=target_frames,
        max_pixel_work=max_pixel_work,
    )
    pixel_work = estimate["pixel_work"]
    if not estimate["within_budget"]:
        step = estimate["minimum_every_n"]
        if step is None:
            setting = "target_frames" if mode == "frame_count" else "every_n"
            hint = (f"Required endpoints alone cost {estimate['minimum_pixel_work']:,}. "
                    f"Changing {setting} cannot fit this budget. Raise max_pixel_work.")
        elif mode == "frame_count":
            hint = (f"Use target_frames={estimate['max_target_frames']} or fewer, "
                    "or raise max_pixel_work.")
        else:
            hint = f"Use mode='every_n' with every_n={step} or higher, or raise max_pixel_work."
        raise ValueError(
            f"replay pixel-work budget exceeded: {pixel_work:,} required for "
            f"{estimate['frame_count']} frames, limit {max_pixel_work:,}. {hint}"
        )
    cursors = sample_cursors(history.cursor, mode, every_n, target_frames=target_frames)

    selected, fallback_reason = backend, None
    if backend != "canonical":
        eligibility = inspect_fast_path_eligibility(history)
        if not eligibility.eligible:
            fallback_reason = "; ".join(eligibility.reasons)
        elif profile.background_rgba[3] != 255:
            # IDP1 stores RGB, not RGBA. Do not claim exact native-frame staging
            # for transparent paper; canonical PNG frames preserve the alpha channel.
            fallback_reason = "transparent background requires canonical RGBA frame staging"
        elif shutil.which("ffmpeg") is None:
            fallback_reason = "ffmpeg is unavailable"
        if fallback_reason is not None and backend == "fast":
            raise ValueError(f"fast timelapse backend unavailable: {fallback_reason}")
        selected = "canonical" if fallback_reason is not None else "fast"

    destination = Path(out_dir)
    destination.mkdir(parents=True, exist_ok=True)
    cache_root = Path(cache_dir) if cache_dir is not None else destination / ".cache"
    with TemporaryDirectory(prefix=".replay-", dir=destination) as work:
        output = Path(work)
        manifest = _stage_replay(
            history, profile, output, cursors, session_id=session_id, backend=backend,
            selected=selected, fallback_reason=fallback_reason, fps=fps,
            cache_root=cache_root, materialize_frames=materialize_frames,
            rectangle=rectangle, progress=progress, mode=mode, every_n=every_n,
            max_pixel_work=max_pixel_work, pixel_work=pixel_work, max_gif_bytes=max_gif_bytes,
        )
        if "fast" in manifest:
            encode = manifest["fast"]["encode"]
            encode["gif"] = str(destination / "timelapse.gif")
            encode.get("initial_attempt", encode)["palette"] = str(destination / "palette.png")
        return _publish(output, destination, manifest, clean=clean)


def _stage_replay(history, profile, output, cursors, *, session_id, backend, selected,
                  fallback_reason, fps, cache_root, materialize_frames, rectangle, progress,
                  mode, every_n, max_pixel_work, pixel_work, max_gif_bytes):
    before_history = history.to_dict()

    fast_summary = None
    if selected == "fast":
        frames, gif_path, timing, fast_summary = _export_fast(
            history, profile, output, cursors, fps=int(fps), cache_dir=cache_root,
            materialize_frames=materialize_frames, rectangle=rectangle, progress=progress,
        )
        tolerance = _FAST_GIF_TOLERANCE
    else:
        frames, gif_path, timing = _export_canonical(history, profile, output, cursors, progress=progress)
        tolerance = _CANONICAL_GIF_TOLERANCE

    if progress is not None:
        progress({"phase": "verify", "completed": 0, "total": 1})
    final_path = output / "canonical_final.png"
    final_artifact = render_history_at(history, history.cursor, final_path, profile)
    with Image.open(final_path) as image:
        final_rgb = rgb_sha256(image)
    last = frames[-1]
    last_match = last["pixel_sha256"] == (final_rgb if last["pixel_hash_mode"] == "RGB" else final_artifact.pixel_sha256)
    if not last_match:
        raise RuntimeError("final timelapse frame does not match the independently rendered final PNG")
    try:
        gif = _check_gif(gif_path, final_path, tolerance, max_gif_bytes)
    except GifFidelityError as initial_error:
        if selected != "fast":
            raise
        # Reuse the exact delta-pack frames. Never materialize PNG frames or
        # hold all decoded/indexed frames in memory to recover a GIF.
        if progress is not None:
            progress({"phase": "retry", "completed": 0, "total": len(cursors)})
        started = time.perf_counter()
        save_gif_frames(
            iter_frames(output / "frames.idp"),
            [frame["duration_ms"] for frame in frames],
            gif_path, colors=profile.gif_palette_colors,
            loop=profile.gif_loop, disposal=profile.gif_disposal,
            progress=(
                None if progress is None else
                lambda done, total: progress(
                    {"phase": "retry", "completed": done, "total": total}
                )
            ),
        )
        retry_seconds = time.perf_counter() - started
        gif = _check_gif(gif_path, final_path, tolerance, max_gif_bytes)
        gif["encoding_fallback"] = "local-frame-palettes"
        if fast_summary is not None:
            first = dict(fast_summary["encode"])
            first.pop("gif", None)  # That pathname now contains the successful retry.
            first["strategy"] = "ffmpeg-global-palette"
            first["failure"] = str(initial_error)
            fast_summary["encode"] = {
                "strategy": "local-frame-palettes",
                "gif": str(gif_path),
                "gif_sha256": gif["sha256"],
                "initial_attempt": first,
                "retry_encode_sec": retry_seconds,
                "total_encode_sec": float(first["total_encode_sec"]) + retry_seconds,
            }
            fast_summary["performance"]["encode_sec"] += retry_seconds
            fast_summary["performance"]["pipeline_sec"] += retry_seconds
    if progress is not None:
        progress({"phase": "verify", "completed": 1, "total": 1})
    if history.to_dict() != before_history:
        raise RuntimeError("timelapse export mutated authoritative history")

    manifest = {
        "schema": REPLAY_EXPORT_SCHEMA,
        "session_id": session_id,
        "backend": {"requested": backend, "selected": selected, "fallback_reason": fallback_reason},
        "history": {
            "action_log_sha256": action_log_sha256(history),
            "action_count": len(history.actions),
            "latest_cursor": history.cursor,
        },
        "render_profile": profile.to_dict(),
        "render_profile_digest": profile.digest(),
        "sampling": {
            "mode": mode,
            "every_n": (every_n or _DEFAULT_EVERY_N) if mode == "every_n" else None,
            **({"target_frames": len(cursors)} if mode == "frame_count" else {}),
            "action_zero_included": cursors[0] == 0,
            "latest_included": cursors[-1] == history.cursor,
            "cursor_semantics": "cursor N is state after the first N authored actions",
        },
        "timing": timing,
        "budget": {
            "max_pixel_work": int(max_pixel_work),
            "pixel_work": pixel_work,
            "max_gif_bytes": int(max_gif_bytes),
            "gif_bytes": gif["bytes"],
        },
        "frames": frames,
        "final": {
            "file": final_path.name,
            "png_sha256": final_artifact.png_sha256,
            "pixel_sha256": final_artifact.pixel_sha256,
            "rgb_sha256": final_rgb,
            "last_frame_pixel_match": last_match,
        },
        "gif": {**gif, "display_compositing": "source-over-white",
                "loop": profile.gif_loop, "disposal": profile.gif_disposal,
                "palette_colors_max": profile.gif_palette_colors},
    }
    if fast_summary is not None:
        manifest["fast"] = fast_summary
    return manifest


__all__ = ["BACKENDS", "REPLAY_EXPORT_SCHEMA", "ReplayExport", "export_timelapse", "sample_cursors"]

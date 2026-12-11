"""Measure explicit alternatives against the same observed tonal chains."""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import suppress
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from ..inspection.tonal import _delta_arrays, _measure_delta, _verified_cached_renders, gray
from ..inspection.tonal_patches import _inputs, _measure, _slices
from ..render.layer_export import _publish_file
from .element_edits import ElementEditProposal, preview_element_edits
from .stroke_edits import preview_stroke_edits
from .tonal_area import TonalAreaPlan


def _publish(staged, folder):
    # Directory rename may replace an empty directory on POSIX. Reserve a new
    # destination exclusively, even if another writer appeared during preview.
    folder.mkdir()
    owned = []
    try:
        for source in sorted(staged.iterdir()):
            path = folder / source.name
            _publish_file(source, path)
            owned.append((path, path.lstat()))
    except BaseException:
        # Never recursively delete a directory that a caller can also write to.
        for path, original in owned:
            with suppress(OSError):
                if os.path.samestat(original, path.lstat()):
                    path.unlink()
        with suppress(OSError):
            folder.rmdir()
        raise


def _preview(session, proposal, path, reason, observation_id):
    if isinstance(proposal, ElementEditProposal):
        # Each prepared action keeps its own observed provenance and digest.
        return preview_element_edits(session, proposal, path)
    args = dict(proposal)
    edits = args.pop("edits", ())
    return preview_stroke_edits(session, edits, path, reason=reason,
                                observation_id=observation_id, **args)


def inspect_tonal_proposals(session, proposals, chains, out_dir, *, reason, observation_id,
                            plans=(), deadband=8/255, cached_renders=None, max_pixel_work=100_000_000):
    """Compare 1–4 caller-authored alternatives without applying or ranking them.

    Each alternative is an ElementEditProposal or a mapping of edits/retire_ids/
    additions/erasures. A comparison may include both kinds. The comparison
    observation and reason do not replace provenance on prepared actions.
    All alternatives share the same base, chains and area plans. Candidate
    reports bind the existing preview action digest, state and pixel hash.
    """
    if not isinstance(proposals, Mapping) or not 1 <= len(proposals) <= 4:
        raise ValueError("choose 1–4 named proposals")
    if not isinstance(chains, Mapping) or not 1 <= len(chains) <= 8:
        raise ValueError("choose 1–8 named tonal chains")
    proposals = dict(proposals)
    chains = dict(chains)
    for name in (*proposals, *chains):
        if not isinstance(name, str) or not name.strip() or len(name) > 128:
            raise ValueError("bounded nonempty names required")
    plans = tuple(plans)
    if (len(plans) > 8 or any(not isinstance(p, TonalAreaPlan) for p in plans)
            or len({p.area_id for p in plans}) != len(plans)):
        raise ValueError("choose at most eight distinct explicit area plans")
    allowed = {"edits", "retire_ids", "additions", "erasures"}
    for proposal in proposals.values():
        if isinstance(proposal, ElementEditProposal):
            if isinstance(proposal, Mapping):
                raise ValueError("ambiguous element edit proposal")
        elif not isinstance(proposal, Mapping) or set(proposal) - allowed:
            raise ValueError("proposals contain unsupported edit fields")
    folder = Path(out_dir)
    with session._lock:
        subject_path = session.require_reference("tonal proposal comparison")
        session._assert_subject_current()
        cursor, state = session.history_cursor, session.drawing_state_hash()
        profile = session.render_profile
        profile_digest = profile.digest()
        scale = profile.output_scale
        chain_inputs = {name: _inputs(patches, deadband, scale)[0]
                        for name, patches in chains.items()}
        work = ((len(proposals) + 2) * profile.canvas_width * profile.canvas_height
                * (scale * profile.supersample) ** 2)
        if type(max_pixel_work) is not int or max_pixel_work <= 0 or work > max_pixel_work:
            raise ValueError(f"tonal proposal pixel-work budget exceeded: {work}")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("edit reason required")
        if not isinstance(observation_id, str) or not observation_id.strip():
            raise ValueError("explicit observation_id required")
        session._provenance(observation_id=observation_id,
                            source_observation="tonal proposal comparison", reason=reason)
        cache = _verified_cached_renders(session, profile, cached_renders, {0, cursor})
        subject = gray(subject_path)
        shape = (profile.canvas_height * scale, profile.canvas_width * scale)
        for patches in chain_inputs.values():
            for p in patches:
                _slices(p.subject_box, subject.shape)
                _slices(p.canvas_box, shape, scale)
        if folder.exists() or folder.is_symlink():
            raise FileExistsError(f"tonal proposal destination already exists: {folder}")
        folder.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".img2drawing-tonal-", dir=folder.parent) as tmp:
            staged = Path(tmp) / "candidates"
            staged.mkdir()

            def load(n):
                path = cache.get(n, Path(tmp) / f"{n}.png")
                if n not in cache and not path.exists():
                    session.render_at(n, path)
                return gray(path)

            paper, before = load(0), load(cursor)

            def measure(image):
                return {name: _measure(subject, image, paper, patches, float(deadband), scale)
                        for name, patches in chain_inputs.items()}

            baseline = measure(before)
            results = {}
            for i, (name, proposal) in enumerate(proposals.items(), 1):
                path = staged / f"candidate-{i:02d}.png"
                preview = _preview(session, proposal, path, reason, observation_id)
                after = gray(path)
                areas = []
                if plans:
                    arrays = _delta_arrays(paper, before, after, scale, 8/255, .65)
                    areas = [_measure_delta(arrays, p, scale=scale, coverage_threshold=8/255,
                                            saturation_threshold=.65) for p in plans]
                    del arrays
                results[name] = {"image": str(folder / path.name), "preview": preview,
                                 "chains": measure(after), "areas": areas}
            session._assert_subject_current()
            if (session.history_cursor != cursor or session.drawing_state_hash() != state
                    or session.render_profile.digest() != profile_digest):
                raise RuntimeError("session changed during proposal inspection")
            _publish(staged, folder)
        return {"base_cursor": cursor, "base_state_hash": state, "profile_digest": profile_digest,
                "baseline": baseline, "proposals": results, "pixel_work_upper_bound": work,
                "evidence_binding": "detached previews, not committed renders",
                "artistic_verdict": "NOT_EVALUATED"}

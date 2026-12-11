"""Measure explicit alternatives against the same observed tonal chains."""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import suppress
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageDraw

from ..core.digest import sha256_file
from ..inspection.tonal import _delta_arrays, _measure_delta, _verified_cached_renders, gray
from ..inspection.tonal_patches import TonalPatch, _inputs, _measure, _slices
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


def _boxes(patches, shape, subject_shape, scale):
    # Identical pixel-center convention to the numeric comparison.
    def rect(box, size, factor):
        ys, xs = _slices(box, size, factor)
        return xs.start, ys.start, xs.stop, ys.stop

    return [(rect(p.subject_box, subject_shape, 1), rect(p.canvas_box, shape, scale))
            for p in patches]


def _visible_rgb(path):
    with Image.open(path) as image, image.convert("RGBA") as rgba:
        page = Image.new("RGB", image.size, "white")
        page.paste(rgba, mask=rgba.getchannel("A"))
        return page


def _changes(base, candidate, boxes, scale):
    """Count visible RGB differences once, even when reviewed details overlap."""
    with _visible_rgb(base) as before, _visible_rgb(candidate) as after:
        if before.size != after.size:
            raise ValueError("comparison requires matching output dimensions")
        with ImageChops.difference(before, after) as diff:
            red, green, blue = diff.split()
    with red, green, blue, ImageChops.lighter(red, green) as rg, ImageChops.lighter(rg, blue) as mask:
        def summary():
            bounds = mask.getbbox()
            count = mask.width * mask.height - mask.histogram()[0]
            return {"pixels": count, "bounds": list(bounds) if bounds else None}

        total = summary()
        for _, box in boxes:
            mask.paste(0, box)
        return {"output_scale": scale, "total": total, "outside_details": summary()}


def _comparison(staged, subject, base, names, patches, boxes, folder):
    # At most six columns by five rows. Work from existing full images, one at
    # a time. A reference can have different framing from a drawing.
    paths = [subject, base] + [staged / f"candidate-{i:02d}.png"
                              for i in range(1, len(names) + 1)]
    titles = ["Reference", "Before"] + [f"Edit {i}" for i in range(1, len(names) + 1)]
    tile = 400
    width = tile + 16

    def detail_height(box):
        left, top, right, bottom = box
        return max(1, min(tile, round(tile * (bottom - top) / (right - left))))

    heights = [tile] + [max(map(detail_height, pair)) for pair in boxes]
    out = staged / "comparison.png"
    with Image.new("RGB", (len(paths)*width, sum(heights) + 32*len(heights)),
                   (240, 240, 236)) as sheet:
        labels = ImageDraw.Draw(sheet)
        for col, path in enumerate(paths):
            x, y = col * width + 8, 0
            with Image.open(path) as image:
                for row, height in enumerate(heights):
                    label = titles[col] if not row else f"{titles[col]} / Detail {row}"
                    labels.text((x, y + 6), label, fill=(32, 34, 33), font_size=15)
                    box = None if not row else boxes[row - 1][int(col != 0)]
                    with image.crop(box) as view:
                        # Fill transparency before resizing to preserve white paper.
                        with view.convert("RGBA") as rgba, Image.new("RGB", view.size, "white") as page:
                            page.paste(rgba, mask=rgba.getchannel("A"))
                            ratio = min(tile / page.width, height / page.height)
                            size = tuple(max(1, round(v * ratio)) for v in page.size)
                            with page.resize(size, Image.Resampling.LANCZOS) as fitted:
                                sheet.paste(fitted, (x + (tile - fitted.width)//2,
                                                     y + 24 + (height - fitted.height)//2))
                    y += height + 32
        sheet.save(out)
    return {"image": str(folder / out.name), "sha256": sha256_file(out),
            "edit_order": list(names), "detail_order": [p.label for p in patches],
            "preview_only": True}


def inspect_tonal_proposals(session, proposals, chains, out_dir, *, reason, observation_id,
                            plans=(), deadband=8/255, cached_renders=None, max_pixel_work=100_000_000,
                            review_patches=()):
    """Compare 1–4 caller-authored alternatives without applying or ranking them.

    Each alternative is an ElementEditProposal or a mapping of edits/retire_ids/
    additions/erasures. A comparison may include both kinds. The comparison
    observation and reason do not replace provenance on prepared actions.
    All alternatives share the same base, chains and area plans. Candidate
    reports bind the existing preview action digest, state and pixel hash.
    Optionally supply 1–4 TonalPatch pairs to see the whole page and those
    details in comparison.png. Pass chains=None for a visual review without
    numeric patch chains. Changes count output pixels over white, with
    half-open bounds or None. This display sheet cannot certify a finish.
    """
    if not isinstance(proposals, Mapping) or not 1 <= len(proposals) <= 4:
        raise ValueError("choose 1–4 named proposals")
    visual = chains is None
    if visual:
        chains = {}
    elif not isinstance(chains, Mapping) or not 1 <= len(chains) <= 8:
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
    if not isinstance(review_patches, (tuple, list)) or len(review_patches) > 4:
        raise ValueError("review_patches must be a list or tuple of up to four TonalPatch pairs")
    review_patches = tuple(review_patches)
    if visual and not review_patches:
        raise ValueError("chains=None requires review_patches")
    if (not all(isinstance(p, TonalPatch) for p in review_patches)
            or len({p.label for p in review_patches}) != len(review_patches)):
        raise ValueError("review_patches require distinct labeled TonalPatch pairs")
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
        if visual:
            with Image.open(subject_path) as image:
                subject_shape = (image.height, image.width)
        else:
            subject = gray(subject_path)
            subject_shape = subject.shape
        shape = (profile.canvas_height * scale, profile.canvas_width * scale)
        for patches in chain_inputs.values():
            for p in patches:
                _slices(p.subject_box, subject_shape)
                _slices(p.canvas_box, shape, scale)
        boxes = _boxes(review_patches, shape, subject_shape, scale)
        if folder.exists() or folder.is_symlink():
            raise FileExistsError(f"tonal proposal destination already exists: {folder}")
        folder.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".img2drawing-tonal-", dir=folder.parent) as tmp:
            staged = Path(tmp) / "candidates"
            staged.mkdir()

            def render(n):
                path = cache.get(n, Path(tmp) / f"{n}.png")
                if n not in cache and not path.exists():
                    session.render_at(n, path)
                return path

            numeric = not visual or bool(plans)
            paper = gray(render(0)) if numeric else None
            base = render(cursor)
            before = gray(base) if numeric else None

            def measure(image):
                if visual:
                    return {}
                return {name: _measure(subject, image, paper, patches, float(deadband), scale)
                        for name, patches in chain_inputs.items()}

            baseline = measure(before)
            results = {}
            for i, (name, proposal) in enumerate(proposals.items(), 1):
                path = staged / f"candidate-{i:02d}.png"
                preview = _preview(session, proposal, path, reason, observation_id)
                after = gray(path) if numeric else None
                areas = []
                if plans:
                    arrays = _delta_arrays(paper, before, after, scale, 8/255, .65)
                    areas = [_measure_delta(arrays, p, scale=scale, coverage_threshold=8/255,
                                            saturation_threshold=.65) for p in plans]
                    del arrays
                results[name] = {"image": str(folder / path.name), "preview": preview,
                                 "chains": measure(after), "areas": areas}
                if boxes:
                    results[name]["changes"] = _changes(base, path, boxes, scale)
            extra = {}
            if boxes:
                extra["comparison"] = _comparison(staged, subject_path, base, tuple(results),
                                                  review_patches, boxes, folder)
            session._assert_subject_current()
            if (session.history_cursor != cursor or session.drawing_state_hash() != state
                    or session.render_profile.digest() != profile_digest):
                raise RuntimeError("session changed during proposal inspection")
            _publish(staged, folder)
        return {"base_cursor": cursor, "base_state_hash": state, "profile_digest": profile_digest,
                "baseline": baseline, "proposals": results, "pixel_work_upper_bound": work,
                "evidence_binding": "detached previews, not committed renders",
                "artistic_verdict": "NOT_EVALUATED",
                **extra}

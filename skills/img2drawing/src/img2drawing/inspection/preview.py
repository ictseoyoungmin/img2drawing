"""Session-bound, output-resolution previews for local inspection.

Keep only the last viewport and a bounded list of per-mark digests and bounds.
After an edit, recompose the affected pixels from *current* marks in paint
order. No preview pixels enter the checkpoint or formal inspection evidence.
"""

from __future__ import annotations

from threading import RLock

import PIL
from PIL import Image

from ..core.digest import sha256_obj
from ..core.material import InkElement
from ..render.deposit import _contact_bounds
from ..render.document import _DocumentBudget, document_render_mode, validate_document_work
from ..render.eraser import (
    _eraser_bounds, _eraser_material, erase_local, is_eraser, is_explicit_path_eraser,
)
from ..render.hand import eraser_hand_dynamics, stroke_material
from ..render.ink import build_ink_patch, ink_patch_bounds
from ..render.mixed import _Budget, validate_mixed_stroke
from ..render.pencil import build_patch, load_contact_profile, prepare_stroke, render_image


_MAX_BYTES = 32 * 1024 * 1024
_MAX_ENTRIES = 16384


def _area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def _intersection(a, b):
    box = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return box if box[0] < box[2] and box[1] < box[3] else None


def _window(box, size):
    """Guard Lanczos support and keep the page's separable filter pass order."""
    w, h = size
    left, top = max(0, box[0] - 8), max(0, box[1] - 8)
    right, bottom = min(w, box[2] + 8), min(h, box[3] + 8)
    # Pillow 12.3 resizes vertically first above 100:1, Pillow 13.0.0
    # above 2:1. Match the page's pass order to preserve 8-bit rounding.
    # The extra margin is harmless on older builds with fixed pass order.
    threshold = 2 if PIL.__version__ == "13.0.0" else 100
    if h > threshold * w:
        height = max(bottom - top, threshold * (right - left) + 1)
        top = min(top, h - height)
        bottom = top + height
    else:
        width = max(right - left, (bottom - top + threshold - 1) // threshold)
        left = min(left, w - width)
        right = left + width
    return left, top, right, bottom


def _dirty_box(old, new, viewport, ratio):
    """Include both old and new bounds and the resampling influence halo."""
    if old is None:
        return viewport
    if [k for k in old if k in new] != [k for k in new if k in old]:
        return viewport
    affected = None
    for key in old.keys() ^ new.keys():
        x, y, u, v = old[key] if key in old else new[key]
        box = _intersection(viewport, (x // ratio - 4, y // ratio - 4,
                                       u // ratio + 5, v // ratio + 5))
        if box is not None:
            if affected is None:
                affected = box
            else:
                affected = (min(affected[0], box[0]), min(affected[1], box[1]),
                            max(affected[2], box[2]), max(affected[3], box[3]))
    return affected


def _fallback(ir, profile):
    try:
        major = int(PIL.__version__.split(".", 1)[0])
    except (ValueError, AttributeError):
        major = 0
    if not (0 < major < 13 or PIL.__version__ == "13.0.0"):
        return "unverified resampling backend"
    if ir.layer_document is not None:
        validate_document_work(ir, profile)
        if document_render_mode(ir) != "identity_single_layer_legacy_v1":
            return "isolated layer composition"
    if ir.strokes and ir.ink_elements:
        return "interleaved ink and graphite"
    if any(is_eraser(s) and not is_explicit_path_eraser(s) for s in ir.strokes):
        return "legacy spatial eraser"
    return None


class _Page:
    """Calculate native patch bounds in global coordinates before allocating."""

    def __init__(self, profile, ir, previous):
        self.profile = profile
        self.contact = load_contact_profile(profile.renderer_version)
        self.ratio = profile.supersample
        self.size = (ir.width * profile.output_scale, ir.height * profile.output_scale)
        self.hi_size = tuple(v * self.ratio for v in self.size)
        self.grid = dict(factor=self.ratio * profile.output_scale, hi_size=self.hi_size)
        self.paper = dict(**self.grid, tooth=profile.paper_tooth,
                          paper_scale=profile.paper_scale, paper_seed=profile.paper_seed)
        self.ink = bool(ir.ink_elements)
        self.items = {}
        self.bounds = {}
        self.rasterized = 0
        # The same composite budget applies to the *entire* page, even for
        # a small viewport or an update that reuses every displayed pixel.
        budget = (_DocumentBudget() if ir.layer_document is not None else
                  _Budget() if self.ink else None)
        if budget is not None:
            budget.reserve(self.hi_size[0] * self.hi_size[1])
        ordered = ir.ordered_elements() if self.ink else ir.strokes
        for item in sorted(ordered, key=lambda e: e.layer):
            if isinstance(item, InkElement):
                key = item.digest()
            else:
                if profile.is_mixed_media:
                    validate_mixed_stroke(item)
                key = sha256_obj(vars(item))
            bounds = previous[key] if previous and key in previous else self._bounds(item)
            if budget is not None:
                if not self.ink and is_eraser(item):
                    budget.lift()
                budget.reserve(_area(bounds))
            self.bounds[key] = bounds
            self.items[key] = item

    def _bounds(self, item):
        if self.ink:
            return ink_patch_bounds(item.mark, **self.grid)
        if is_eraser(item):
            profiled = item.tool_state.get("path_lift_contract") == "ordered-graphite-pressure-lift-v1"
            stroke = item if profiled else eraser_hand_dynamics(item)
            return _eraser_bounds(stroke, hardness=_eraser_material(stroke)[1], **self.grid)
        stroke = prepare_stroke(item, None, self.contact)
        if self.contact.opacity_normalized and stroke.opacity <= 0:
            return (0, 0, 1, 1)  # Empty graphite patches still cost one cell.
        return _contact_bounds(stroke, hardness=stroke_material(stroke)[1],
                               profile=self.contact, **self.grid)

    def _paint(self, layer, region):
        x, y = region[:2]
        for key, item in self.items.items():
            hit = _intersection(self.bounds[key], region)
            if hit is None:
                continue
            self.rasterized += 1
            if self.ink:
                bounds, patch = build_ink_patch(item.mark, **self.grid)
            elif is_eraser(item):
                # The full-page charge was reserved in the bounds pass.
                erase_local(layer, item, origin=(x, y), reserve_work=lambda _: None, **self.paper)
                continue
            else:
                bounds, patch = build_patch(prepare_stroke(item, None, self.contact),
                                            graphite=self.profile.graphite_rgb, profile=self.contact,
                                            **self.paper)
            with patch:
                if not _area(bounds):
                    continue
                if bounds != self.bounds[key]:
                    raise RuntimeError("preview patch escaped planned bounds")
                left, top, right, bottom = hit
                layer.alpha_composite(patch, dest=(left - x, top - y),
                                      source=(left - bounds[0], top - bounds[1],
                                              right - bounds[0], bottom - bounds[1]))

    def render(self, box):
        left, top, right, bottom = _window(box, self.size)
        region = tuple(v * self.ratio for v in (left, top, right, bottom))
        size = (region[2] - region[0], region[3] - region[1])
        with Image.new("RGBA", size, self.profile.background_rgba) as page:
            if self.ink:
                self._paint(page, region)
            else:
                with Image.new("RGBA", size, (*self.profile.graphite_rgb, 0)) as graphite:
                    self._paint(graphite, region)
                    page.alpha_composite(graphite)
            with page.resize((right - left, bottom - top), Image.Resampling.LANCZOS) as raster:
                return raster.crop((box[0] - left, box[1] - top, box[2] - left, box[3] - top))


class DrawingPreview:
    """Inspect a session at its persisted render resolution without writing files.

    Use as a context manager. Each image is a caller-owned RGBA copy. The
    optional half-open box is measured in output pixels. The cache budget
    limits the retained RGBA image, not temporary canonical rendering work.
    """

    def __init__(self, session, *, max_cache_bytes: int = _MAX_BYTES):
        from ..session import DrawingSession
        if not isinstance(session, DrawingSession) or session.render_profile is None:
            raise ValueError("preview requires a DrawingSession with a persisted render profile")
        if type(max_cache_bytes) is not int or not 0 <= max_cache_bytes <= _MAX_BYTES:
            raise ValueError("invalid preview cache byte budget")
        self._session = session
        self._profile = session.render_profile
        self._limit = max_cache_bytes
        self._lock = RLock()
        self._closed = False
        self._cached = self._viewport = self._bounds = None
        self.last_update = None

    def __enter__(self):
        if self._closed:
            raise RuntimeError("preview is closed")
        return self

    def __exit__(self, *exc):
        self.close()

    def _discard(self):
        if self._cached is not None:
            self._cached.close()
        self._cached = self._viewport = self._bounds = None

    def close(self):
        with self._lock:
            self._discard()
            self._session = None
            self._closed = True

    def image(self, box: tuple[int, int, int, int] | None = None) -> Image.Image:
        """Render a fresh snapshot. Consume the returned image with a context manager."""
        with self._lock:
            if self._closed:
                raise RuntimeError("preview is closed")
            p = self._profile
            w, h = p.canvas_width * p.output_scale, p.canvas_height * p.output_scale
            if box is None:
                box = (0, 0, w, h)
            if (not isinstance(box, (tuple, list)) or len(box) != 4 or
                    any(type(x) is not int for x in box) or
                    not (0 <= box[0] < box[2] <= w and 0 <= box[1] < box[3] <= h)):
                raise ValueError("preview box must be a nonempty integer region inside the output")
            self.last_update = None
            try:
                return self._update(tuple(box))
            except BaseException:
                self._discard()
                raise

    def _update(self, box):
        p = self._profile
        if self._session.render_profile != p:
            raise ValueError("render profile changed, open a fresh preview")
        ir = self._session.current_ir()
        reason = _fallback(ir, p)
        if reason:
            self._discard()
            with render_image(p.prepared_ir(ir), **p.renderer_kwargs()) as full:
                image = full.crop(box)
            self.last_update = dict(mode="canonical", box=box, redrawn_box=(0, 0, *full.size),
                                    fallback_reason=reason, cache_bytes=0, rasterized_marks=None)
            return image
        page = _Page(p, ir, self._bounds)
        previous = self._bounds if self._viewport == box else None
        dirty = _dirty_box(previous, page.bounds, box, p.supersample)
        retained = _area(box) * 4
        if previous is None:
            self._discard()
            result = page.render(box)
            mode = "region"
        else:
            result = self._cached
            mode = "reuse"
            if dirty is not None:
                with page.render(dirty) as patch:
                    result.paste(patch, (dirty[0] - box[0], dirty[1] - box[1]))
                mode = "dirty"
        if retained <= self._limit and len(page.bounds) <= _MAX_ENTRIES:
            self._cached = result
            self._viewport = box
            self._bounds = page.bounds
            result = result.copy()
        else:
            self._cached = self._viewport = self._bounds = None
        self.last_update = dict(mode=mode, box=box, redrawn_box=dirty, fallback_reason=None,
                                cache_bytes=retained if self._cached is not None else 0,
                                rasterized_marks=page.rasterized)
        return result

"""The pencil renderer: authored stroke IR in, supersampled graphite on paper out."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PIL import Image

from ..core.digest import sha256_obj
from ..core.ir import Stroke, StrokeIR
from .contact_profile import PencilContactProfile, load_pencil_contact_profile
from .contract import CONTACT_WIDTH_CONTRACT, OPACITY_NORMALIZED_CONTRACT, PRESSURE_LIFT_CONTRACT, RENDERER_ID, RENDERER_VERSION, contract_for_identity, MIXED_MEDIA_CONTRACT, MIXED_RENDERER_VERSIONS
from .deposit import build_patch
from .eraser import erase, is_eraser
from .grades import get_pencil_preset, prepare_grade
from .hand import pencil_hand_dynamics
from .paper import paper_settings

DEFAULT_SUPERSAMPLE = 4
HIGH_QUALITY_SUPERSAMPLE = 8
DEFAULT_GRAPHITE = (36, 34, 32)
DEFAULT_BACKGROUND = (255, 255, 255, 255)


def load_contact_profile(renderer_version: str = RENDERER_VERSION) -> PencilContactProfile:
    """Resolve immutable contact behavior without changing global renderer state."""
    contract = (CONTACT_WIDTH_CONTRACT if renderer_version in MIXED_RENDERER_VERSIONS
                else contract_for_identity(RENDERER_ID, renderer_version))
    profile = load_pencil_contact_profile(None)
    if contract is CONTACT_WIDTH_CONTRACT:
        return replace(profile, opacity_normalized=True, contact_width_control=True)
    return replace(profile, opacity_normalized=True) if contract in (OPACITY_NORMALIZED_CONTRACT, PRESSURE_LIFT_CONTRACT) else profile


def prepare_stroke(stroke: Stroke, grade: str | None, profile: PencilContactProfile) -> Stroke:
    """Derive the render-time stroke: named grade first, then hand dynamics."""

    return pencil_hand_dynamics(prepare_grade(stroke, grade), profile)


def _graphite_patch(stroke, grade, profile, patch_cache, **kwargs):
    """Reuse only the uncomposited deposit, including across a first ink addition."""
    def build():
        return build_patch(prepare_stroke(stroke, grade, profile), profile=profile, **kwargs)

    if patch_cache is None:
        return build()
    # Same-ID edits can change any authored curve, seed input or nested tool
    # field. Include the entire replay stroke *before* grade and hand dynamics.
    key = ("graphite", profile, sha256_obj((vars(stroke), grade, kwargs)))
    return patch_cache.get_or_build(key, build)


def render_image(
    ir: StrokeIR,
    *,
    background=DEFAULT_BACKGROUND,
    scale: int = 1,
    supersample: int = DEFAULT_SUPERSAMPLE,
    graphite=DEFAULT_GRAPHITE,
    grade: str | None = None,
    renderer_version: str = RENDERER_VERSION,
) -> Image.Image:
    """Render ``ir`` and return the RGBA image at ``scale`` x canvas size."""

    return _render_image(ir, background=background, scale=scale, supersample=supersample,
                         graphite=graphite, grade=grade, renderer_version=renderer_version)


def _render_image(ir, *, background, scale, supersample, graphite, renderer_version,
                  grade=None, patch_cache=None):
    if getattr(ir, "layer_document", None) is not None:
        from .document import render_document_image
        return render_document_image(ir, background=background, scale=scale,
                                     supersample=supersample, graphite=graphite,
                                     grade=grade, renderer_version=renderer_version)
    with _render_working_image(ir, background=background, scale=scale,
                               supersample=supersample, graphite=graphite,
                               grade=grade, renderer_version=renderer_version,
                               patch_cache=patch_cache) as canvas:
        return canvas.resize((int(ir.width * scale), int(ir.height * scale)),
                             Image.Resampling.LANCZOS)


def _render_working_image(
    ir, *, background, scale, supersample, graphite, grade=None,
    renderer_version=RENDERER_VERSION, ordered_elements=None, budget=None, patch_cache=None,
):
    """Render without resampling; document order never rewrites material fields.

    The caller owns the returned image. ``ordered_elements`` and ``budget`` are
    internal document hooks; the default retains the legacy composition order.
    """

    if renderer_version in MIXED_RENDERER_VERSIONS:
        from .mixed import _render_mixed_working
        return _render_mixed_working(ir, background=background, scale=scale,
                                     supersample=supersample, graphite=graphite,
                                     grade=grade, renderer_version=renderer_version,
                                     ordered_elements=ordered_elements, budget=budget,
                                     patch_cache=patch_cache)
    if ir.media_contract is not None or ir.ink_elements or ir.element_order:
        raise ValueError("mixed history requires a mixed-media renderer")
    if int(scale) != scale or scale < 1:
        raise ValueError("scale must be a positive integer")
    if int(supersample) != supersample or supersample < 2:
        raise ValueError("supersample must be an integer >= 2")
    if grade is not None:
        get_pencil_preset(grade)
    profile = load_contact_profile(renderer_version)
    factor = float(int(scale) * int(supersample))
    hi_size = (int(ir.width * factor), int(ir.height * factor))
    tooth, paper_scale, paper_seed = paper_settings(ir)
    graphite_rgb = (int(graphite[0]), int(graphite[1]), int(graphite[2]))
    ordered = (sorted(ir.strokes, key=lambda item: item.layer)
               if ordered_elements is None else ordered_elements)
    if budget is not None:
        budget.reserve(hi_size[0] * hi_size[1])
    with Image.new("RGBA", hi_size, (*graphite_rgb, 0)) as graphite_canvas:
        for stroke in ordered:
            if is_eraser(stroke):
                if budget is not None:
                    budget.lift()
                erase(
                    graphite_canvas, stroke, factor=factor, hi_size=hi_size,
                    tooth=tooth, paper_scale=paper_scale, paper_seed=paper_seed,
                    reserve_work=budget.reserve if budget is not None else None,
                    allow_pressure_lift=renderer_version in (PRESSURE_LIFT_CONTRACT.renderer_version, CONTACT_WIDTH_CONTRACT.renderer_version),
                )
                continue
            bounds, layer = _graphite_patch(
                stroke, grade, profile, patch_cache,
                factor=factor, hi_size=hi_size, tooth=tooth, paper_scale=paper_scale,
                paper_seed=paper_seed, graphite=graphite_rgb,
            )
            with layer:
                if budget is not None:
                    budget.reserve(layer.width * layer.height)
                graphite_canvas.alpha_composite(layer, dest=(bounds[0], bounds[1]))
        with Image.new("RGBA", hi_size, background) as base:
            return Image.alpha_composite(base, graphite_canvas)


def render(
    ir: StrokeIR,
    path: str | Path,
    background=DEFAULT_BACKGROUND,
    *,
    scale: int = 1,
    supersample: int = DEFAULT_SUPERSAMPLE,
    graphite=DEFAULT_GRAPHITE,
    grade: str | None = None,
    renderer_version: str = RENDERER_VERSION,
) -> None:
    """Render ``ir`` to ``path`` (PNG keeps RGBA; JPEG is flattened to RGB)."""

    final = render_image(ir, background=background, scale=scale, supersample=supersample, graphite=graphite, grade=grade,
                         renderer_version=renderer_version)
    output = str(path)
    if output.lower().endswith((".jpg", ".jpeg")):
        final.convert("RGB").save(output, quality=95)
    else:
        final.save(output)


__all__ = [
    "DEFAULT_SUPERSAMPLE",
    "HIGH_QUALITY_SUPERSAMPLE",
    "build_patch",
    "erase",
    "is_eraser",
    "load_contact_profile",
    "prepare_stroke",
    "render",
    "render_image",
]

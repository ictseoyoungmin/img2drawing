"""Versioned raster configuration bound into every session checkpoint.

A ``RenderProfile`` is the complete deterministic renderer input for canonical render/replay
apart from authored strokes: canvas, paper, supersampling, colours, GIF policy, and the renderer
identity plus contract digest that must match this package for exact output. Inspection reuses the
persisted material/identity authority but may choose an evidence-only supersampling budget.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Mapping

from ..core.digest import sha256_obj
from ..core.ir import StrokeIR
from ..core.material import MIXED_HISTORY_CONTRACT, StyledInkPath, Screentone
from .contract import (CONTACT_WIDTH_CONTRACT, OPACITY_NORMALIZED_CONTRACT, PRESSURE_LIFT_CONTRACT, RENDERER_ID, RENDERER_VERSION,
                       canonical_identity, verify_contract_digest, MIXED_MEDIA_CONTRACT, STYLED_INK_CONTRACT, SCREENTONE_CONTRACT, validate_mixed_raster_budget)
from .paper import DEFAULT_PAPER_SCALE, DEFAULT_PAPER_SEED, DEFAULT_PAPER_TOOTH
from .pencil import DEFAULT_SUPERSAMPLE

RENDER_PROFILE_SCHEMA = "img2drawing.render_profile.v2"
# v1 profiles (img2drawing <= 1.0.3) carry no contract digest; they resume only when their
# renderer identity is pixel-equivalent to the current renderer.
_LEGACY_RENDER_PROFILE_SCHEMAS = ("img2drawing.vnext.render_profile.v1",)
SEED_DOMAIN = "pencil-contact-stroke-and-paper-coordinate-v1"
_FIELDS = {
    "profile_id",
    "renderer_id",
    "renderer_version",
    "renderer_contract_digest",
    "canvas_width",
    "canvas_height",
    "material_profile",
    "paper_tooth",
    "paper_scale",
    "paper_seed",
    "supersample",
    "output_scale",
    "background_rgba",
    "graphite_rgb",
    "seed_domain",
    "compositing",
    "png_mode",
    "gif_palette_colors",
    "gif_loop",
    "gif_disposal",
}

_DEFAULT_EVERY_N = 4
_SAMPLING_MODES = ("action", "every_n", "frame_count")


def _replay_sampling(final_cursor, mode, every_n, target_frames):
    """Resolve frame count and optional fixed step without materializing any cursors."""
    if type(final_cursor) is not int or final_cursor < 0:
        raise ValueError("final_cursor must be a nonnegative integer")
    if mode not in _SAMPLING_MODES:
        raise ValueError(f"timelapse mode must be one of {_SAMPLING_MODES}")
    if mode == "frame_count":
        if every_n is not None:
            raise ValueError("every_n cannot be combined with mode='frame_count'")
        minimum = 2 if final_cursor else 1
        if type(target_frames) is not int or not minimum <= target_frames <= final_cursor + 1:
            raise ValueError(f"target_frames must be an integer in [{minimum}, {final_cursor+1}]")
        return target_frames, None
    if target_frames is not None:
        raise ValueError("target_frames requires mode='frame_count'")
    step = _DEFAULT_EVERY_N if every_n is None else every_n
    if mode == "action":
        step = 1
    if type(step) is not int or step < 1:
        raise ValueError("every_n must be a positive integer")
    return 1 + (final_cursor + step - 1) // step, step


def _text(value: Any, field: str) -> str:
    result = str(value).strip()
    if not result:
        raise ValueError(f"{field} must be non-empty")
    return result


def _channels(values: Any, count: int, field: str) -> tuple[int, ...]:
    try:
        raw = tuple(values)
        result = tuple(int(value) for value in raw)
    except TypeError as exc:
        raise TypeError(f"{field} must contain {count} integer channels") from exc
    if (
        len(result) != count
        or any(converted != original for converted, original in zip(result, raw))
        or any(value < 0 or value > 255 for value in result)
    ):
        raise ValueError(f"{field} must contain {count} channels in [0,255]")
    return result


@dataclass(frozen=True)
class RenderProfile:
    """Complete deterministic renderer input, separate from authored style guidance."""

    profile_id: str
    renderer_id: str
    renderer_version: str
    canvas_width: int
    canvas_height: int
    material_profile: str = "builtin:pencil-contact"
    paper_tooth: float = DEFAULT_PAPER_TOOTH
    paper_scale: float = DEFAULT_PAPER_SCALE
    paper_seed: int = DEFAULT_PAPER_SEED
    supersample: int = DEFAULT_SUPERSAMPLE
    output_scale: int = 1
    background_rgba: tuple[int, int, int, int] = (255, 255, 255, 255)
    graphite_rgb: tuple[int, int, int] = (36, 34, 32)
    seed_domain: str = SEED_DOMAIN
    compositing: str = "rgba-source-over-background-v1"
    png_mode: str = "RGBA"
    gif_palette_colors: int = 256
    gif_loop: int = 0
    # New profiles use retain-previous, which permits compact rectangle GIFs.
    # from_dict always reads the explicit persisted value.
    gif_disposal: int = 1
    renderer_contract_digest: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "profile_id", _text(self.profile_id, "profile_id"))
        renderer_id, renderer_version = canonical_identity(
            _text(self.renderer_id, "renderer_id"), _text(self.renderer_version, "renderer_version")
        )
        object.__setattr__(self, "renderer_id", renderer_id)
        object.__setattr__(self, "renderer_version", renderer_version)
        object.__setattr__(
            self, "renderer_contract_digest", verify_contract_digest(self.renderer_contract_digest,
                renderer_id=renderer_id, renderer_version=renderer_version)
        )
        width, height = int(self.canvas_width), int(self.canvas_height)
        if width <= 0 or height <= 0:
            raise ValueError("render profile canvas dimensions must be positive")
        object.__setattr__(self, "canvas_width", width)
        object.__setattr__(self, "canvas_height", height)
        material = _text(self.material_profile, "material_profile")
        expected_material = "builtin:mixed-media" if self.is_mixed_media else "builtin:pencil-contact"
        if material != expected_material:
            raise ValueError("unsupported material_profile for the selected renderer identity; custom file paths are not portable")
        object.__setattr__(self, "material_profile", material)
        tooth = float(self.paper_tooth)
        scale = float(self.paper_scale)
        seed = int(self.paper_seed)
        if not 0.0 <= tooth <= 1.0:
            raise ValueError("paper_tooth must be in [0,1]")
        if not 0.35 <= scale <= 4.0:
            raise ValueError("paper_scale must be in [0.35,4.0]")
        if seed != self.paper_seed or not 0 <= seed <= 0xFFFFFFFF:
            raise ValueError("paper_seed must be an unsigned 32-bit integer")
        object.__setattr__(self, "paper_tooth", tooth)
        object.__setattr__(self, "paper_scale", scale)
        object.__setattr__(self, "paper_seed", seed)
        supersample, output_scale = int(self.supersample), int(self.output_scale)
        if supersample != self.supersample or supersample < 2:
            raise ValueError("supersample must be >= 2")
        if output_scale != self.output_scale or output_scale < 1:
            raise ValueError("output_scale must be >= 1")
        object.__setattr__(self, "supersample", supersample)
        object.__setattr__(self, "output_scale", output_scale)
        if self.is_mixed_media:
            validate_mixed_raster_budget(width, height, supersample, output_scale)
        object.__setattr__(self, "background_rgba", _channels(self.background_rgba, 4, "background_rgba"))
        object.__setattr__(self, "graphite_rgb", _channels(self.graphite_rgb, 3, "graphite_rgb"))
        if _text(self.seed_domain, "seed_domain") != SEED_DOMAIN:
            raise ValueError("unsupported seed_domain")
        object.__setattr__(self, "seed_domain", SEED_DOMAIN)
        if _text(self.compositing, "compositing") != "rgba-source-over-background-v1":
            raise ValueError("unsupported compositing policy")
        object.__setattr__(self, "compositing", "rgba-source-over-background-v1")
        if _text(self.png_mode, "png_mode") != "RGBA":
            raise ValueError("unsupported PNG mode")
        object.__setattr__(self, "png_mode", "RGBA")
        colors, loop, disposal = int(self.gif_palette_colors), int(self.gif_loop), int(self.gif_disposal)
        if colors != self.gif_palette_colors or not 2 <= colors <= 256:
            raise ValueError("gif_palette_colors must be in [2,256]")
        if loop != self.gif_loop or loop < 0:
            raise ValueError("gif_loop must be >= 0")
        if disposal != self.gif_disposal or disposal not in (1, 2, 3):
            raise ValueError("gif_disposal must be 1, 2, or 3")
        object.__setattr__(self, "gif_palette_colors", colors)
        object.__setattr__(self, "gif_loop", loop)
        object.__setattr__(self, "gif_disposal", disposal)

    @classmethod
    def canonical(cls, width: int, height: int) -> "RenderProfile":
        return cls(
            profile_id="pencil-contact-canonical-v1",
            renderer_id=RENDERER_ID,
            renderer_version=RENDERER_VERSION,
            canvas_width=int(width),
            canvas_height=int(height),
        )

    @classmethod
    def opacity_normalized(cls, width: int, height: int, *, pressure_lift: bool = False,
                           contact_width: bool = False) -> "RenderProfile":
        """Opt into normalized contact; width control also supports pressure lift."""
        if type(pressure_lift) is not bool or type(contact_width) is not bool:
            raise ValueError("pressure_lift and contact_width must be boolean")
        contract = (CONTACT_WIDTH_CONTRACT if contact_width else
                    PRESSURE_LIFT_CONTRACT if pressure_lift else OPACITY_NORMALIZED_CONTRACT)
        return cls(
            profile_id="pencil-contact-opacity-normalized-v3" if contact_width else
                       "pencil-contact-opacity-normalized-v2" if pressure_lift else "pencil-contact-opacity-normalized-v1",
            renderer_id=contract.renderer_id,
            renderer_version=contract.renderer_version,
            renderer_contract_digest=contract.digest(),
            canvas_width=int(width),
            canvas_height=int(height),
        )

    @property
    def is_mixed_media(self) -> bool:
        return (self.renderer_id,self.renderer_version) in (
            MIXED_MEDIA_CONTRACT.identity,STYLED_INK_CONTRACT.identity,SCREENTONE_CONTRACT.identity)

    @property
    def supports_styled_ink(self) -> bool:
        return (self.renderer_id,self.renderer_version) in (
            STYLED_INK_CONTRACT.identity,SCREENTONE_CONTRACT.identity)

    @property
    def supports_screentone(self) -> bool:
        return (self.renderer_id,self.renderer_version)==SCREENTONE_CONTRACT.identity

    def validate_ink_mark(self, mark) -> None:
        if not self.is_mixed_media:
            raise ValueError("ink requires mixed-media profile")
        if isinstance(mark,Screentone) and not self.supports_screentone:
            raise ValueError("screentone requires RenderProfile.mixed_media(..., screentones=True)")
        if isinstance(mark,StyledInkPath) and not self.supports_styled_ink:
            raise ValueError("styled ink requires RenderProfile.mixed_media(..., styled_paths=True)")

    @classmethod
    def mixed_media(cls, width: int, height: int, *, supersample: int = 4,
                    output_scale: int = 1, background_rgba=(255, 255, 255, 255),
                    styled_paths: bool = True, screentones: bool | None = None) -> "RenderProfile":
        """Default mixed v3; screentones=False selects v2, styled_paths=False selects v1.

        The None default follows styled_paths for backward-compatible v1 selection.
        Explicitly enabling screentones requires styled_paths=True.
        """
        if type(styled_paths) is not bool:
            raise ValueError("styled_paths must be boolean")
        if screentones is None:
            screentones=styled_paths
        if type(screentones) is not bool or (screentones and not styled_paths):
            raise ValueError("screentones must be boolean and require styled_paths")
        validate_mixed_raster_budget(width, height, supersample, output_scale)
        contract=(SCREENTONE_CONTRACT if screentones else
                  STYLED_INK_CONTRACT if styled_paths else MIXED_MEDIA_CONTRACT)
        return cls(profile_id=contract.renderer_version, renderer_id=contract.renderer_id,
                   renderer_version=contract.renderer_version,
                   renderer_contract_digest=contract.digest(),
                   canvas_width=width, canvas_height=height,
                   material_profile="builtin:mixed-media", supersample=supersample,
                   output_scale=output_scale, background_rgba=background_rgba)

    def estimate_timelapse(self, final_cursor: int, *, mode: str = "every_n",
                           every_n: int | None = None, target_frames: int | None = None,
                           max_pixel_work: int = 20_000_000) -> dict:
        """Count sampled working pixels without rendering or allocating a cursor list.

        Use the current session cursor or a prospective action count. The minimum
        interval is for every_n sampling (default 4), including both endpoints.
        Use mode="frame_count" with target_frames to plan an exact number of
        distinct cursors. max_target_frames is the largest count that fits, or
        None when the required endpoints alone exceed the budget. GIF bytes
        and per-frame composition limits are separate checks.
        """
        frames, _ = _replay_sampling(final_cursor, mode, every_n, target_frames)
        if type(max_pixel_work) is not int or max_pixel_work < 1:
            raise ValueError("max_pixel_work must be a positive integer")

        pixels = self.canvas_width * self.canvas_height * (self.output_scale * self.supersample) ** 2
        endpoints = 2 if final_cursor else 1
        slots = max_pixel_work // pixels
        minimum_step = None
        if slots >= endpoints:
            # Cursor zero consumes one slot. Each remaining slot covers an interval.
            minimum_step = (final_cursor + slots - 2) // (slots - 1) if final_cursor else 1
        return {
            "frame_count": frames,
            "pixels_per_frame": pixels,
            "pixel_work": frames * pixels,
            "minimum_pixel_work": endpoints * pixels,
            "max_pixel_work": max_pixel_work,
            "within_budget": frames <= slots,
            "minimum_every_n": minimum_step,
            "max_target_frames": min(slots, final_cursor + 1) if slots >= endpoints else None,
        }

    def validate_history(self, history) -> None:
        self.validate_canvas(history.width, history.height)
        expected = MIXED_HISTORY_CONTRACT if self.is_mixed_media else None
        if history.media_contract != expected:
            raise ValueError("history and render profile media contracts do not match")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": RENDER_PROFILE_SCHEMA,
            "profile_id": self.profile_id,
            "renderer_id": self.renderer_id,
            "renderer_version": self.renderer_version,
            "renderer_contract_digest": self.renderer_contract_digest,
            "canvas_width": self.canvas_width,
            "canvas_height": self.canvas_height,
            "material_profile": self.material_profile,
            "paper_tooth": self.paper_tooth,
            "paper_scale": self.paper_scale,
            "paper_seed": self.paper_seed,
            "supersample": self.supersample,
            "output_scale": self.output_scale,
            "background_rgba": list(self.background_rgba),
            "graphite_rgb": list(self.graphite_rgb),
            "seed_domain": self.seed_domain,
            "compositing": self.compositing,
            "png_mode": self.png_mode,
            "gif_palette_colors": self.gif_palette_colors,
            "gif_loop": self.gif_loop,
            "gif_disposal": self.gif_disposal,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "RenderProfile":
        schema = raw.get("schema")
        if schema not in (None, RENDER_PROFILE_SCHEMA, *_LEGACY_RENDER_PROFILE_SCHEMAS):
            raise ValueError(f"unsupported render profile schema: {schema!r}")
        unknown = set(raw).difference(_FIELDS | {"schema"})
        if unknown:
            raise ValueError(f"render profile contains unsupported fields: {sorted(unknown)}")
        optional = {"renderer_contract_digest"}
        missing = _FIELDS.difference(raw).difference(optional)
        if missing:
            raise ValueError(f"render profile is missing fields: {sorted(missing)}")
        return cls(**{field: raw[field] for field in _FIELDS if field in raw})

    def digest(self) -> str:
        return sha256_obj(self.to_dict())

    def validate_canvas(self, width: int, height: int) -> None:
        if (self.canvas_width, self.canvas_height) != (int(width), int(height)):
            raise ValueError("render profile canvas does not match session canvas")

    def prepared_ir(self, ir):
        """Return a render-only view whose paper state comes from this profile."""

        self.validate_canvas(ir.width, ir.height)
        expected = MIXED_HISTORY_CONTRACT if self.is_mixed_media else None
        if ir.media_contract != expected:
            raise ValueError("IR and render profile media contracts do not match")
        ir.ordered_elements()
        for element in ir.ink_elements:
            self.validate_ink_mark(element.mark)
        if self.is_mixed_media:
            # InkElement and its decoded mark are frozen value objects; copy the
            # lists and mutable graphite/metadata, not every immutable point.
            prepared = StrokeIR(ir.width, ir.height, deepcopy(ir.strokes), deepcopy(ir.metadata),
                                media_contract=ir.media_contract, ink_elements=list(ir.ink_elements),
                                element_order=list(ir.element_order))
            if getattr(ir, "layer_document", None) is not None:
                prepared.layer_document = ir.layer_document
            if getattr(ir,"_legacy_inline_pressure",False):
                setattr(prepared,"_legacy_inline_pressure",True)
        else:
            prepared = deepcopy(ir)
        metadata = deepcopy(prepared.metadata if isinstance(prepared.metadata, dict) else {})
        metadata["paper"] = {
            "tooth": self.paper_tooth,
            "scale": self.paper_scale,
            "seed": self.paper_seed,
        }
        prepared.metadata = metadata
        return prepared

    def renderer_kwargs(self) -> dict[str, Any]:
        return {
            "background": self.background_rgba,
            "scale": self.output_scale,
            "supersample": self.supersample,
            "graphite": self.graphite_rgb,
            "renderer_version": self.renderer_version,
        }


__all__ = ["RENDER_PROFILE_SCHEMA", "SEED_DOMAIN", "RenderProfile"]

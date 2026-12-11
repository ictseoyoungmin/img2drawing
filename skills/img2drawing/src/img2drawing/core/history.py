from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import math
from typing import Any, Sequence

from .ir import Stroke, StrokeIR
from .material import (INK_ACTION_SCHEMA, INK_ACTION_KINDS, MIXED_HISTORY_CONTRACT,
                       InkAction, InkElement)
from .layers import (LAYER_ACTION_SCHEMA, LAYER_ACTION_KINDS, LayerAction, LayerDocument,
                     apply_layer_action as reduce_layer_action)
from .stroke import shaped_pressure_profile
from .tools import ToolState


def _json_native(value):
    if isinstance(value, tuple):
        return [_json_native(v) for v in value]
    if isinstance(value, list):
        return [_json_native(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_native(v) for k, v in value.items()}
    return value


@dataclass
class CanvasAction:
    seq: int
    action: str
    stage: str
    payload: dict[str, Any]
    logical_time: float | None = None
    part: str | None = None
    role: str | None = None
    tool_state: dict[str, Any] | None = None
    provenance: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        # Backward-compatible action hashing: legacy sessions did not have provenance.
        if data.get("provenance") is None:
            data.pop("provenance", None)
        return _json_native(data)


# Mixed history records are owned, read-only JSON values. Legacy CanvasAction
# remains mutable for historical low-level callers. The sealed mixed record
# allows identity-based prefix validation without trusting mutable nested data.
def _immutable_error(*args, **kwargs):
    raise TypeError("mixed history records are read-only; author a replacement action")


class _ReadOnlyDict(dict):
    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _immutable_error

    def __deepcopy__(self, memo):
        return {deepcopy(k, memo): deepcopy(v, memo) for k,v in self.items()}


class _ReadOnlyList(list):
    __setitem__ = __delitem__ = __iadd__ = __imul__ = append = clear = extend = insert = pop = remove = reverse = sort = _immutable_error

    def __deepcopy__(self, memo):
        return [deepcopy(v, memo) for v in self]


def _readonly_json(value):
    if isinstance(value, dict):
        return _ReadOnlyDict((str(k), _readonly_json(v)) for k,v in value.items())
    if isinstance(value, (list, tuple)):
        return _ReadOnlyList(_readonly_json(v) for v in value)
    if value is None or type(value) in (str, bool, int, float):
        return value
    raise TypeError("mixed history requires JSON-native action records")


class _MixedCanvasAction(CanvasAction):
    """Internal immutable record; serialization always returns detached values."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # A sealed record must not retain mutable values in scalar fields.
        if (type(self.seq) is not int or self.seq<1 or type(self.action) is not str
                or type(self.stage) is not str
                or any(v is not None and type(v) is not str for v in (self.part,self.role))
                or (self.logical_time is not None and type(self.logical_time) not in (int,float))):
            raise ValueError("invalid mixed action scalar fields")
        for name in ("payload", "tool_state", "provenance"):
            object.__setattr__(self, name, _readonly_json(getattr(self, name)))
        object.__setattr__(self, "_sealed", True)

    def __setattr__(self, name, value):
        if getattr(self, "_sealed", False):
            _immutable_error()
        object.__setattr__(self, name, value)

    def __delattr__(self, name):
        if getattr(self, "_sealed", False):
            _immutable_error()
        object.__delattr__(self, name)

    def to_dict(self):
        result = {name: _json_native(getattr(self, name))
                  for name in ("seq","action","stage","payload","logical_time",
                               "part","role","tool_state","provenance")}
        if self.provenance is None:
            result.pop("provenance")
        return result

    def __deepcopy__(self, memo):
        # Explicit copies are editable detached CanvasAction records, not aliases
        # to the authority. Rollback itself shares sealed records by reference.
        return CanvasAction(**self.to_dict())


def _persisted_stroke(stroke: Stroke) -> dict[str, Any]:
    """Serialize a stroke without the parts that are recomputed on load.

    Two things are deliberately absent. A derived pressure curve is a pure
    function of the point count and the tool taper, so persisting it stores the
    renderer's arithmetic as if it were an authored decision. And ``tool_state``
    lives once on the action record; repeating it inside the payload doubled the
    largest field in the file.
    """
    data = asdict(stroke)
    if not data.pop("pressure_authored", False):
        data["pressure"] = None
    data.pop("tool_state", None)
    return data


def _derive_pressure(tool_state: dict[str, Any] | None, n: int) -> list[float] | None:
    if not isinstance(tool_state, dict) or n <= 0:
        return None
    try:
        pressure = float(tool_state["pressure"])
        taper_in = float(tool_state.get("taper_in", 0.0))
        taper_out = float(tool_state.get("taper_out", 0.0))
    except (KeyError, TypeError, ValueError):
        return None
    return shaped_pressure_profile(
        n,
        start=max(0.05, pressure * (0.25 + 0.20 * (1.0 - taper_in))),
        peak=min(1.0, pressure * 1.18),
        end=max(0.04, pressure * (0.20 + 0.20 * (1.0 - taper_out))),
    )


def _stroke_from_dict(data: dict[str, Any], tool_state: dict[str, Any] | None = None) -> Stroke:
    d = deepcopy(data)
    d["points"] = [tuple(map(float, p)) for p in d.get("points", [])]
    if d.get("tool_state") is None and tool_state is not None:
        d["tool_state"] = deepcopy(tool_state)
    if d.get("pressure") is not None:
        # An older session, or an explicitly authored curve: keep exactly what it stored.
        d["pressure"] = [float(v) for v in d["pressure"]]
        d.setdefault("pressure_authored", True)
    else:
        d["pressure"] = _derive_pressure(d.get("tool_state"), len(d["points"]))
        d["pressure_authored"] = False
    return Stroke(**d)


def _segment_bounds(stroke: Stroke, start_index: int, end_index: int) -> tuple[int, int]:
    start = int(start_index)
    end = int(end_index)
    if start < 0 or end < 0 or start >= end or end >= len(stroke.points):
        raise ValueError(
            f"invalid stroke segment point range [{start}, {end}] for {len(stroke.points)} points"
        )
    return start, end


def _append_local_edit(stroke: Stroke, *, kind: str, action: CanvasAction) -> None:
    ts = deepcopy(stroke.tool_state) if isinstance(stroke.tool_state, dict) else {}
    edits = list(ts.get("local_edits") or [])
    record: dict[str, Any] = {
        "kind": kind,
        "seq": int(action.seq),
    }
    if action.provenance:
        record.update(deepcopy(action.provenance))
    p = action.payload
    if "start_index" in p:
        record["start_index"] = int(p["start_index"])
    if "end_index" in p:
        record["end_index"] = int(p["end_index"])
    if "strength" in p:
        record["strength"] = float(p["strength"])
    edits.append(record)
    ts["local_edits"] = edits
    stroke.tool_state = ts


def _replay_segment_replace(stroke: Stroke, action: CanvasAction) -> Stroke:
    p = action.payload
    out = deepcopy(stroke)
    start, end = _segment_bounds(out, p["start_index"], p["end_index"])
    replacement = [tuple(map(float, q)) for q in p.get("points", [])]
    if len(replacement) < 2:
        raise ValueError("segment replacement requires at least two points")
    if bool(p.get("lock_boundaries", True)):
        replacement[0] = tuple(map(float, out.points[start]))
        replacement[-1] = tuple(map(float, out.points[end]))

    original_pressure = out.pressure
    replacement_pressure = p.get("pressure")
    if original_pressure is None:
        if replacement_pressure is not None:
            raise ValueError("cannot introduce local pressure into a pressure-less stroke")
        new_pressure = None
    else:
        if len(original_pressure) != len(out.points):
            raise ValueError("stroke pressure must align with points for local segment edit")
        if replacement_pressure is None:
            p0, p1 = float(original_pressure[start]), float(original_pressure[end])
            if len(replacement) == 2:
                repl_pressure = [p0, p1]
            else:
                repl_pressure = [p0 + (p1 - p0) * (i / (len(replacement) - 1)) for i in range(len(replacement))]
        else:
            repl_pressure = [float(v) for v in replacement_pressure]
            if len(repl_pressure) != len(replacement):
                raise ValueError("segment replacement pressure count must match replacement points")
        new_pressure = list(map(float, original_pressure[:start])) + repl_pressure + list(map(float, original_pressure[end + 1 :]))

    out.points = list(map(lambda q: (float(q[0]), float(q[1])), out.points[:start])) + replacement + list(
        map(lambda q: (float(q[0]), float(q[1])), out.points[end + 1 :])
    )
    out.pressure = new_pressure
    _append_local_edit(out, kind="segment_replace", action=action)
    return out.cleaned()


def _replay_segment_soft_lift(stroke: Stroke, action: CanvasAction) -> Stroke:
    p = action.payload
    out = deepcopy(stroke)
    start, end = _segment_bounds(out, p["start_index"], p["end_index"])
    if out.pressure is None or len(out.pressure) != len(out.points):
        raise ValueError("segment soft lift requires explicit point-aligned pressure")
    strength = float(p["strength"])
    if not 0.0 <= strength <= 1.0:
        raise ValueError("erase strength must be in [0,1]")
    feather = max(0, int(p.get("feather_points", 0)))
    pressure = [float(v) for v in out.pressure]

    # Full attenuation inside the selected range; deterministic linear feather outside it.
    weights: dict[int, float] = {i: 1.0 for i in range(start, end + 1)}
    for k in range(1, feather + 1):
        weight = (feather - k + 1) / (feather + 1)
        left = start - k
        right = end + k
        if left >= 0:
            weights[left] = max(weights.get(left, 0.0), weight)
        if right < len(pressure):
            weights[right] = max(weights.get(right, 0.0), weight)
    for i, weight in weights.items():
        pressure[i] = max(0.0, min(1.0, pressure[i] * (1.0 - strength * weight)))
    out.pressure = pressure
    _append_local_edit(out, kind="segment_soft_lift", action=action)
    return out.cleaned()


def _require_editable_graphite(stroke: Stroke) -> None:
    if (stroke.tool_state or {}).get("path_lift_contract") in {"ordered-graphite-lift-v1", "ordered-graphite-pressure-lift-v1"}:
        raise ValueError("retire and re-author a path eraser instead of editing it as graphite")


def unsupported_action_error(action: str) -> ValueError:
    if str(action).startswith("region."):
        return ValueError(
            f"unsupported replay action: {action}; region-fill authoring was retired after "
            "img2drawing 1.0.3 — replay this history with img2drawing==1.0.3"
        )
    return ValueError(f"unsupported replay action: {action}")


def _layer_action_from_record(item: CanvasAction) -> LayerAction:
    provenance = item.provenance
    fields = {"action_id", "observation_id", "source_observation", "reason"}
    if (not isinstance(provenance, dict) or set(provenance) != fields
            or item.tool_state is not None or item.part is not None or item.role is not None):
        raise ValueError("invalid typed layer history record")
    return LayerAction.from_dict({"schema": LAYER_ACTION_SCHEMA, "kind": item.action,
                                  "data": item.payload, **provenance})


def _reduce_layer_record(document, item, elements, seen_layer_ids):
    action = _layer_action_from_record(item)
    created = (action.data["layer_id"] if action.kind == "layer.enable" else
               action.data["layer"]["layer_id"] if action.kind == "layer.create" else None)
    if created is not None and created in seen_layer_ids:
        raise ValueError(f"layer identity was already used in this history: {created}")
    result = reduce_layer_action(document, action, elements)
    if created is not None:
        seen_layer_ids.add(created)
    return result


def _document_after_element(document, item: CanvasAction):
    """Validate ownership/locks before geometry mutates; return immutable next state."""
    kind, payload = item.action, item.payload
    # v1.5.0 layered splits appended the second fragment. Only replay an
    # insertion when the new action explicitly recorded its position.
    after_id = payload.get("layer_insert_after")
    if "layer_insert_after" in payload:
        metadata = (item.provenance or {}).get("metadata") or {}
        if (document is None or kind != "stroke.add" or not isinstance(after_id, str)
                or metadata.get("split_fragment") != "second"
                or metadata.get("geometry_edited_from") != after_id):
            raise ValueError("layer_insert_after requires a matching layered split source")
    if document is None:
        if "layer_id" in payload:
            raise ValueError("element layer routing requires an enabled layer document")
        return None
    if kind in {"stroke.add", "ink.add"}:
        if "layer_id" not in payload:
            raise ValueError("layered additions require an explicit recorded layer_id")
        sid = payload.get("element_id") if kind == "ink.add" else (payload.get("stroke") or {}).get("stroke_id")
        return document.add_element(sid, payload["layer_id"], after_id=after_id)
    if "layer_id" in payload:
        raise ValueError("element layer routing is only valid on additions")
    if kind == "stroke.replace":
        return document.replace_element(payload["stroke_id"], payload["stroke"]["stroke_id"])
    if kind in {"stroke.delete", "ink.delete"}:
        return document.remove_element(payload["element_id"] if kind == "ink.delete" else payload["stroke_id"])
    if kind in {"ink.replace", "stroke.segment_replace", "stroke.soft_lift", "stroke.segment_soft_lift"}:
        document.assert_element_editable(payload["element_id"] if kind == "ink.replace" else payload["stroke_id"])
    return document


class _LayerRun:
    """Buffer contiguous ordinary additions until a membership read.

    Both replay reducers already reject duplicate and retired identities on
    every add. Route and lock checks still happen before mutating an element.
    Only the immutable tuple copies and document revalidation are coalesced.
    """

    def __init__(self):
        self.base: LayerDocument | None = None
        self.pending: dict[str, list[str]] = {}

    def read(self):
        if self.pending:
            members = dict(self.base.members)
            for lid, additions in self.pending.items():
                members[lid] = (*members[lid], *additions)
            self.base = replace(self.base, members=members)
            self.pending.clear()
        return self.base

    def prepare(self, item):
        payload = item.payload
        if (self.base is not None and item.action in {"stroke.add", "ink.add"}
                and "layer_insert_after" not in payload):
            if "layer_id" not in payload:
                raise ValueError("layered additions require an explicit recorded layer_id")
            sid = (payload.get("element_id") if item.action == "ink.add"
                   else (payload.get("stroke") or {}).get("stroke_id"))
            return self.base._addition(sid, payload["layer_id"])
        return _document_after_element(self.read(), item)

    def commit(self, prepared):
        if isinstance(prepared, tuple):
            lid, sid = prepared
            self.pending.setdefault(lid, []).append(sid)
        else:
            self.base = prepared


def _mixed_path(stroke: Stroke) -> Stroke:
    # StrokeIR.add drops paths that clean down to a single point. Reject those
    # at decode time, before an indexed edit can advance past a broken record
    # or a bad redo action can enter a resumed session.
    points = stroke.points
    if (len(points) < 2 or any(len(p) != 2 or not all(map(math.isfinite, p)) for p in points)
            or all(p == points[0] for p in points)):
        raise ValueError("mixed graphite requires two distinct finite xy points")
    return stroke


class MixedReplayState:
    """Strict shared reducer for mixed random and forward replay.

    The legacy replay route is unchanged. All mixed elements share an identity
    space, including retired identities; neither medium can edit the other.
    """

    def __init__(self):
        self.order: list[str] = []
        self.state: dict[str, Stroke | InkElement] = {}
        self.seen: set[str] = set()
        self.action_ids: set[str] = set()
        self.count = 0
        self.layers = _LayerRun()
        self.seen_layer_ids: set[str] = set()

    @property
    def layer_document(self):
        return self.layers.read()

    def _add(self, sid, element):
        if not isinstance(sid, str) or not sid.strip() or sid in self.seen:
            raise ValueError(f"duplicate or invalid mixed element identity: {sid}")
        self.seen.add(sid)
        self.order.append(sid)
        self.state[sid] = element

    def _target(self, sid, cls):
        value = self.state.get(sid)
        if not isinstance(value, cls):
            raise ValueError(f"mixed action targets missing or wrong-media element: {sid}")
        return value

    def apply(self, item: CanvasAction, *, validate_recipe=False):
        if item.seq != self.count + 1:
            raise ValueError("mixed action seq must be contiguous and 1-based")
        aid = (item.provenance or {}).get("action_id")
        if aid is not None and (not isinstance(aid,str) or not aid.strip() or aid in self.action_ids):
            raise ValueError("invalid or duplicate mixed action identity")
        self._apply(item, validate_recipe=validate_recipe)
        if aid is not None:
            self.action_ids.add(aid)
        self.count += 1

    def _apply(self, item: CanvasAction, *, validate_recipe=False):
        kind, p = item.action, item.payload
        if kind in LAYER_ACTION_KINDS:
            self.layers.base = _reduce_layer_record(self.layer_document, item,
                (self.state[sid] for sid in self.order), self.seen_layer_ids)
            return
        next_document = self.layers.prepare(item)
        if kind in INK_ACTION_KINDS:
            provenance = item.provenance
            fields = {"action_id", "observation_id", "source_observation", "reason"}
            if (not isinstance(provenance, dict) or
                    set(provenance) not in (fields,fields|{"pen_definition"})
                    or not isinstance(p, dict) or set(p) != (
                        {"element_id", "element", "layer_id"}
                        if kind == "ink.add" and self.layers.base is not None else {"element_id", "element"})
                    or item.tool_state is not None):
                raise ValueError("invalid typed ink history record")
            ink = InkAction.from_dict({"schema": INK_ACTION_SCHEMA, "kind": kind,
                                       "element_id": p["element_id"], "element": p["element"], **provenance})
            if validate_recipe:
                ink.validate_pen_definition()
            sid, element = ink.element_id, ink.element
            if kind == "ink.delete":
                old = self._target(sid, InkElement)
                if (item.role, item.part) != (old.role, old.part):
                    raise ValueError("ink deletion semantic provenance mismatch")
                del self.state[sid]
                self.order.remove(sid)
            else:
                if (item.role, item.part) != (element.role, element.part):
                    raise ValueError("ink element semantic provenance mismatch")
                if kind == "ink.add":
                    self._add(sid, element)
                else:
                    self._target(sid, InkElement)
                    self.state[sid] = element
            self.layers.commit(next_document)
            return
        if kind == "stroke.add":
            stroke = _mixed_path(_stroke_from_dict(p["stroke"], item.tool_state))
            self._add(stroke.stroke_id, stroke)
        elif kind == "stroke.replace":
            old_sid = str(p["stroke_id"])
            _require_editable_graphite(self._target(old_sid, Stroke))
            stroke = _mixed_path(_stroke_from_dict(p["stroke"], item.tool_state))
            sid = stroke.stroke_id
            if not isinstance(sid, str) or not sid.strip():
                raise ValueError("invalid replacement stroke identity")
            if sid != old_sid:
                if sid in self.seen:
                    raise ValueError(f"duplicate replacement identity: {sid}")
                self.seen.add(sid)
                self.order[self.order.index(old_sid)] = sid
                del self.state[old_sid]
            self.state[sid] = stroke
        elif kind in {"stroke.segment_replace", "stroke.soft_lift", "stroke.segment_soft_lift"}:
            sid = str(p["stroke_id"])
            old = self._target(sid, Stroke)
            _require_editable_graphite(old)
            if kind == "stroke.segment_replace":
                self.state[sid] = _mixed_path(_replay_segment_replace(old, item))
            elif kind == "stroke.segment_soft_lift":
                self.state[sid] = _replay_segment_soft_lift(old, item)
            else:
                strength = float(p["strength"])
                if not 0.0 <= strength <= 1.0:
                    raise ValueError("invalid mixed graphite lift strength")
                stroke = deepcopy(old)
                stroke.opacity = max(0.0, min(1.0, stroke.opacity * (1.0 - strength)))
                self.state[sid] = stroke
        elif kind == "stroke.delete":
            sid = str(p["stroke_id"])
            self._target(sid, Stroke)
            del self.state[sid]
            self.order.remove(sid)
        elif kind != "snapshot":
            raise unsupported_action_error(kind)
        self.layers.commit(next_document)

    def snapshot(self, width, height, metadata, cursor, *, legacy_inline_pressure=False):
        ir = StrokeIR(width, height, metadata={**metadata, "history_cursor": cursor},
                      media_contract=MIXED_HISTORY_CONTRACT, layer_document=self.layer_document)
        if legacy_inline_pressure:
            setattr(ir, "_legacy_inline_pressure", True)
        for sid in self.order:
            element = self.state[sid]
            if isinstance(element, Stroke):
                ir.add(deepcopy(element))
            else:
                ir.ink_elements.append(element)
            ir.element_order.append(sid)
        ir.ordered_elements()
        if self.layer_document is not None:
            self.layer_document.validate_elements(ir.element_order)
        return ir


@dataclass
class _BatchIndex:
    """Derived lookups owned only by a locked, atomic sequence of mark edits."""

    used: set[str]
    strokes: dict[str, Stroke] | None = None
    document: LayerDocument | None = None
    replay: MixedReplayState | None = None


class CanvasHistory:
    """Replayable authoritative drawing history.

    C9 adds local segment edits as first-class replay actions while preserving all legacy
    add/replace/erase semantics and action hashes for sessions that do not use C9 actions.
    """

    def __init__(self, width: int, height: int, metadata: dict | None = None, *,
                 media_contract: str | None = None):
        if media_contract not in (None, MIXED_HISTORY_CONTRACT):
            raise ValueError("unsupported mixed history contract")
        self.media_contract = media_contract
        self.width = int(width)
        self.height = int(height)
        self.metadata = dict(metadata or {})
        self.actions: list[CanvasAction] = []
        self.cursor = 0
        self._next_id = 1
        # Transient loader evidence only. It is never persisted into history metadata.
        self._legacy_inline_pressure = False
        # A derived one-prefix cache, never persisted and never exposed as IR.
        self._mixed_cached = MixedReplayState() if media_contract is not None else None
        self._mixed_prefix: list[CanvasAction] = []
        self._batch = None

    @contextmanager
    def _index_mark_batch(self, actions):
        """Amortize lookups across a materialized, transaction-owned batch.

        No public mutable log is trusted across calls. Legacy layered candidates
        are validated as one complete prefix before the transaction can commit.
        Keep the original incremental validation for all other action types.
        """
        if len(actions) < 2 or any(getattr(a, "kind", None) not in {
                "draw_stroke", "erase_path", "replace_stroke", "delete_stroke",
                "ink.add", "ink.replace", "ink.delete"} for a in actions):
            yield
            return
        if self._batch is not None:
            raise RuntimeError("nested mark batches are unsupported")
        if self.media_contract == MIXED_HISTORY_CONTRACT:
            replay = self._mixed_replay_at(self.cursor)
            if replay is not self._mixed_cached:
                # Unsealed low-level records must be rechecked on every access.
                yield
                return
            batch = _BatchIndex(replay.seen, replay=replay)
        else:
            edits = any(a.kind in {"replace_stroke", "delete_stroke"} for a in actions)
            ir = self.state_at() if edits or self.has_layer_actions else None
            batch = _BatchIndex(self._seen_stroke_ids(),
                                {s.stroke_id: s for s in ir.strokes} if edits else None,
                                ir.layer_document if ir is not None else None)
        self._batch = batch
        try:
            yield
        finally:
            self._batch = None
        if batch.document is not None:
            self.state_at()  # Validate locks, identities and routing on the complete batch.

    def _seen_stroke_ids(self):
        return {str(item.payload["stroke"]["stroke_id"])
                for item in self.actions[:self.cursor]
                if item.action in {"stroke.add", "stroke.replace"}}

    @property
    def has_layer_actions(self) -> bool:
        """Cheap detection that also respects mutable legacy logs and undo cursors."""
        return any(a.action.startswith("layer.") for a in self.actions[:self.cursor])

    @property
    def layer_document(self):
        if self.media_contract == MIXED_HISTORY_CONTRACT:
            return self._mixed_replay_at(self.cursor).layer_document
        if not self.has_layer_actions:
            return None
        return self.state_at().layer_document

    def _addition_layer(self, layer_id, provenance=None):
        # Reading membership is necessary only for an anchored insertion.
        metadata = (provenance or {}).get("metadata") or {}
        if metadata.get("split_fragment") == "second":
            document = self.layer_document
        elif self.media_contract == MIXED_HISTORY_CONTRACT:
            document = self._mixed_replay_at(self.cursor).layers.base
        elif self._batch is not None:
            document = self._batch.document
        else:
            document = self.layer_document
        if document is None:
            if layer_id is not None:
                raise ValueError("element layer routing requires an enabled layer document")
            return None
        if layer_id is None:
            if metadata.get("split_fragment") == "second":
                layer_id = document.layer_for(metadata.get("geometry_edited_from"))
            else:
                layer_id = document.active_layer_id
        if document.node(layer_id).kind != "paint":
            raise ValueError("new elements require a paint layer")
        document.assert_editable(layer_id)
        return layer_id

    def _reset_mixed_cache(self):
        self._mixed_cached = MixedReplayState()
        self._mixed_prefix = []

    def _sealed_transaction_copy(self):
        """Cheap exact rollback snapshot for owned mixed actions only."""
        if self.media_contract != MIXED_HISTORY_CONTRACT or not all(
                type(a) is _MixedCanvasAction for a in self.actions):
            return None
        backup=CanvasHistory(self.width,self.height,deepcopy(self.metadata),
                             media_contract=self.media_contract)
        backup.actions=list(self.actions)
        backup.cursor=self.cursor
        backup._next_id=self._next_id
        backup._legacy_inline_pressure=self._legacy_inline_pressure
        return backup

    def _append(
        self,
        action: str,
        payload: dict[str, Any],
        *,
        stage: str = "unspecified",
        part: str | None = None,
        role: str | None = None,
        tool_state: dict[str, Any] | None = None,
        provenance: dict[str, Any] | None = None,
    ) -> CanvasAction:
        if self.media_contract == MIXED_HISTORY_CONTRACT:
            seq=self.cursor+1
            item=_MixedCanvasAction(seq,action,stage,payload,float(seq-1),part,role,
                                    tool_state,provenance)
            replay=self._mixed_replay_at(self.cursor)
            # Validate the new record before truncating the redo tail or changing
            # the authoritative log. Invalidate a possibly partial derived state
            # on failure; the log itself is still unchanged.
            try:
                replay.apply(item,validate_recipe=True)
            except Exception:
                self._reset_mixed_cache()
                raise
            if self.cursor < len(self.actions):
                self.actions=self.actions[:self.cursor]
            self.actions.append(item)
            self.cursor=len(self.actions)
            if replay is self._mixed_cached:
                self._mixed_prefix.append(item)
            return item

        seq = self.cursor + 1
        item = CanvasAction(
            seq,
            action,
            stage,
            deepcopy(payload),
            float(seq - 1),
            part,
            role,
            deepcopy(tool_state),
            deepcopy(provenance),
        )
        if self._batch is not None:
            index = self._batch
            if action in {"stroke.delete", "stroke.replace"} and index.strokes is not None:
                index.strokes.pop(payload["stroke_id"])
            if action in {"stroke.add", "stroke.replace"}:
                sid = payload["stroke"]["stroke_id"]
                index.used.add(str(sid))
                if index.strokes is not None:
                    stroke = _stroke_from_dict(payload["stroke"], tool_state).cleaned()
                    if len(stroke.points) >= 2:
                        index.strokes[sid] = stroke
        elif action.startswith("layer.") or self.has_layer_actions:
            # Legacy histories keep their original representation. Opted-in
            # mutations validate the complete candidate prefix before changing
            # the log or discarding an existing redo tail.
            candidate = CanvasHistory(self.width, self.height, deepcopy(self.metadata))
            candidate.actions = [*self.actions[:self.cursor], item]
            candidate.cursor = len(candidate.actions)
            candidate.state_at()
        if self.cursor < len(self.actions):
            self.actions = self.actions[: self.cursor]
        self.actions.append(item)
        self.cursor = len(self.actions)
        return item

    def _current_stroke(self, stroke_id: str) -> Stroke:
        if self.media_contract == MIXED_HISTORY_CONTRACT:
            current = self._mixed_replay_at(self.cursor).state.get(stroke_id)
            if isinstance(current, Stroke):
                stroke = deepcopy(current).cleaned()
                if len(stroke.points) >= 2:
                    return stroke
        elif self._batch is not None and self._batch.strokes is not None:
            if stroke_id in self._batch.strokes:
                return self._batch.strokes[stroke_id]
        else:
            for stroke in self.state_at().strokes:
                if stroke.stroke_id == stroke_id:
                    return stroke
        raise ValueError(f"missing stroke: {stroke_id}")

    @staticmethod
    def _advance_number(number: int, sid: str) -> int:
        # Explicit IDs can also look like generated hNNNN IDs. Bound integer
        # parsing to plausible action counts and treat longer names as labels.
        if (isinstance(sid, str) and sid.startswith("h") and 5 <= len(sid) <= 20
                and sid.isascii() and sid[1:].isdigit()):
            number = max(number, int(sid[1:]))
        return number + 1

    def _stroke_identity(self, requested: str | None, *, replacing: str | None = None) -> tuple[str, int]:
        """Choose an unused ID and advance the hint only after a successful append."""
        if self._batch is not None:
            used = self._batch.used
        elif self.media_contract == MIXED_HISTORY_CONTRACT:
            used = self._mixed_replay_at(self.cursor).seen
        else:
            used = self._seen_stroke_ids()
        number = self._next_id
        if requested:
            if requested != replacing and requested in used:
                prefix = "replacement " if replacing is not None else ""
                raise ValueError(f"{prefix}stroke_id already exists: {requested}")
            return requested, self._advance_number(number, requested)
        # Explicit IDs, retired strokes, and ink share the same namespace.
        while f"h{number:04d}" in used:
            number += 1
        return f"h{number:04d}", number + 1

    def _mixed_replay_at(self, limit: int, *, validate_recipes=False) -> MixedReplayState:
        if self._batch is not None and self._batch.replay is not None:
            if self._batch.replay.count == limit:
                return self._batch.replay
        # Cache only owned immutable records. A low-level caller may replace or
        # reorder the public action list; identity comparison detects that even
        # when length/cursor stay the same. Unsealed records are never trusted.
        if limit < len(self._mixed_prefix) or self._mixed_cached is None or not all(
                a is b for a,b in zip(self.actions,self._mixed_prefix)):
            self._reset_mixed_cache()
        start=len(self._mixed_prefix)
        suffix=self.actions[start:limit]
        if not all(type(a) is _MixedCanvasAction for a in suffix):
            self._reset_mixed_cache()
            replay=MixedReplayState()
            for item in self.actions[:limit]:
                replay.apply(item,validate_recipe=True)
            return replay
        replay=self._mixed_cached
        try:
            for item in suffix:
                # Newly decoded records, including loaded redo tails, are
                # validated exactly once. No geometry check is skipped for
                # mutable/untrusted input.
                replay.apply(item,validate_recipe=True)
                self._mixed_prefix.append(item)
        except Exception:
            self._reset_mixed_cache()
            raise
        return replay

    def apply_layer_action(self, action: LayerAction) -> str:
        if not isinstance(action, LayerAction):
            raise ValueError("typed LayerAction required")
        if any((a.provenance or {}).get("action_id") == action.action_id
               for a in self.actions[:self.cursor]):
            raise ValueError("duplicate layer action identity")
        self._append(action.kind, action.payload(), provenance=action.provenance())
        return (action.data["layer"]["layer_id"] if action.kind == "layer.create"
                else action.data["layer_id"])

    def apply_ink_action(self, action: InkAction, *, layer_id: str | None = None) -> str:
        if self.media_contract != MIXED_HISTORY_CONTRACT:
            raise ValueError("ink actions require an explicit mixed history contract")
        if not isinstance(action, InkAction):
            raise ValueError("typed InkAction required")
        replay = self._mixed_replay_at(self.cursor)
        if action.action_id in replay.action_ids:
            raise ValueError("duplicate ink action identity")
        element = action.element
        if layer_id is not None and action.kind != "ink.add":
            raise ValueError("element layer routing is only valid on additions")
        selected_layer = self._addition_layer(layer_id) if action.kind == "ink.add" else None
        if action.kind == "ink.delete":
            element = replay._target(action.element_id, InkElement)
        payload = action.payload()
        if selected_layer is not None:
            payload["layer_id"] = selected_layer
        record = CanvasAction(self.cursor + 1, action.kind, "unspecified", payload,
                              float(self.cursor), element.part, element.role,
                              provenance=action.provenance())
        self._append(action.kind, record.payload, stage=record.stage, part=record.part,
                     role=record.role, provenance=record.provenance)
        return action.element_id

    def add_stroke(self, stroke: Stroke, *, stroke_id: str | None = None,
                   provenance: dict[str, Any] | None = None, layer_id: str | None = None) -> str:
        s = deepcopy(stroke).cleaned()
        sid, next_id = self._stroke_identity(stroke_id or s.stroke_id)
        s.stroke_id = sid
        selected_layer = self._addition_layer(layer_id, provenance)
        payload = {"stroke": _persisted_stroke(s)}
        if selected_layer is not None:
            payload["layer_id"] = selected_layer
            metadata = (provenance or {}).get("metadata") or {}
            if metadata.get("split_fragment") == "second":
                payload["layer_insert_after"] = metadata.get("geometry_edited_from")
        self._append(
            "stroke.add",
            payload,
            stage=s.stage or "unspecified",
            part=s.part,
            role=s.role,
            tool_state=deepcopy(s.tool_state),
            provenance=provenance,
        )
        self._next_id = next_id
        return sid

    def replace_stroke(
        self,
        stroke_id: str,
        replacement: Stroke,
        *,
        new_stroke_id: str | None = None,
        provenance: dict[str, Any] | None = None,
    ) -> str:
        _require_editable_graphite(self._current_stroke(stroke_id))
        s = deepcopy(replacement).cleaned()
        sid, next_id = self._stroke_identity(new_stroke_id or s.stroke_id, replacing=stroke_id)
        s.stroke_id = sid
        self._append(
            "stroke.replace",
            {"stroke_id": stroke_id, "stroke": _persisted_stroke(s)},
            stage=s.stage or "unspecified",
            part=s.part,
            role=s.role,
            tool_state=deepcopy(s.tool_state),
            provenance=provenance,
        )
        self._next_id = next_id
        return sid

    def replace_segment(
        self,
        stroke_id: str,
        start_index: int,
        end_index: int,
        points: Sequence[tuple[float, float]],
        *,
        pressure: Sequence[float] | None = None,
        lock_boundaries: bool = True,
        stage: str | None = None,
        provenance: dict[str, Any] | None = None,
    ) -> str:
        current = self._current_stroke(stroke_id)
        _require_editable_graphite(current)
        start, end = _segment_bounds(current, start_index, end_index)
        replacement = [(float(x), float(y)) for x, y in points]
        if len(replacement) < 2:
            raise ValueError("segment replacement requires at least two points")
        replacement_pressure = None if pressure is None else [float(v) for v in pressure]
        if replacement_pressure is not None and len(replacement_pressure) != len(replacement):
            raise ValueError("segment replacement pressure count must match replacement points")
        if current.pressure is None and replacement_pressure is not None:
            raise ValueError("cannot introduce local pressure into a pressure-less stroke")
        payload = {
            "stroke_id": str(stroke_id),
            "start_index": start,
            "end_index": end,
            "points": replacement,
            "pressure": replacement_pressure,
            "lock_boundaries": bool(lock_boundaries),
        }
        # Apply once before recording so invalid splices fail without mutating history.
        probe = CanvasAction(0, "stroke.segment_replace", stage or current.stage or "unspecified", payload, provenance=provenance)
        spliced = _replay_segment_replace(current, probe)
        if self.media_contract == MIXED_HISTORY_CONTRACT:
            from ..render.mixed import validate_mixed_stroke
            validate_mixed_stroke(spliced)
        self._append(
            "stroke.segment_replace",
            payload,
            stage=stage or current.stage or "unspecified",
            part=current.part,
            role=current.role,
            tool_state=deepcopy(current.tool_state),
            provenance=provenance,
        )
        return str(stroke_id)

    def soft_lift(self, stroke_id: str, eraser: ToolState, *, strength: float | None = None,
                  stage: str = "A2_eraser_history", provenance: dict[str, Any] | None = None) -> None:
        if eraser.mode != "erase":
            raise ValueError("soft_lift requires an erase-mode tool")
        _require_editable_graphite(self._current_stroke(stroke_id))
        k = eraser.erase_strength if strength is None else float(strength)
        if not 0.0 <= k <= 1.0:
            raise ValueError("erase strength must be in [0,1]")
        ts = eraser.to_dict()
        self._append(
            "stroke.soft_lift",
            {"stroke_id": stroke_id, "strength": k, "tool_state": ts},
            stage=stage,
            tool_state=ts,
            provenance=provenance,
        )

    def soft_lift_segment(
        self,
        stroke_id: str,
        start_index: int,
        end_index: int,
        eraser: ToolState,
        *,
        strength: float | None = None,
        feather_points: int = 1,
        stage: str = "local_edit",
        provenance: dict[str, Any] | None = None,
    ) -> str:
        if eraser.mode != "erase":
            raise ValueError("soft_lift_segment requires an erase-mode tool")
        current = self._current_stroke(stroke_id)
        _require_editable_graphite(current)
        start, end = _segment_bounds(current, start_index, end_index)
        if current.pressure is None or len(current.pressure) != len(current.points):
            raise ValueError("segment soft lift requires explicit point-aligned pressure")
        k = eraser.erase_strength if strength is None else float(strength)
        if not 0.0 <= k <= 1.0:
            raise ValueError("erase strength must be in [0,1]")
        feather = int(feather_points)
        if feather < 0:
            raise ValueError("feather_points must be >= 0")
        ts = eraser.to_dict()
        payload = {
            "stroke_id": str(stroke_id),
            "start_index": start,
            "end_index": end,
            "strength": k,
            "feather_points": feather,
            "tool_state": ts,
        }
        probe = CanvasAction(0, "stroke.segment_soft_lift", stage, payload, provenance=provenance)
        _replay_segment_soft_lift(current, probe)
        self._append(
            "stroke.segment_soft_lift",
            payload,
            stage=stage,
            part=current.part,
            role=current.role,
            tool_state=ts,
            provenance=provenance,
        )
        return str(stroke_id)

    def hard_delete(self, stroke_id: str, eraser: ToolState, *, stage: str = "A2_eraser_history",
                    provenance: dict[str, Any] | None = None) -> None:
        if eraser.mode != "erase":
            raise ValueError("hard_delete requires an erase-mode tool")
        self._current_stroke(stroke_id)
        ts = eraser.to_dict()
        self._append(
            "stroke.delete",
            {"stroke_id": stroke_id, "tool_state": ts},
            stage=stage,
            tool_state=ts,
            provenance=provenance,
        )

    def marker(self, label: str, *, stage: str = "A3_replay", provenance: dict[str, Any] | None = None) -> None:
        self._append("snapshot", {"label": str(label)}, stage=stage, provenance=provenance)

    def undo(self, steps: int = 1) -> None:
        self.cursor = max(0, self.cursor - max(1, int(steps)))

    def redo(self, steps: int = 1) -> None:
        self.cursor = min(len(self.actions), self.cursor + max(1, int(steps)))

    def state_at(self, cursor: int | None = None) -> StrokeIR:
        limit = self.cursor if cursor is None else max(0, min(int(cursor), len(self.actions)))
        if self.media_contract == MIXED_HISTORY_CONTRACT:
            return self._mixed_replay_at(limit).snapshot(
                self.width, self.height, self.metadata, limit,
                legacy_inline_pressure=self._legacy_inline_pressure)
        order: list[str] = []
        state: dict[str, Stroke] = {}
        layers = _LayerRun()
        seen_layer_ids: set[str] = set()
        prefix = self.actions[:limit]
        layered_prefix = any(item.action.startswith("layer.") for item in prefix)
        seen_stroke_ids: set[str] = set()
        seen_action_ids: set[str] = set()
        for item in prefix:
            p = item.payload
            if layered_prefix:
                aid = (item.provenance or {}).get("action_id")
                if aid is not None:
                    if not isinstance(aid, str) or not aid.strip() or aid in seen_action_ids:
                        raise ValueError("invalid or duplicate layered action identity")
                    seen_action_ids.add(aid)
            if item.action in LAYER_ACTION_KINDS:
                layers.base = _reduce_layer_record(layers.read(), item,
                    (state[sid] for sid in order if sid in state), seen_layer_ids)
                continue
            next_document = layers.prepare(item)
            if item.action == "stroke.add":
                s = _stroke_from_dict(p["stroke"], item.tool_state)
                sid = s.stroke_id
                if sid is None:
                    raise ValueError("history stroke.add missing stroke_id")
                if layered_prefix:
                    if sid in seen_stroke_ids:
                        raise ValueError(f"duplicate layered stroke identity: {sid}")
                    seen_stroke_ids.add(sid)
                if sid not in state:
                    order.append(sid)
                state[sid] = s
            elif item.action == "stroke.replace":
                old_sid = p["stroke_id"]
                s = _stroke_from_dict(p["stroke"], item.tool_state)
                sid = s.stroke_id
                if sid is None:
                    raise ValueError("history stroke.replace missing replacement stroke_id")
                if layered_prefix:
                    if old_sid not in state:
                        raise ValueError(f"layered replacement targets missing stroke: {old_sid}")
                    if sid != old_sid and sid in seen_stroke_ids:
                        raise ValueError(f"duplicate layered replacement identity: {sid}")
                    seen_stroke_ids.add(sid)
                if sid != old_sid or old_sid not in state:
                    state.pop(old_sid, None)
                    if sid not in state:
                        try:
                            idx = order.index(old_sid)
                            order[idx] = sid
                        except ValueError:
                            order.append(sid)
                state[sid] = s
            elif item.action == "stroke.segment_replace":
                sid = str(p["stroke_id"])
                if sid in state:
                    state[sid] = _replay_segment_replace(state[sid], item)
            elif item.action == "stroke.soft_lift":
                sid = p["stroke_id"]
                if sid in state:
                    s = deepcopy(state[sid])
                    s.opacity = max(0.0, min(1.0, s.opacity * (1.0 - float(p["strength"]))))
                    state[sid] = s
            elif item.action == "stroke.segment_soft_lift":
                sid = str(p["stroke_id"])
                if sid in state:
                    state[sid] = _replay_segment_soft_lift(state[sid], item)
            elif item.action == "stroke.delete":
                state.pop(p["stroke_id"], None)
            elif item.action == "snapshot":
                pass
            else:
                raise unsupported_action_error(item.action)
            layers.commit(next_document)
        document = layers.read()
        ir = StrokeIR(self.width, self.height, metadata={**self.metadata, "history_cursor": limit},
                      layer_document=document)
        if self._legacy_inline_pressure:
            # Inspection hashing uses this transient signal only to reproduce a genuine
            # pre-compaction digest. It is intentionally absent from ``ir.to_dict()``.
            setattr(ir, "_legacy_inline_pressure", True)
        for sid in order:
            if sid in state:
                ir.add(deepcopy(state[sid]))
        if document is not None:
            document.validate_elements(s.stroke_id for s in ir.strokes)
        return ir

    def to_dict(self) -> dict[str, Any]:
        result = {
            "width": self.width,
            "height": self.height,
            "metadata": deepcopy(self.metadata),
            "cursor": self.cursor,
            "actions": [a.to_dict() for a in self.actions],
        }
        if self.media_contract is not None:
            result["media_contract"] = self.media_contract
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CanvasHistory":
        h = cls(data["width"], data["height"], data.get("metadata"),
                media_contract=data.get("media_contract"))
        actions = []
        legacy_inline_pressure = False
        for raw in data.get("actions", []):
            payload = deepcopy(raw.get("payload", {}))
            stage = raw.get("stage") or "unspecified"
            stroke_payload = payload.get("stroke")
            if isinstance(stroke_payload, dict):
                if stroke_payload.get("pressure") is not None and stroke_payload.get("tool_state") is not None:
                    # Pre-B07-R1 sessions persisted both derived pressure and tool state
                    # inline. Keep this only as transient compatibility evidence.
                    legacy_inline_pressure = True
            record_cls=_MixedCanvasAction if h.media_contract is not None else CanvasAction
            actions.append(
                record_cls(
                    seq=int(raw["seq"]),
                    action=str(raw["action"]),
                    stage=stage,
                    payload=payload,
                    logical_time=float(raw.get("logical_time", int(raw["seq"]) - 1)),
                    part=raw.get("part"),
                    role=raw.get("role"),
                    tool_state=deepcopy(raw.get("tool_state")),
                    provenance=deepcopy(raw.get("provenance")),
                )
            )
        for i, a in enumerate(actions, 1):
            if a.seq != i:
                raise ValueError("action seq must be contiguous and 1-based")
        h.actions = actions
        h.cursor = max(0, min(int(data.get("cursor", len(actions))), len(actions)))
        h._legacy_inline_pressure = legacy_inline_pressure
        # A branch may retain h0001 and h0004 while dropping h0002 and
        # h0003. The action count alone cannot recover the next free number.
        for a in actions:
            if a.action in {"stroke.add", "stroke.replace"}:
                sid = a.payload.get("stroke", {}).get("stroke_id")
                if sid:
                    h._next_id = h._advance_number(h._next_id, sid)
        if h.media_contract is None:
            if any(a.action.startswith("ink.") for a in actions):
                raise ValueError("ink actions require an explicit mixed history contract")
            if any(a.action.startswith("layer.") for a in actions):
                raw_cursor = data.get("cursor", len(actions))
                if type(raw_cursor) is not int or not 0 <= raw_cursor <= len(actions):
                    raise ValueError("invalid layered history cursor")
                # Validate the redo tail too; a later locked or invalid document
                # mutation must not enter an otherwise valid resumed session.
                h.state_at(len(actions))
        else:
            raw_cursor = data.get("cursor", len(actions))
            if type(raw_cursor) is not int or not 0 <= raw_cursor <= len(actions):
                raise ValueError("invalid mixed history cursor")
            # Validate even the redo tail, not just the active snapshot.
            h._mixed_replay_at(len(actions),validate_recipes=True)
            action_ids = [(a.provenance or {}).get("action_id") for a in actions]
            named = [v for v in action_ids if v is not None]
            if any(not isinstance(v, str) or not v.strip() for v in named) or len(named) != len(set(named)):
                raise ValueError("invalid or duplicate mixed action identity")
        return h

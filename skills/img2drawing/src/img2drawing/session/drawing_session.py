"""``DrawingSession``: the single stage-free orchestration surface for drawing work.

The session owns metadata and persistence, while ``AgentDrawingSession`` and
``CanvasHistory`` remain the single authoritative drawing implementation. The
compatibility stage below is intentionally opaque: it exists only because the
history representation still has a stage field. Public methods never expose or
branch on it.

Persisted identifiers that still read ``vnext`` (checkpoint/record schemas, the
compatibility stage, ``vnext-unobserved``, generated action ids) are data, not module
names: checkpoint and record digests are computed over them, so they stay stable for
sessions written by earlier releases.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import threading
import time
import uuid
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from PIL import Image

from ..core.action import AgentDrawingSession, DrawingAction, _resolve_tool, _stroke_from_action
from ..core.material import InkAction, InkElement, MIXED_HISTORY_CONTRACT
from ..core.layers import LayerAction, LayerDocument, LayerNode
from ..core.digest import sha256_file, sha256_obj
from ..core.ir import Stroke, StrokeIR
from ..core.tools import TOOLSET_ID
from ..inspection import InspectionSheet, Registration, drawing_state_hash
from ..render import UnsupportedRendererError, canonical_identity, default_grade_name, render
from ..render.artifact import RenderArtifact, render_history_at
from ..render.contract import CONTACT_WIDTH_CONTRACT, OPACITY_NORMALIZED_CONTRACT, PRESSURE_LIFT_CONTRACT, MIXED_MEDIA_CONTRACT, STYLED_INK_CONTRACT, SCREENTONE_CONTRACT
from ..core.contact_width import profile_from_metadata
from ..render.profile import SEED_DOMAIN, RenderProfile
from ..timelapse import ReplayExport, export_timelapse
from .correction import CorrectionRecord, ResidualRecord
from .completion import FinishRecord
from .evidence import (
    EvidencePolicy,
    EvidenceReadRecord,
    EvidenceTelemetry,
)
from .editing import (
    AuthoredElement,
    AuthoringSummary,
    authored_elements as _derived_authored_elements,
    filter_elements as _filter_authored_elements,
    resolve_current_element as _resolve_current_element,
)
from .intent import DrawingIntent, IntentChangeRecord, ModeGuide, resolve_mode_guide
from .reference import (
    ReferenceAuthority,
    ReferenceUnavailableError,
)


SESSION_SCHEMA = "img2drawing.vnext.session.v2"
# Checkpoints written before RenderProfile existed carry this renderer header. They resume,
# but cannot render until migrate_render_profile() explicitly binds the current renderer.
_PROFILELESS_RENDERER_ID = "pillow-pencil-contact-v9"
_MISSING_PROFILE = (
    "checkpoint has no RenderProfile; call migrate_render_profile() to bind the current renderer "
    "(exact replay of pre-RenderProfile sessions requires img2drawing==1.0.3)"
)
_COMPAT_STAGE = "__vnext_compat__"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _portable(value: Any) -> Any:
    """Convert values used by the session boundary to JSON-native data.

    Path values are reduced to names. Checkpoint payloads therefore carry
    identity and portable references, never machine-local display paths.
    """

    if isinstance(value, Path):
        return value.name
    if hasattr(value, "to_dict"):
        return _portable(value.to_dict())
    if isinstance(value, Mapping):
        return {str(key): _portable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_portable(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"value is not JSON portable: {type(value).__name__}")


def _action_id(history: Any, requested: str | None, used_ids=()) -> str:
    if requested is not None:
        result = str(requested).strip()
        if not result:
            raise ValueError("action_id must be non-empty")
        return result
    number = len(history.actions) + 1
    while f"vnext-{number:06d}" in used_ids:
        number += 1
    return f"vnext-{number:06d}"


def _batch_action_ids(agent, pending):
    """Walk generated names once, reserving only actions already authored.

    Starting at the retained log length preserves numbering across an undo
    branch. Explicit IDs in the batch are normalized by the action builder.
    """
    number = len(agent.history.actions) + 1
    used = set()
    checked = 0
    while True:
        while checked < len(pending):
            used.add(pending[checked].action_id)
            checked += 1
        number = max(number, len(agent.history.actions) + 1)
        while (f"vnext-{number:06d}" in used
               or f"vnext-{number:06d}" in agent.executed_action_ids):
            number += 1
        yield f"vnext-{number:06d}"
        number += 1


def _tool_payload(tool: str | Mapping[str, Any], grade: str | None, overrides: Mapping[str, Any] | None) -> dict[str, Any]:
    """Merge per-call modifiers onto a resolved tool rather than discarding its material."""
    if isinstance(tool, Mapping):
        payload = deepcopy(dict(tool))
        if not payload.get("preset"):
            raise ValueError("tool mapping requires a preset")
        if grade is not None:
            payload["grade"] = str(grade)
        elif "grade" not in payload:
            payload["grade"] = default_grade_name()
        if overrides is not None:
            inherited = payload.get("overrides") or {}
            if not isinstance(inherited, Mapping):
                raise ValueError("tool mapping overrides must be a mapping")
            payload["overrides"] = {**deepcopy(dict(inherited)), **deepcopy(dict(overrides))}
        return payload
    payload = {"preset": str(tool), "grade": default_grade_name() if grade is None else str(grade)}
    if overrides:
        payload["overrides"] = deepcopy(dict(overrides))
    return payload


def _reconcile_markmaking_provenance(
    metadata: Mapping[str, Any] | None,
    tool_payload: dict[str, Any],
    role: str,
) -> dict[str, Any] | None:
    """Store the executed material, not a resolver snapshot superseded by call modifiers.

    This only updates the known public markmaking schema. Other user metadata stays
    untouched, and a mismatched preset/role fails before a history mutation.
    """
    if metadata is None:
        return None
    outer = deepcopy(dict(metadata))
    mark = outer.get("markmaking")
    if not isinstance(mark, Mapping) or mark.get("schema") != "img2drawing.vnext.markmaking.v1":
        return outer
    mark = deepcopy(dict(mark))
    if mark.get("runtime_tool") != tool_payload.get("preset"):
        raise ValueError("markmaking provenance runtime_tool differs from executed preset")
    if mark.get("semantic_role") != str(role):
        raise ValueError("markmaking provenance semantic_role differs from executed role")
    # The core's own resolver validates per-call overrides and is also used
    # by the replay path. Do not duplicate its ToolState arithmetic.
    resolved, pencil_grade = _resolve_tool(tool_payload)
    if pencil_grade is None:
        raise ValueError("markmaking provenance requires a pencil grade")
    mark["grade"] = pencil_grade
    mark["tool_overrides"] = deepcopy(dict(tool_payload.get("overrides") or {}))
    mark["resolved_tool_state"] = {**resolved.to_dict(), "pencil_grade": pencil_grade}
    mark.pop("digest", None)
    mark["digest"] = sha256_obj(mark)
    outer["markmaking"] = mark
    return outer


class DrawingSession:
    """One drawing: authored history plus the evidence and provenance around it.

    ``CanvasHistory`` is authoritative. The public facade exposes only drawing
    capabilities and portable lifecycle state; it has no current stage, stage
    registry, review manifest, or stage transition.
    """

    def __init__(
        self,
        *,
        session_id: str,
        subject: Path | None,
        output_dir: Path,
        agent_session: AgentDrawingSession,
        metadata: dict[str, Any] | None = None,
        observations: list[dict[str, Any]] | None = None,
        inspection_history: list[dict[str, Any]] | None = None,
        residuals: list[dict[str, Any]] | None = None,
        corrections: list[dict[str, Any]] | None = None,
        finish_record: FinishRecord | Mapping[str, Any] | None = None,
        legacy_finish_metadata: Mapping[str, Any] | None = None,
        checkpoint_path: Path | None = None,
        subject_sha256: str | None = None,
        evidence_telemetry: EvidenceTelemetry | Mapping[str, Any] | None = None,
        intent: DrawingIntent | Mapping[str, Any] | None = None,
        intent_history: Sequence[IntentChangeRecord | Mapping[str, Any]] = (),
        render_profile: RenderProfile | Mapping[str, Any] | None = None,
        reference_authority: ReferenceAuthority | Mapping[str, Any] | None = None,
    ):
        self.session_id = str(session_id)
        if not self.session_id.strip():
            raise ValueError("session_id must be non-empty")
        self.subject = None if subject is None else Path(subject)
        self.output_dir = Path(output_dir)
        self._agent = agent_session
        self.metadata = deepcopy(metadata or {})
        self._observations = deepcopy(observations or [])
        self._inspection_history = deepcopy(inspection_history or [])
        self._residuals = deepcopy(residuals or [])
        self._corrections = deepcopy(corrections or [])
        self._finish_record = (
            None
            if finish_record is None
            else finish_record
            if isinstance(finish_record, FinishRecord)
            else FinishRecord.from_dict(finish_record)
        )
        self._legacy_finish_metadata = (
            None if legacy_finish_metadata is None else deepcopy(dict(legacy_finish_metadata))
        )
        self._evidence_telemetry = (
            evidence_telemetry
            if isinstance(evidence_telemetry, EvidenceTelemetry)
            else EvidenceTelemetry.from_dict(evidence_telemetry)
        )
        self._intent = None if intent is None else _coerce_intent(intent)
        self._intent_history = [
            record if isinstance(record, IntentChangeRecord) else IntentChangeRecord.from_dict(record)
            for record in intent_history
        ]
        self._render_profile = (
            None
            if render_profile is None
            else render_profile
            if isinstance(render_profile, RenderProfile)
            else RenderProfile.from_dict(render_profile)
        )
        if self._render_profile is not None:
            self._render_profile.validate_history(self._agent.history)
            if self._render_profile.is_mixed_media:
                from ..render.ink import validate_ink_work
                factor = self._render_profile.supersample * self._render_profile.output_scale
                size = (self._agent.width * factor, self._agent.height * factor)
                for item in self._agent.history.actions:
                    if item.action in {"ink.add", "ink.replace"}:
                        element = InkElement.from_dict(item.payload["element"])
                        self._render_profile.validate_ink_mark(element.mark)
                        validate_ink_work(element.mark, factor=factor, hi_size=size)
        elif self._agent.history.media_contract is not None:
            raise ValueError("mixed history requires a persisted mixed-media RenderProfile")
        self._lock = threading.RLock()
        actual_subject_sha256 = (
            None
            if self.subject is None
            else subject_sha256 or sha256_file(self.subject)
        )
        self._reference_authority = (
            ReferenceAuthority.observed(actual_subject_sha256)
            if reference_authority is None and actual_subject_sha256 is not None
            else _coerce_reference_authority(reference_authority)
        )
        _validate_reference_context(
            self._reference_authority,
            subject=self.subject,
            subject_sha256=actual_subject_sha256,
            intent=self._intent,
        )
        self._subject_sha256 = actual_subject_sha256
        self._checkpoint_path = checkpoint_path or self.output_dir / "session.checkpoint.json"

    @classmethod
    def create(
        cls,
        *,
        subject: str | Path | None = None,
        canvas: Sequence[int] | None = None,
        output_dir: str | Path,
        session_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        intent: DrawingIntent | Mapping[str, Any] | None = None,
        render_profile: RenderProfile | Mapping[str, Any] | None = None,
        reference_authority: ReferenceAuthority | Mapping[str, Any] | None = None,
    ) -> "DrawingSession":
        subject_path = None if subject is None else Path(subject)
        selected_intent = None if intent is None else _coerce_intent(intent)
        if subject_path is not None:
            if not subject_path.is_file():
                raise FileNotFoundError(subject_path)
            with Image.open(subject_path) as image:
                subject_size = image.size
        else:
            subject_size = None
        if canvas is None:
            if subject_size is None:
                raise ValueError("subjectless session creation requires canvas=(width, height)")
            width, height = subject_size
        else:
            if len(canvas) != 2:
                raise ValueError("canvas requires width and height")
            width, height = int(canvas[0]), int(canvas[1])
        if width <= 0 or height <= 0:
            raise ValueError("canvas dimensions must be positive")
        subject_digest = None if subject_path is None else sha256_file(subject_path)
        selected_authority = (
            ReferenceAuthority.observed(subject_digest)
            if reference_authority is None and subject_digest is not None
            else _coerce_reference_authority(reference_authority)
        )
        _validate_reference_context(
            selected_authority,
            subject=subject_path,
            subject_sha256=subject_digest,
            intent=selected_intent,
        )
        output = Path(output_dir)
        selected_profile = (
            RenderProfile.canonical(width, height)
            if render_profile is None
            else render_profile
            if isinstance(render_profile, RenderProfile)
            else RenderProfile.from_dict(render_profile)
        )
        selected_profile.validate_canvas(width, height)
        session = cls(
            session_id=session_id or f"session-{uuid.uuid4().hex[:12]}",
            subject=subject_path,
            output_dir=output,
            agent_session=AgentDrawingSession(width, height, metadata={"vnext": True},
                media_contract=MIXED_HISTORY_CONTRACT if selected_profile.is_mixed_media else None),
            metadata=deepcopy(dict(metadata or {})),
            intent=selected_intent,
            render_profile=selected_profile,
            reference_authority=selected_authority,
            subject_sha256=subject_digest,
        )
        if session._intent is not None:
            session._intent_history.append(
                IntentChangeRecord(
                    event_id="intent-000001",
                    intent=session._intent,
                    previous_intent_digest=None,
                    reason="initial intent selection",
                    history_cursor=session.history_cursor,
                )
            )
        session._write_checkpoint(session._checkpoint_path)
        return session

    @classmethod
    def resume(
        cls,
        checkpoint: str | Path,
        *,
        subject: str | Path | None = None,
        output_dir: str | Path | None = None,
        reference_authority: ReferenceAuthority | Mapping[str, Any] | None = None,
    ) -> "DrawingSession":
        checkpoint_path = Path(checkpoint)
        payload = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if payload.get("schema") != SESSION_SCHEMA:
            raise ValueError(f"unsupported session checkpoint schema: {payload.get('schema')!r}")
        renderer = payload.get("renderer") or {}
        raw_render_profile = payload.get("render_profile")
        render_profile = (
            None if raw_render_profile is None else RenderProfile.from_dict(raw_render_profile)
        )
        if render_profile is None:
            if renderer.get("id") != _PROFILELESS_RENDERER_ID:
                raise ValueError("checkpoint renderer header does not match a supported renderer")
        else:
            try:
                header_identity = canonical_identity(renderer.get("id", ""), renderer.get("version", ""))
            except UnsupportedRendererError as exc:
                raise ValueError("checkpoint renderer header does not match RenderProfile") from exc
            if (
                header_identity != (render_profile.renderer_id, render_profile.renderer_version)
                or renderer.get("seed_domain") != render_profile.seed_domain
            ):
                raise ValueError("checkpoint renderer header does not match RenderProfile")
        toolset = payload.get("toolset") or {}
        if toolset.get("id") != TOOLSET_ID or str(toolset.get("version")) != "1":
            raise ValueError("checkpoint toolset identity/version mismatch")

        subject_record = payload.get("subject")
        if subject_record is None:
            if subject is not None:
                raise ValueError("subjectless checkpoint cannot accept a supplied subject")
            subject_path = None
            actual_subject_hash = None
        else:
            if not isinstance(subject_record, Mapping):
                raise ValueError("checkpoint subject must be an object or null")
            subject_path = (
                Path(subject)
                if subject is not None
                else checkpoint_path.parent / str(subject_record.get("name", ""))
            )
            if not subject_path.is_file():
                raise FileNotFoundError(subject_path)
            actual_subject_hash = sha256_file(subject_path)
            if actual_subject_hash != str(subject_record.get("sha256", "")).lower():
                raise ValueError("checkpoint subject sha256 does not match supplied subject")

        canvas = payload.get("canvas") or {}
        agent_payload = {
            "schema": "img2drawing.agent_drawing_session.v1",
            "history": payload["history"],  # Detached by AgentDrawingSession.from_dict.
            "executed_action_ids": list(payload.get("executed_action_ids", ())),
        }
        agent = AgentDrawingSession.from_dict(agent_payload)
        if agent.width != int(canvas.get("width", -1)) or agent.height != int(canvas.get("height", -1)):
            raise ValueError("checkpoint canvas dimensions do not match history")
        if render_profile is not None:
            render_profile.validate_history(agent.history)
        elif agent.history.media_contract is not None:
            raise ValueError("mixed history requires a persisted mixed-media RenderProfile")
        expected = payload.get("digests") or {}
        state = cls._stage_free_projection(agent.current_ir())
        if expected.get("drawing_state_hash") != drawing_state_hash(state):
            raise ValueError("checkpoint drawing state digest mismatch")
        if expected.get("action_log_sha256") != sha256_obj([a.to_dict() for a in agent.history.actions]):
            raise ValueError("checkpoint action log digest mismatch")

        observations = deepcopy(payload.get("observations") or [])
        cls._validate_observation_records(observations)
        observation_ids = {record["observation_id"] for record in observations}
        for action in agent.history.actions:
            provenance = action.provenance or {}
            observation_id = provenance.get("observation_id")
            if observation_id and observation_id != "vnext-unobserved" and observation_id not in observation_ids:
                raise ValueError(f"checkpoint references unknown observation_id: {observation_id}")
        inspection_history = deepcopy(payload.get("inspection_history") or [])
        cls._validate_inspection_history(inspection_history, len(agent.history.actions))
        evidence_telemetry = EvidenceTelemetry.from_dict(payload.get("evidence_telemetry"))
        residuals = deepcopy(payload.get("residuals") or [])
        cls._validate_residual_records(residuals, observations, inspection_history)
        corrections = deepcopy(payload.get("corrections") or [])
        cls._validate_correction_records(
            corrections,
            residuals,
            observations,
            inspection_history,
            agent.history.actions,
        )
        intent = None if payload.get("intent") is None else DrawingIntent.from_dict(payload["intent"])
        raw_authority = payload.get("reference_authority")
        if raw_authority is not None and reference_authority is not None:
            raise ValueError("cannot override persisted reference authority")
        if raw_authority is not None:
            selected_authority = _coerce_reference_authority(raw_authority)
        elif reference_authority is not None:
            selected_authority = _coerce_reference_authority(reference_authority)
        elif actual_subject_hash is not None and (
            intent is None or intent.reference_mode == "observed"
        ):
            selected_authority = ReferenceAuthority.observed(actual_subject_hash)
        else:
            raise ValueError(
                "pre-B13 checkpoint has no usable reference authority; pass an explicit "
                "reference_authority or continue it with the older compatible runtime"
            )
        _validate_reference_context(
            selected_authority,
            subject=subject_path,
            subject_sha256=actual_subject_hash,
            intent=intent,
        )
        intent_history = [
            IntentChangeRecord.from_dict(record)
            for record in (payload.get("intent_history") or [])
        ]
        cls._validate_intent_records(intent_history, intent, len(agent.history.actions))
        cls._validate_inspection_intent_bindings(inspection_history, intent_history)
        cls._validate_inspection_authority_bindings(
            inspection_history,
            selected_authority,
        )
        finish_record = (
            None
            if payload.get("finish_record") is None
            else FinishRecord.from_dict(payload["finish_record"])
        )
        cls._validate_finish_record(finish_record, inspection_history, len(agent.history.actions))
        legacy_finish_metadata = payload.get("finish_metadata")
        if legacy_finish_metadata is not None and not isinstance(legacy_finish_metadata, Mapping):
            raise ValueError("legacy finish_metadata must be an object")

        if output_dir is None:
            artifact_root = str((payload.get("artifacts") or {}).get("inspection_root", "."))
            if Path(artifact_root).is_absolute():
                raise ValueError("checkpoint inspection_root must be relative")
            destination = (checkpoint_path.parent / artifact_root).resolve()
        else:
            destination = Path(output_dir)
        cls._verify_inspection_artifacts(destination, inspection_history)
        cls._validate_evidence_telemetry(evidence_telemetry, destination, inspection_history)
        return cls(
            session_id=str(payload["session_id"]),
            subject=subject_path,
            output_dir=destination,
            agent_session=agent,
            metadata=deepcopy(payload.get("metadata") or {}),
            observations=observations,
            inspection_history=inspection_history,
            residuals=residuals,
            corrections=corrections,
            finish_record=finish_record,
            legacy_finish_metadata=deepcopy(legacy_finish_metadata),
            checkpoint_path=checkpoint_path if output_dir is None else destination / "session.checkpoint.json",
            subject_sha256=actual_subject_hash,
            evidence_telemetry=evidence_telemetry,
            intent=intent,
            intent_history=intent_history,
            render_profile=render_profile,
            reference_authority=selected_authority,
        )

    @staticmethod
    def _stage_free_projection(ir: StrokeIR) -> StrokeIR:
        # The history snapshot owns its strokes and lists. Nested metadata
        # and the immutable document/ink values can still share their backing
        # objects with the reducer. Detach those before exposing the snapshot.
        ir.metadata = deepcopy(ir.metadata)
        ir.layer_document = deepcopy(ir.layer_document)
        ir.ink_elements = deepcopy(ir.ink_elements)
        for stroke in ir.strokes:
            # The legacy stage slot is compatibility provenance, not session state.
            stroke.stage = None
        return ir

    def _snapshot(self) -> StrokeIR:
        return self._stage_free_projection(self._agent.current_ir())

    def _assert_subject_current(self) -> None:
        if self.subject is not None and sha256_file(self.subject) != self._subject_sha256:
            raise ValueError("subject changed after session creation")

    @staticmethod
    def _validate_observation_records(records: Sequence[Mapping[str, Any]]) -> None:
        seen: set[str] = set()
        for record in records:
            observation_id = str(record.get("observation_id", "")).strip()
            if not observation_id:
                raise ValueError("observation record requires non-empty observation_id")
            if observation_id in seen:
                raise ValueError(f"duplicate observation_id: {observation_id}")
            if not _SHA256.fullmatch(str(record.get("digest", ""))):
                raise ValueError(f"observation record requires digest: {observation_id}")
            seen.add(observation_id)

    @staticmethod
    def _validate_inspection_history(
        records: Sequence[Mapping[str, Any]], action_count: int | None = None
    ) -> None:
        seen: set[str] = set()
        for record in records:
            inspection_id = str(record.get("inspection_id", ""))
            if len(inspection_id) != 6 or not inspection_id.isdigit():
                raise ValueError("inspection history requires six-digit inspection_id")
            if inspection_id in seen:
                raise ValueError(f"duplicate inspection_id: {inspection_id}")
            manifest = str(record.get("manifest", ""))
            manifest_parts = manifest.split("/")
            if (
                len(manifest_parts) < 3
                or any(part in {"", ".", ".."} for part in manifest_parts)
                or manifest_parts[-2] != inspection_id
                or manifest_parts[-1] != "inspection.json"
            ):
                raise ValueError(f"inspection manifest is not immutable: {record.get('manifest')!r}")
            for key in ("drawing_state_hash", "drawing_artifact_sha256"):
                if not _SHA256.fullmatch(str(record.get(key, ""))):
                    raise ValueError(f"inspection history requires {key}")
            if record.get("evidence_policy") is not None:
                EvidencePolicy.from_dict(record["evidence_policy"])
            history_cursor = record.get("history_cursor")
            if history_cursor is not None:
                history_cursor = int(history_cursor)
                if history_cursor < 0:
                    raise ValueError("inspection history_cursor must be >= 0")
                if action_count is not None and history_cursor > int(action_count):
                    raise ValueError("inspection history_cursor exceeds action history")
            intent_digest = record.get("intent_digest")
            if intent_digest is not None and not _SHA256.fullmatch(str(intent_digest)):
                raise ValueError("inspection history requires a valid intent_digest")
            seen.add(inspection_id)

    @staticmethod
    def _validate_inspection_intent_bindings(
        inspections: Sequence[Mapping[str, Any]],
        intent_history: Sequence[IntentChangeRecord],
    ) -> None:
        for inspection in inspections:
            digest = inspection.get("intent_digest")
            cursor = inspection.get("history_cursor")
            if digest is None or cursor is None:
                continue
            if not any(
                event.intent_digest == digest and event.history_cursor <= int(cursor)
                for event in intent_history
            ):
                raise ValueError(
                    f"inspection intent digest has no prior provenance: {inspection.get('inspection_id')}"
                )

    @staticmethod
    def _validate_inspection_authority_bindings(
        inspections: Sequence[Mapping[str, Any]],
        authority: ReferenceAuthority,
    ) -> None:
        expected = authority.digest()
        for inspection in inspections:
            supplied = inspection.get("reference_authority_digest")
            if supplied is None:
                if authority.mode != "observed":
                    raise ValueError(
                        "subjectless/hybrid inspection requires reference authority provenance"
                    )
                continue
            if str(supplied).lower() != expected:
                raise ValueError(
                    f"inspection reference authority mismatch: {inspection.get('inspection_id')}"
                )

    @staticmethod
    def _validate_evidence_telemetry(
        telemetry: EvidenceTelemetry,
        root: Path,
        inspections: Sequence[Mapping[str, Any]],
    ) -> None:
        """Validate read-event provenance against immutable inspection manifests."""

        root = root.resolve()
        inspection_by_id = {str(record.get("inspection_id")): record for record in inspections}
        for event in telemetry.read_events:
            inspection = inspection_by_id.get(event.inspection_id)
            if inspection is None:
                raise ValueError(
                    f"evidence read references unknown inspection_id: {event.inspection_id}"
                )
            if event.inspection_drawing_state_hash != inspection["drawing_state_hash"]:
                raise ValueError(
                    f"evidence read inspection digest mismatch: {event.event_id}"
                )
            manifest_path = (root / str(inspection["manifest"])).resolve()
            try:
                manifest_path.relative_to(root)
            except ValueError as exc:
                raise ValueError("evidence read manifest escapes the session output directory") from exc
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception as exc:
                raise ValueError(f"evidence read manifest is unreadable: {manifest_path}") from exc
            artifacts = manifest.get("artifacts")
            if not isinstance(artifacts, Mapping) or event.artifact not in artifacts:
                raise ValueError(
                    f"evidence read references unknown artifact: {event.event_id}"
                )

    @staticmethod
    def _validate_residual_records(
        records: Sequence[Mapping[str, Any]],
        observations: Sequence[Mapping[str, Any]] = (),
        inspections: Sequence[Mapping[str, Any]] = (),
    ) -> None:
        seen: set[str] = set()
        observation_ids = {str(record.get("observation_id")) for record in observations}
        inspection_by_id = {str(record.get("inspection_id")): record for record in inspections}
        for raw in records:
            record = ResidualRecord.from_dict(raw)
            if record.residual_id in seen:
                raise ValueError(f"duplicate residual_id: {record.residual_id}")
            if observations and record.observation_id not in observation_ids:
                raise ValueError(f"residual references unknown observation_id: {record.observation_id}")
            if inspections:
                before = inspection_by_id.get(record.before_inspection_id)
                if before is None:
                    raise ValueError(f"residual references unknown before inspection: {record.residual_id}")
                if before["drawing_state_hash"] != record.before_drawing_state_hash:
                    raise ValueError(f"residual before digest mismatch: {record.residual_id}")
                if record.after_inspection_id is not None:
                    after = inspection_by_id.get(record.after_inspection_id)
                    if after is None or after["drawing_state_hash"] != record.after_drawing_state_hash:
                        raise ValueError(f"residual after digest mismatch: {record.residual_id}")
            seen.add(record.residual_id)

    @staticmethod
    def _validate_correction_records(
        records: Sequence[Mapping[str, Any]],
        residuals: Sequence[Mapping[str, Any]],
        observations: Sequence[Mapping[str, Any]] = (),
        inspections: Sequence[Mapping[str, Any]] = (),
        actions: Sequence[Any] = (),
    ) -> None:
        residual_by_id = {}
        for raw in residuals:
            parsed = ResidualRecord.from_dict(raw)
            residual_by_id[parsed.residual_id] = parsed
        observation_ids = {str(record.get("observation_id")) for record in observations}
        inspection_by_id = {str(record.get("inspection_id")): record for record in inspections}
        action_by_id = {
            str((action.provenance or {}).get("action_id", "")).strip(): (position, action)
            for position, action in enumerate(actions)
            if str((action.provenance or {}).get("action_id", "")).strip()
        }
        seen: set[str] = set()
        for raw in records:
            record = CorrectionRecord.from_dict(raw)
            if record.correction_id in seen:
                raise ValueError(f"duplicate correction_id: {record.correction_id}")
            residual = residual_by_id.get(record.residual_id)
            if residual is None:
                raise ValueError(f"correction references unknown residual_id: {record.residual_id}")
            if record.observation_id != residual.observation_id:
                raise ValueError(f"correction observation mismatch: {record.correction_id}")
            if (record.before_inspection_id != residual.before_inspection_id
                    or record.before_history_cursor != residual.before_history_cursor):
                raise ValueError(f"correction residual anchor mismatch: {record.correction_id}")
            if observations and record.observation_id not in observation_ids:
                raise ValueError(f"correction references unknown observation_id: {record.observation_id}")
            before = inspection_by_id.get(record.before_inspection_id)
            after = inspection_by_id.get(record.after_inspection_id)
            if before is None or before["drawing_state_hash"] != record.before_drawing_state_hash:
                raise ValueError(f"correction before digest mismatch: {record.correction_id}")
            if after is None or after["drawing_state_hash"] != record.after_drawing_state_hash:
                raise ValueError(f"correction after digest mismatch: {record.correction_id}")
            # Audit a historical correction against its own inspected prefix,
            # even when the current cursor has since moved back before it.
            start = max(record.before_history_cursor, int(before.get("history_cursor") or 0))
            end = after.get("history_cursor")
            for action_id in record.action_ids:
                action_entry = action_by_id.get(action_id)
                if action_entry is None:
                    raise ValueError(f"correction references unknown action_id: {action_id}")
                position, action = action_entry
                if position < start:
                    raise ValueError(f"correction action predates residual: {action_id}")
                if end is None or position >= int(end):
                    raise ValueError(f"correction action follows inspection: {action_id}")
                action_observation = (action.provenance or {}).get("observation_id")
                if action_observation not in (None, "vnext-unobserved", record.observation_id):
                    raise ValueError(f"correction action observation mismatch: {action_id}")
            seen.add(record.correction_id)

    @staticmethod
    def _validate_intent_records(
        records: Sequence[IntentChangeRecord | Mapping[str, Any]],
        current: DrawingIntent | None,
        action_count: int,
    ) -> None:
        parsed = [
            record if isinstance(record, IntentChangeRecord) else IntentChangeRecord.from_dict(record)
            for record in records
        ]
        seen: set[str] = set()
        previous_digest: str | None = None
        for record in parsed:
            if record.event_id in seen:
                raise ValueError(f"duplicate intent event_id: {record.event_id}")
            if record.previous_intent_digest != previous_digest:
                raise ValueError(f"intent provenance chain mismatch: {record.event_id}")
            if record.history_cursor > int(action_count):
                raise ValueError(f"intent history_cursor exceeds action history: {record.event_id}")
            seen.add(record.event_id)
            previous_digest = record.intent_digest
        if current is None:
            if parsed:
                raise ValueError("intent history exists without a current intent")
        else:
            if not parsed:
                raise ValueError("current intent requires non-empty intent history")
            if parsed[-1].intent_digest != current.digest():
                raise ValueError("current intent does not match the latest provenance event")

    @staticmethod
    def _validate_finish_record(
        record: FinishRecord | None,
        inspections: Sequence[Mapping[str, Any]],
        action_count: int,
    ) -> None:
        """Validate a finish record's immutable source facts while allowing staleness."""

        if record is None:
            return
        if record.history_cursor > int(action_count):
            raise ValueError("finish history_cursor exceeds action history")
        inspection = next(
            (
                item
                for item in inspections
                if str(item.get("inspection_id")) == record.final_inspection_id
            ),
            None,
        )
        if inspection is None:
            raise ValueError("finish record references unknown final inspection")
        if inspection.get("drawing_state_hash") != record.drawing_state_hash:
            raise ValueError("finish drawing-state digest does not match final inspection")
        if inspection.get("history_cursor") != record.history_cursor:
            raise ValueError("finish history_cursor does not match final inspection")
        if inspection.get("intent_digest") != record.intent_digest:
            raise ValueError("finish intent digest does not match final inspection")

    @staticmethod
    def _verify_inspection_artifacts(
        root: Path, records: Sequence[Mapping[str, Any]]
    ) -> dict[str, Path]:
        root = root.resolve()
        verified = {}
        for record in records:
            manifest_path = (root / str(record["manifest"])).resolve()
            try:
                manifest_path.relative_to(root)
            except ValueError as exc:
                raise ValueError("inspection manifest escapes the session output directory") from exc
            if not manifest_path.is_file():
                raise FileNotFoundError(manifest_path)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("drawing_state_hash") != record["drawing_state_hash"]:
                raise ValueError(f"inspection state digest mismatch: {manifest_path}")
            if manifest.get("drawing_artifact_sha256") != record["drawing_artifact_sha256"]:
                raise ValueError(f"inspection artifact digest mismatch: {manifest_path}")
            if manifest.get("evidence_policy") is not None:
                EvidencePolicy.from_dict(manifest["evidence_policy"])
            raw_name = str((manifest.get("artifacts") or {}).get("raw_drawing", ""))
            raw_path = (manifest_path.parent / raw_name).resolve()
            try:
                raw_path.relative_to(manifest_path.parent.resolve())
            except ValueError as exc:
                raise ValueError("inspection raw artifact escapes its immutable directory") from exc
            if not raw_path.is_file() or sha256_file(raw_path) != record["drawing_artifact_sha256"]:
                raise ValueError(f"inspection raw artifact digest mismatch: {raw_path}")
            verified[record["inspection_id"]] = raw_path
        return verified

    def _inspection_is_blank(self, inspection: Mapping[str, Any]) -> bool:
        """Use the verified drawing itself to account for group opacity and erasure."""
        paths = self._verify_inspection_artifacts(self.output_dir, (inspection,))
        with Image.open(paths[inspection["inspection_id"]]) as image:
            colors = image.getcolors(maxcolors=1)
        if colors is None:
            return False
        # The renderer downsamples RGBA in premultiplied space. Even a solid
        # transparent or translucent background can change RGB on that trip.
        paper = self._require_render_profile().background_rgba
        with Image.new("RGBA", (2, 2), paper) as blank:
            with blank.resize((1, 1), Image.Resampling.LANCZOS) as sample:
                return colors[0][1] == sample.getpixel((0, 0))

    @property
    def width(self) -> int:
        return self._agent.width

    @property
    def height(self) -> int:
        return self._agent.height

    @property
    def history_cursor(self) -> int:
        return self._agent.history.cursor

    @property
    def checkpoint_path(self) -> Path:
        return self._checkpoint_path

    @property
    def inspection_history(self) -> tuple[dict[str, Any], ...]:
        return tuple(deepcopy(self._inspection_history))

    @property
    def observation_history(self) -> tuple[dict[str, Any], ...]:
        """Return defensive copies of the short agent-authored observations."""

        return tuple(deepcopy(self._observations))

    @property
    def residual_history(self) -> tuple[ResidualRecord, ...]:
        """Return the Agent-authored residual memory as immutable records."""

        return tuple(ResidualRecord.from_dict(record) for record in deepcopy(self._residuals))

    @property
    def correction_history(self) -> tuple[CorrectionRecord, ...]:
        """Return explicit correction records with their fresh evidence bindings."""

        return tuple(CorrectionRecord.from_dict(record) for record in deepcopy(self._corrections))

    @property
    def evidence_telemetry(self) -> EvidenceTelemetry:
        """Return immutable counters for observable inspection evidence work."""

        return self._evidence_telemetry

    @property
    def intent(self) -> DrawingIntent | None:
        """Return the current plain-data intent, if one has been selected."""

        return self._intent

    @property
    def mode_guide(self) -> ModeGuide | None:
        """Resolve current authoring guidance without adding mode lifecycle state."""

        return None if self._intent is None else resolve_mode_guide(self._intent.drawing_mode)

    @property
    def intent_history(self) -> tuple[IntentChangeRecord, ...]:
        """Return immutable provenance for selected or changed intents."""

        return tuple(self._intent_history)

    @property
    def reference_authority(self) -> ReferenceAuthority:
        """Return the immutable comparison authority for this session."""

        return self._reference_authority

    @property
    def has_reference(self) -> bool:
        """Whether subject-backed evidence is available."""

        return self.subject is not None

    def require_reference(self, operation: str = "reference-dependent operation") -> Path:
        """Return the subject path or fail without fabricating reference evidence."""

        if self.subject is None:
            raise ReferenceUnavailableError(
                f"{str(operation).strip() or 'reference-dependent operation'} requires a "
                f"readable subject; this {self._reference_authority.mode} session is subjectless"
            )
        return self.subject

    @property
    def render_profile(self) -> RenderProfile | None:
        """Return the canonical output profile, or ``None`` for an unmigrated checkpoint."""

        return self._render_profile

    @property
    def finish_metadata(self) -> dict[str, Any] | None:
        """Compatibility view; canonical callers should use ``finish_record``."""

        if self._finish_record is not None:
            return deepcopy(self._finish_record.to_dict())
        return (
            None
            if self._legacy_finish_metadata is None
            else deepcopy(self._legacy_finish_metadata)
        )

    @property
    def finish_record(self) -> FinishRecord | None:
        """Return the latest Agent-authored completion provenance, if present."""

        return self._finish_record

    @property
    def finish_is_current(self) -> bool:
        """Whether the stored decision still matches current truth and no open residual."""

        if self._finish_record is None or self._intent is None:
            return False
        if any(ResidualRecord.from_dict(raw).status == "open" for raw in self._residuals):
            return False
        return self._finish_record.matches(
            intent_digest=self._intent.digest(),
            drawing_state_hash=self.drawing_state_hash(),
            history_cursor=self.history_cursor,
        )

    def current_ir(self) -> StrokeIR:
        with self._lock:
            return self._snapshot()

    def drawing_state_hash(self) -> str:
        with self._lock:
            return drawing_state_hash(self._snapshot())

    def _move_history_cursor(self, direction, steps, expected_cursor, expected_state_hash):
        if type(steps) is not int or steps < 1:
            raise ValueError("history steps must be a positive integer")
        with self._lock:
            if expected_cursor is not None and self.history_cursor != expected_cursor:
                raise ValueError("stale history cursor")
            if expected_state_hash is not None and self.drawing_state_hash() != expected_state_hash:
                raise ValueError("stale history state")
            target = self.history_cursor + direction * steps
            if not 0 <= target <= len(self._agent.history.actions):
                raise ValueError("history movement exceeds retained action range")
            with self._agent.transaction(label="history cursor"):
                self._agent.history.cursor = target
                self._write_checkpoint(self._checkpoint_path)
            return self.history_cursor

    def undo(self, steps=1, *, expected_cursor=None, expected_state_hash=None) -> int:
        """Rewind action cursors, retaining redo and audit evidence; persist atomically.

        A mixed proposal has one history action per element. Pass its action count
        to undo the complete edit together. This does not undo observations or intent.
        """
        return self._move_history_cursor(-1, steps, expected_cursor, expected_state_hash)

    def redo(self, steps=1, *, expected_cursor=None, expected_state_hash=None) -> int:
        """Advance through retained actions and persist the cursor atomically."""
        return self._move_history_cursor(1, steps, expected_cursor, expected_state_hash)

    def _assert_branchable_history(self):
        cursor = self.history_cursor
        if cursor == len(self._agent.history.actions):
            return
        future_ids = {(a.provenance or {}).get("action_id")
                      for a in self._agent.history.actions[cursor:]}
        anchored = (
            any((r.get("cursor") or 0) > cursor for r in self._observations)
            or any((r.get("history_cursor") or 0) > cursor for r in self._inspection_history)
            or any(r.history_cursor > cursor for r in self._intent_history)
            or any(r.get("before_history_cursor", 0) > cursor for r in self._residuals)
            or any(r.get("before_history_cursor", 0) > cursor
                   or future_ids.intersection(r.get("action_ids", ())) for r in self._corrections)
            or (self._finish_record is not None and self._finish_record.history_cursor > cursor)
        )
        if anchored:
            raise ValueError("cannot replace redo history referenced by retained audit evidence; "
                             "redo to that evidence before authoring a new correction")

    def authored_elements(
        self,
        *,
        element_type: str | None = None,
        status: str | None = "current",
        part: str | None = None,
        role: str | None = None,
        action_id: str | None = None,
        observation_id: str | None = None,
    ) -> tuple[AuthoredElement, ...]:
        """Query a fresh identity/provenance index derived from authoritative history."""

        with self._lock:
            elements = _derived_authored_elements(self._agent.history)
            return _filter_authored_elements(
                elements,
                element_type=element_type,
                status=status,
                part=part,
                role=role,
                action_id=action_id,
                observation_id=observation_id,
            )

    def resolve_authored_element(
        self,
        element_id: str,
        *,
        element_type: str | None = None,
    ) -> AuthoredElement | None:
        """Resolve replacement ancestry to a current element, or ``None`` if deleted."""

        with self._lock:
            return _resolve_current_element(
                _derived_authored_elements(self._agent.history),
                element_id,
                element_type=element_type,
            )

    def current_stroke(self, stroke_id: str) -> Stroke:
        """Return a detached current stroke, following explicit replacement ancestry."""

        with self._lock:
            element = self.resolve_authored_element(stroke_id, element_type="stroke")
            if element is None:
                raise ValueError(f"authored stroke is deleted: {stroke_id}")
            for stroke in self._snapshot().strokes:
                if stroke.stroke_id == element.element_id:
                    return deepcopy(stroke)
            raise ValueError(f"current authored stroke is missing from replay state: {element.element_id}")

    def authoring_summary(
        self,
        *,
        limit: int = 12,
        part: str | None = None,
        role: str | None = None,
    ) -> AuthoringSummary:
        """Return bounded current context tied to the current cursor and state digest."""

        selected_limit = int(limit)
        if selected_limit < 0 or selected_limit > 100:
            raise ValueError("authoring summary limit must be in [0,100]")
        with self._lock:
            all_elements = _derived_authored_elements(self._agent.history)
            matching = _filter_authored_elements(
                all_elements,
                status="current",
                part=part,
                role=role,
            )
            open_residuals = tuple(
                str(raw["residual_id"])
                for raw in self._residuals
                if str(raw.get("status", "open")) == "open"
            )
            return AuthoringSummary(
                history_cursor=self.history_cursor,
                drawing_state_hash=drawing_state_hash(self._snapshot()),
                current_strokes=sum(
                    element.element_type == "stroke" and element.status == "current"
                    for element in all_elements
                ),
                superseded_strokes=sum(
                    element.element_type == "stroke" and element.status == "superseded"
                    for element in all_elements
                ),
                deleted_strokes=sum(
                    element.element_type == "stroke" and element.status == "deleted"
                    for element in all_elements
                ),
                open_residual_ids=open_residuals,
                elements=matching[:selected_limit],
                total_matching_elements=len(matching),
                truncated=len(matching) > selected_limit,
                current_ink=(sum(e.element_type=="ink" and e.status=="current" for e in all_elements)
                             if self._agent.history.media_contract is not None else None),
                deleted_ink=(sum(e.element_type=="ink" and e.status=="deleted" for e in all_elements)
                             if self._agent.history.media_contract is not None else None),
            )

    def _renderer_header(self) -> dict[str, str]:
        profile = self._render_profile
        if profile is None:
            return {"id": _PROFILELESS_RENDERER_ID, "version": "1", "seed_domain": SEED_DOMAIN}
        return {
            "id": profile.renderer_id,
            "version": profile.renderer_version,
            "seed_domain": profile.seed_domain,
        }

    def _require_render_profile(self) -> RenderProfile:
        if self._render_profile is None:
            raise ValueError(_MISSING_PROFILE)
        return self._render_profile

    def _checkpoint_payload(self) -> dict[str, Any]:
        self._assert_subject_current()
        snapshot = self._snapshot()
        history = self._agent.history.to_dict()
        return {
            "schema": SESSION_SCHEMA,
            "session_id": self.session_id,
            "renderer": self._renderer_header(),
            "toolset": {"id": TOOLSET_ID, "version": "1"},
            "canvas": {"width": self.width, "height": self.height},
            "subject": (
                None
                if self.subject is None
                else {"name": self.subject.name, "sha256": self._subject_sha256}
            ),
            "reference_authority": self._reference_authority.checkpoint_dict(),
            "metadata": _portable(self.metadata),
            "history": _portable(history),
            "executed_action_ids": sorted(self._agent.executed_action_ids),
            "observations": _portable(self._observations),
            "inspection_history": _portable(self._inspection_history),
            "residuals": _portable(self._residuals),
            "corrections": _portable(self._corrections),
            "finish_record": _portable(self._finish_record),
            "finish_metadata": _portable(self._legacy_finish_metadata),
            "render_profile": _portable(self._render_profile),
            "intent": None if self._intent is None else _portable(self._intent),
            "intent_history": _portable(self._intent_history),
            "evidence_telemetry": self._evidence_telemetry.to_dict(),
            "digests": {
                "action_log_sha256": sha256_obj(history["actions"]),
                "drawing_state_hash": drawing_state_hash(snapshot),
            },
            "artifacts": {
                "checkpoint": self._checkpoint_path.name,
                "inspection_root": _relative_reference(self.output_dir, self._checkpoint_path.parent),
            },
        }

    def _write_checkpoint(self, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = self._checkpoint_payload()
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            temporary.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False),
                encoding="utf-8",
            )
            os.replace(temporary, path)
        finally:
            if temporary.exists():
                temporary.unlink()
        return path

    def checkpoint(self, path: str | Path | None = None) -> Path:
        with self._lock:
            destination = self._checkpoint_path if path is None else Path(path)
            previous = self._checkpoint_path
            self._checkpoint_path = destination
            try:
                return self._write_checkpoint(destination)
            except Exception:
                self._checkpoint_path = previous
                raise

    def migrate_render_profile(self) -> RenderProfile:
        """Explicitly bind the current renderer to a checkpoint written before RenderProfile.

        The result is not an exact replay of the original pixels; that requires the
        release the checkpoint was written with.
        """

        with self._lock:
            if self._render_profile is not None:
                return self._render_profile
            profile = RenderProfile.canonical(self.width, self.height)
            self._render_profile = profile
            try:
                self._write_checkpoint(self._checkpoint_path)
            except Exception:
                self._render_profile = None
                raise
            return profile

    def render_at(self, cursor: int, out: str | Path) -> RenderArtifact:
        """Render one authoritative cursor through the session's bound profile."""

        with self._lock:
            return render_history_at(self._agent.history, cursor, out, self._require_render_profile())

    def render_final(self, out: str | Path) -> RenderArtifact:
        """Render the latest authoritative cursor through the bound profile."""

        return self.render_at(self.history_cursor, out)

    def export_timelapse(
        self,
        out_dir: str | Path,
        *,
        mode: str = "every_n",
        every_n: int | None = None,
        target_frames: int | None = None,
        backend: str = "auto",
        fps: int = 12,
        materialize_frames: bool = False,
        cache_dir: str | Path | None = None,
        max_pixel_work: int = 20_000_000,
        max_gif_bytes: int = 25_000_000,
        clean: bool = True,
        progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> ReplayExport:
        """Export action 0 → latest as ``timelapse.gif`` with a replay manifest.

        Sample every four actions by default. For evenly spaced cursors, use
        ``mode="frame_count", target_frames=N`` with no fixed interval.
        The exact incremental backend is used when eligible and ffmpeg is available;
        otherwise every frame is rendered canonically. Either way the last frame must match
        an independently rendered ``canonical_final.png``.
        """

        with self._lock:
            return export_timelapse(
                self._agent.history,
                self._require_render_profile(),
                out_dir,
                session_id=self.session_id,
                mode=mode,
                every_n=every_n,
                target_frames=target_frames,
                backend=backend,
                fps=fps,
                materialize_frames=materialize_frames,
                cache_dir=cache_dir,
                max_pixel_work=max_pixel_work,
                max_gif_bytes=max_gif_bytes,
                clean=clean,
                progress=progress,
            )

    def _validate_ink_action(self, action: InkAction) -> None:
        profile = self._require_render_profile()
        if not profile.is_mixed_media:
            raise ValueError("ink actions require RenderProfile.mixed_media")
        if action.observation_id not in {r["observation_id"] for r in self._observations}:
            raise ValueError("ink action requires a recorded observation_id")
        if action.element is not None:
            profile.validate_ink_mark(action.element.mark)
            from ..render.ink import validate_ink_work
            factor = profile.supersample * profile.output_scale
            validate_ink_work(action.element.mark, factor=factor,
                              hi_size=(self.width * factor, self.height * factor))

    def _commit(self, action: DrawingAction | InkAction | LayerAction |
                Iterable[DrawingAction | InkAction | LayerAction], *,
                layer_id: str | None = None,
                layer_ids: Sequence[str | None] | None = None) -> Any:
        single = isinstance(action, (DrawingAction, InkAction, LayerAction))
        actions = [action] if single else list(action)
        if not actions:
            return []
        if layer_ids is not None and layer_id is not None:
            raise ValueError("use one layer routing form")
        routes = [layer_id] * len(actions) if layer_ids is None else list(layer_ids)
        if len(routes) != len(actions):
            raise ValueError("layer routes must match the action count")
        with self._lock:
            self._assert_branchable_history()
            for item in actions:
                if isinstance(item, InkAction):
                    self._validate_ink_action(item)
                elif isinstance(item, LayerAction):
                    known = {r["observation_id"] for r in self._observations}
                    if item.observation_id != "vnext-unobserved" and item.observation_id not in known:
                        raise ValueError("layer action requires a recorded observation_id")
                    self._require_render_profile()
                elif not isinstance(item, DrawingAction):
                    raise TypeError("expected typed drawing, ink, or layer actions")
                elif item.kind == "erase_path":
                    self._require_path_eraser_profile(item.pressure)
                if (self._render_profile is not None and self._render_profile.is_mixed_media
                        and isinstance(item, DrawingAction)
                        and item.kind in {"draw_stroke", "replace_stroke", "erase_path"}):
                    from ..render.mixed import validate_mixed_stroke
                    item.validate()
                    validate_mixed_stroke(_stroke_from_action(item))
            with self._agent.transaction(label="vnext-mutation"):
                with self._agent.history._index_mark_batch(actions):
                    results = [self._agent.execute(item, layer_id=route)
                               for item, route in zip(actions, routes)]
                if self._agent.history.has_layer_actions:
                    from ..render.document import validate_document_work
                    validate_document_work(self._agent.current_ir(), self._require_render_profile())
                self._write_checkpoint(self._checkpoint_path)
            return results[0] if single else results

    def _provenance(
        self,
        *,
        observation_id: str | None,
        source_observation: str | None,
        reason: str | None = None,
    ) -> tuple[str, str, str | None]:
        with self._lock:
            known_observations = {record["observation_id"] for record in self._observations}
            if observation_id is None:
                observation_id = self._observations[-1]["observation_id"] if self._observations else "vnext-unobserved"
            elif str(observation_id) not in known_observations:
                raise ValueError(f"unknown observation_id: {observation_id}")
        if source_observation is None:
            source_observation = "agent-authored drawing action"
        return str(observation_id), str(source_observation), None if reason is None else str(reason)

    def _draw_action(
        self,
        points: Sequence[Sequence[float]],
        *,
        action_id: str | None = None,
        stroke_id: str | None = None,
        role: str = "structure",
        part: str | None = None,
        confidence: float = 1.0,
        layer: int = 0,
        pressure: Sequence[float] | None = None,
        tool: str | Mapping[str, Any] = "construction_pencil",
        grade: str | None = None,
        tool_overrides: Mapping[str, Any] | None = None,
        observation_id: str | None = None,
        source_observation: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        kind: str = "draw_stroke",
        target_stroke_id: str | None = None,
        reason: str | None = None,
        revision_of: str | None = None,
    ) -> DrawingAction:
        oid, source, normalized_reason = self._provenance(
            observation_id=observation_id,
            source_observation=source_observation,
            reason=reason,
        )
        if not isinstance(role, str) or not role.strip():
            raise ValueError("drawing action requires role")
        selected_tool = _tool_payload(tool, grade, tool_overrides)
        width_profile = profile_from_metadata(metadata)
        if width_profile is not None:
            if self._require_render_profile().renderer_version not in (CONTACT_WIDTH_CONTRACT.renderer_version, MIXED_MEDIA_CONTRACT.renderer_version, STYLED_INK_CONTRACT.renderer_version, SCREENTONE_CONTRACT.renderer_version):
                raise ValueError("contact width profile requires opacity_normalized(..., contact_width=True)")
            if kind == "erase_path" or str(selected_tool["preset"]).endswith("eraser"):
                raise ValueError("contact width profile supports graphite drawing only")
        return DrawingAction(
            action_id=_action_id(self._agent.history, action_id, self._agent.executed_action_ids),
            kind=kind,
            stage=_COMPAT_STAGE,
            role=str(role),
            part=None if part is None else str(part),
            points=tuple(tuple(float(v) for v in point) for point in points),
            target_stroke_id=target_stroke_id,
            stroke_id=stroke_id,
            confidence=float(confidence),
            layer=int(layer),
            tool=selected_tool,
            pressure=None if pressure is None else tuple(float(value) for value in pressure),
            observation_id=oid,
            source_observation=source,
            reason=normalized_reason,
            revision_of=revision_of,
            metadata=_reconcile_markmaking_provenance(metadata, selected_tool, str(role)),
        )

    def draw(
        self,
        points: Sequence[Sequence[float]],
        *,
        action_id: str | None = None,
        stroke_id: str | None = None,
        role: str = "structure",
        part: str | None = None,
        confidence: float = 1.0,
        layer: int = 0,
        layer_id: str | None = None,
        pressure: Sequence[float] | None = None,
        tool: str | Mapping[str, Any] = "construction_pencil",
        grade: str | None = None,
        tool_overrides: Mapping[str, Any] | None = None,
        observation_id: str | None = None,
        source_observation: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> str:
        action = self._draw_action(
            points,
            action_id=action_id,
            stroke_id=stroke_id,
            role=role,
            part=part,
            confidence=confidence,
            layer=layer,
            pressure=pressure,
            tool=tool,
            grade=grade,
            tool_overrides=tool_overrides,
            observation_id=observation_id,
            source_observation=source_observation,
            metadata=metadata,
        )
        return str(self._commit(action, layer_id=layer_id))

    def draw_many(self, strokes: Iterable[Any], **defaults: Any) -> list[str | None]:
        actions: list[DrawingAction] = []
        routes: list[str | None] = []
        ids = _batch_action_ids(self._agent, actions)
        for item in strokes:
            values = dict(defaults)
            if isinstance(item, Mapping):
                values.update(item)
                points = values.pop("points")
            else:
                points = item
            if values.get("action_id") is None:
                values["action_id"] = next(ids)
            routes.append(values.pop("layer_id", None))
            actions.append(self._draw_action(points, **values))
        return list(self._commit(actions, layer_ids=routes))

    @property
    def layer_document(self) -> LayerDocument | None:
        """Detached optional layer state. Existing drawings remain unlayered until enabled."""
        with self._lock:
            return self.current_ir().layer_document

    def _layer_action(self, kind, data, *, observation_id=None, reason=None, action_id=None):
        oid, source, why = self._provenance(
            observation_id=observation_id, source_observation="explicit document layer edit",
            reason=reason or kind,
        )
        return LayerAction(_action_id(self._agent.history, action_id, self._agent.executed_action_ids),
                           kind, data, oid, source, why)

    def apply_layer_actions(self, actions: Iterable[LayerAction], *, expected_cursor=None,
                            expected_state_hash=None) -> tuple[str, ...]:
        """Apply a typed layer batch atomically through the normal history and checkpoint."""
        actions = tuple(actions)
        if not 1 <= len(actions) <= 256 or any(not isinstance(a, LayerAction) for a in actions):
            raise ValueError("expected 1–256 typed LayerAction records")
        with self._lock:
            if expected_cursor is not None and self.history_cursor != expected_cursor:
                raise ValueError("stale layer edit cursor")
            if expected_state_hash is not None and self.drawing_state_hash() != expected_state_hash:
                raise ValueError("stale layer edit state")
            self._commit(actions)
            return tuple(a.action_id for a in actions)

    def enable_layers(self, *, layer_id="drawing", name="Drawing", observation_id=None,
                      reason="enable editable layers", action_id=None) -> str:
        """Explicitly wrap existing marks in one layer, preserving their native draw order.

        Neutral conversion preserves the old image exactly. Later splitting or grouping
        uses the versioned isolated compositor; authored material/seed values are untouched.
        """
        with self._lock:
            return str(self._commit(self._layer_action("layer.enable", {
                "layer_id": layer_id, "name": name,
            }, observation_id=observation_id, reason=reason, action_id=action_id)))

    def create_layer(self, layer_id, name, *, kind="paint", parent_id=None, index=None,
                     observation_id=None, reason="create layer", action_id=None) -> str:
        """Create an empty paint layer or isolated group; siblings paint bottom to top."""
        with self._lock:
            document = self.layer_document
            if document is None:
                raise ValueError("enable layers before creating a layer")
            node = LayerNode(layer_id, name, kind=kind, parent_id=parent_id,
                             order=len(document.children(parent_id)) if index is None else index)
            return str(self._commit(self._layer_action("layer.create", {"layer": node.to_dict()},
                observation_id=observation_id, reason=reason, action_id=action_id)))

    def update_layer(self, layer_id, *, name=None, visible=None, locked=None, opacity=None,
                     blend_mode=None, observation_id=None, reason="update layer", action_id=None) -> str:
        """Edit layer properties. Locks protect content and structure, not display properties."""
        changes = {key: value for key, value in {
            "name": name, "visible": visible, "locked": locked,
            "opacity": opacity, "blend_mode": blend_mode,
        }.items() if value is not None}
        with self._lock:
            return str(self._commit(self._layer_action("layer.update", {
                "layer_id": layer_id, "changes": changes,
            }, observation_id=observation_id, reason=reason, action_id=action_id)))

    def move_layer(self, layer_id, *, parent_id=None, index=0, observation_id=None,
                   reason="reorder layer", action_id=None) -> str:
        """Move a node within the layer tree without changing any native mark fields."""
        with self._lock:
            return str(self._commit(self._layer_action("layer.move", {
                "layer_id": layer_id, "parent_id": parent_id, "index": index,
            }, observation_id=observation_id, reason=reason, action_id=action_id)))

    def assign_elements(self, element_ids, layer_id, *, index=None, observation_id=None,
                        reason="assign elements to layer", action_id=None) -> str:
        """Move an explicit ordered selection to one paint layer; preserve each mark verbatim."""
        if isinstance(element_ids, str):
            raise ValueError("element_ids must be an explicit sequence of identities")
        with self._lock:
            return str(self._commit(self._layer_action("layer.assign", {
                "element_ids": list(element_ids), "layer_id": layer_id, "index": index,
            }, observation_id=observation_id, reason=reason, action_id=action_id)))

    def delete_layer(self, layer_id, *, observation_id=None, reason="delete empty layer",
                     action_id=None) -> str:
        """Remove an empty inactive node. Delete or move its content explicitly first."""
        with self._lock:
            return str(self._commit(self._layer_action("layer.delete", {"layer_id": layer_id},
                observation_id=observation_id, reason=reason, action_id=action_id)))

    def set_active_layer(self, layer_id, *, observation_id=None, reason="select drawing layer",
                         action_id=None) -> str:
        """Set the default destination for newly authored graphite, ink, and tone marks."""
        with self._lock:
            return str(self._commit(self._layer_action("layer.active", {"layer_id": layer_id},
                observation_id=observation_id, reason=reason, action_id=action_id)))

    def export_layer_pngs(self, out, *, include_native=True):
        """Export editable transparent layers, canonical merge, and the native checkpoint."""
        from .layer_output import export_session_layers
        return export_session_layers(self, out, format="png", include_native=include_native)

    def export_openraster(self, out, *, include_native=True):
        """Export an .ora exchange file and retain native stroke editing in a sidecar."""
        from .layer_output import export_session_layers
        return export_session_layers(self, out, format="ora", include_native=include_native)

    def _require_path_eraser_profile(self, pressure=None) -> None:
        version = self._require_render_profile().renderer_version
        if version not in (OPACITY_NORMALIZED_CONTRACT.renderer_version, PRESSURE_LIFT_CONTRACT.renderer_version, CONTACT_WIDTH_CONTRACT.renderer_version, MIXED_MEDIA_CONTRACT.renderer_version, STYLED_INK_CONTRACT.renderer_version, SCREENTONE_CONTRACT.renderer_version):
            raise ValueError("path eraser requires the opacity-normalized render profile")
        if pressure is not None and any(p != 1.0 for p in pressure) and version not in (PRESSURE_LIFT_CONTRACT.renderer_version, CONTACT_WIDTH_CONTRACT.renderer_version, MIXED_MEDIA_CONTRACT.renderer_version, STYLED_INK_CONTRACT.renderer_version, SCREENTONE_CONTRACT.renderer_version):
            raise ValueError("varying eraser pressure requires opacity_normalized(..., pressure_lift=True)")

    def _erase_path_action(self, points, *, stroke_id, width, strength=1.0,
                           tool="hard_eraser", layer=0, part=None, reason,
                           observation_id, action_id=None, pressure=None):
        self._require_path_eraser_profile()
        if not isinstance(stroke_id, str) or not stroke_id.strip():
            raise ValueError("path eraser requires an explicit fresh stroke ID")
        if not isinstance(reason, str) or not reason.strip() or not isinstance(observation_id, str) or not observation_id.strip():
            raise ValueError("path eraser requires observation and correction reason")
        if tool not in ("soft_eraser", "hard_eraser") or type(layer) is not int:
            raise ValueError("path eraser requires an eraser preset and integer layer")
        if (isinstance(width, bool) or isinstance(strength, bool)
                or not math.isfinite(float(width)) or not 0 < float(width) <= max(self.width, self.height)
                or not math.isfinite(float(strength)) or not 0 < float(strength) <= 1):
            raise ValueError("path eraser width must be positive and bounded; strength in (0,1]")
        pts = tuple(tuple(map(float, p)) for p in points)
        if (not 2 <= len(pts) <= 16384 or any(len(p) != 2 or not all(math.isfinite(v) for v in p) for p in pts)
                or any(a == b for a, b in zip(pts, pts[1:]))):
            raise ValueError("path eraser requires distinct consecutive finite points")
        if pressure is None:
            pressure = (1.0,) * len(pts)
        else:
            pressure = tuple(pressure)
            if (len(pressure) != len(pts) or any(isinstance(p, bool) or not math.isfinite(float(p)) or not 0 <= float(p) <= 1 for p in pressure)
                    or not any(float(p) > 0 for p in pressure)):
                raise ValueError("eraser pressure must match path samples and lie in [0,1], with positive contact")
            pressure = tuple(float(p) for p in pressure)
        self._require_path_eraser_profile(pressure)
        return self._draw_action(pts, action_id=action_id, stroke_id=stroke_id,
            role="highlight_lift", part=part, layer=layer, pressure=pressure,
            tool=tool, tool_overrides={"width":float(width), "erase_strength":float(strength), "pressure":1.0},
            observation_id=observation_id, source_observation="explicit ordered graphite lift",
            reason=reason, kind="erase_path")

    def erase_path(self, points, *, stroke_id, width, strength=1.0, tool="hard_eraser",
                   layer=0, layer_id=None, part=None, reason, observation_id,
                   expected_cursor=None, expected_state_hash=None, pressure=None):
        """Lift deposited graphite along an explicit path in stable layer order.

        This is a non-destructive compositing mark, not a pixel edit or white pencil.
        It affects preceding marks at this or lower layers, not subsequent marks at
        the same/higher layers. Retire the eraser by ID to restore underlying graphite.
        """
        with self._lock:
            if expected_cursor is not None and self.history_cursor != expected_cursor:
                raise ValueError("stale path eraser cursor")
            if expected_state_hash is not None and self.drawing_state_hash() != expected_state_hash:
                raise ValueError("stale path eraser state")
            return str(self._commit(self._erase_path_action(points, stroke_id=stroke_id,
                width=width, strength=strength, tool=tool, layer=layer, part=part,
                reason=reason, observation_id=observation_id, pressure=pressure), layer_id=layer_id))

    def replace_stroke(
        self,
        target_stroke_id: str,
        points: Sequence[Sequence[float]],
        *,
        reason: str,
        action_id: str | None = None,
        stroke_id: str | None = None,
        role: str = "structure",
        part: str | None = None,
        confidence: float = 1.0,
        layer: int = 0,
        pressure: Sequence[float] | None = None,
        tool: str | Mapping[str, Any] = "construction_pencil",
        grade: str | None = None,
        tool_overrides: Mapping[str, Any] | None = None,
        observation_id: str | None = None,
        source_observation: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> str:
        action = self._draw_action(
            points,
            action_id=action_id,
            stroke_id=stroke_id,
            role=role,
            part=part,
            confidence=confidence,
            layer=layer,
            pressure=pressure,
            tool=tool,
            grade=grade,
            tool_overrides=tool_overrides,
            observation_id=observation_id,
            source_observation=source_observation,
            metadata=metadata,
            kind="replace_stroke",
            target_stroke_id=str(target_stroke_id),
            reason=reason,
            revision_of=str(target_stroke_id),
        )
        return str(self._commit(action))

    def replace_segment(
        self,
        target_stroke_id: str,
        start_index: int,
        end_index: int,
        points: Sequence[Sequence[float]],
        *,
        reason: str,
        action_id: str | None = None,
        pressure: Sequence[float] | None = None,
        lock_boundaries: bool = True,
        observation_id: str | None = None,
        source_observation: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> str:
        oid, source, normalized_reason = self._provenance(
            observation_id=observation_id,
            source_observation=source_observation,
            reason=reason,
        )
        action = DrawingAction(
            action_id=_action_id(self._agent.history, action_id, self._agent.executed_action_ids),
            kind="replace_segment",
            stage=_COMPAT_STAGE,
            points=tuple(tuple(float(v) for v in point) for point in points),
            target_stroke_id=str(target_stroke_id),
            pressure=None if pressure is None else tuple(float(value) for value in pressure),
            observation_id=oid,
            source_observation=source,
            reason=normalized_reason,
            revision_of=str(target_stroke_id),
            metadata=None if metadata is None else deepcopy(dict(metadata)),
            segment_start=int(start_index),
            segment_end=int(end_index),
            lock_boundaries=bool(lock_boundaries),
        )
        return str(self._commit(action))

    def soft_lift_segment(
        self,
        target_stroke_id: str,
        start_index: int,
        end_index: int,
        *,
        reason: str,
        observation_id: str,
        strength: float | None = None,
        feather_points: int = 1,
        action_id: str | None = None,
        tool: str | Mapping[str, Any] = "soft_eraser",
        grade: str | None = None,
        tool_overrides: Mapping[str, Any] | None = None,
        source_observation: str | None = None,
        expected_cursor: int | None = None,
        expected_state_hash: str | None = None,
    ) -> str:
        """Attenuate an inclusive, explicitly chosen range on a current stroke.

        Point coordinates, material, layer and semantic identity are preserved.
        The original stroke remains; this is pressure attenuation, not a spatial
        raster eraser. Adjacent samples receive deterministic linear feathering.
        Choose the range from the current path, not from an older revision.
        Optional cursor/hash guards reject stale inspected state before mutation.
        """
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("segment soft lift requires a correction reason")
        if not isinstance(observation_id, str) or not observation_id.strip():
            raise ValueError("segment soft lift requires explicit observation_id")
        if type(start_index) is not int or type(end_index) is not int or not 0 <= start_index < end_index:
            raise ValueError("segment range requires increasing integer indices")
        if type(feather_points) is not int or feather_points < 0:
            raise ValueError("feather_points must be a nonnegative integer")
        if strength is not None and (isinstance(strength, bool) or not math.isfinite(float(strength)) or not 0 <= float(strength) <= 1):
            raise ValueError("strength must be finite and in [0,1]")
        with self._lock:
            if expected_cursor is not None and self.history_cursor != expected_cursor:
                raise ValueError("stale segment edit cursor")
            if expected_state_hash is not None and self.drawing_state_hash() != expected_state_hash:
                raise ValueError("stale segment edit state")
            # Do not follow ancestry silently: the selected indices belong to a
            # particular current path, not a superseded stroke revision.
            current = self.current_stroke(target_stroke_id)
            if current.stroke_id != target_stroke_id:
                raise ValueError("segment soft lift requires the current stroke ID")
            if end_index >= len(current.points) or feather_points > len(current.points):
                raise ValueError("segment range or feather exceeds current stroke samples")
            oid, source, why = self._provenance(
                observation_id=observation_id, source_observation=source_observation,
                reason=reason.strip(),
            )
            action = DrawingAction(
                action_id=_action_id(self._agent.history, action_id, self._agent.executed_action_ids),
                kind="soft_lift_segment", stage=_COMPAT_STAGE,
                target_stroke_id=target_stroke_id,
                tool=_tool_payload(tool, grade, tool_overrides),
                observation_id=oid, source_observation=source, reason=why,
                revision_of=target_stroke_id, segment_start=start_index,
                segment_end=end_index, strength=None if strength is None else float(strength),
                feather_points=feather_points,
            )
            self._commit(action)
            return action.action_id

    def soft_lift(
        self,
        target_stroke_id: str,
        *,
        action_id: str | None = None,
        tool: str | Mapping[str, Any] = "soft_eraser",
        grade: str | None = None,
        tool_overrides: Mapping[str, Any] | None = None,
        strength: float | None = None,
        observation_id: str | None = None,
        source_observation: str | None = None,
        reason: str | None = None,
    ) -> str:
        oid, source, normalized_reason = self._provenance(
            observation_id=observation_id,
            source_observation=source_observation,
            reason=reason,
        )
        metadata = {} if strength is None else {"strength": float(strength)}
        action = DrawingAction(
            action_id=_action_id(self._agent.history, action_id, self._agent.executed_action_ids),
            kind="soft_lift",
            stage=_COMPAT_STAGE,
            target_stroke_id=str(target_stroke_id),
            tool=_tool_payload(tool, grade, tool_overrides),
            observation_id=oid,
            source_observation=source,
            reason=normalized_reason,
            metadata=metadata,
        )
        self._commit(action)
        # Eraser actions do not create a replacement stroke, so expose their
        # canonical history ID for correction provenance.
        return action.action_id

    def delete_stroke(
        self,
        target_stroke_id: str,
        *,
        action_id: str | None = None,
        tool: str | Mapping[str, Any] = "hard_eraser",
        grade: str | None = None,
        tool_overrides: Mapping[str, Any] | None = None,
        observation_id: str | None = None,
        source_observation: str | None = None,
        reason: str | None = None,
    ) -> str:
        oid, source, normalized_reason = self._provenance(
            observation_id=observation_id,
            source_observation=source_observation,
            reason=reason,
        )
        action = DrawingAction(
            action_id=_action_id(self._agent.history, action_id, self._agent.executed_action_ids),
            kind="delete_stroke",
            stage=_COMPAT_STAGE,
            target_stroke_id=str(target_stroke_id),
            tool=_tool_payload(tool, grade, tool_overrides),
            observation_id=oid,
            source_observation=source,
            reason=normalized_reason,
        )
        self._commit(action)
        return action.action_id

    def observe(self, observation: Any, *, observation_id: str | None = None) -> str:
        payload = _portable(observation)
        digest = sha256_obj(payload)
        record_id = (
            f"observation-{len(self._observations) + 1:04d}"
            if observation_id is None
            else str(observation_id).strip()
        )
        if not record_id.strip():
            raise ValueError("observation_id must be non-empty")
        with self._lock:
            if any(record["observation_id"] == record_id for record in self._observations):
                raise ValueError(f"duplicate observation_id: {record_id}")
            record = {
                "observation_id": record_id,
                "cursor": self.history_cursor,
                "digest": digest,
                "payload": payload,
            }
            before = deepcopy(self._observations)
            self._observations.append(record)
            try:
                self._write_checkpoint(self._checkpoint_path)
            except Exception:
                self._observations = before
                raise
        return record_id

    def set_intent(
        self,
        intent: DrawingIntent | Mapping[str, Any],
        *,
        reason: str = "agent-selected intent",
    ) -> IntentChangeRecord:
        """Select or change plain-data intent without mutating drawing history."""

        parsed = _coerce_intent(intent)
        if parsed.reference_mode != self._reference_authority.mode:
            raise ValueError(
                "intent reference_mode cannot change the session's immutable reference authority; "
                f"expected {self._reference_authority.mode!r}, got {parsed.reference_mode!r}"
            )
        normalized_reason = str(reason).strip()
        if not normalized_reason:
            raise ValueError("intent change reason must be non-empty")
        with self._lock:
            previous_intent = self._intent
            previous_history = list(self._intent_history)
            event = IntentChangeRecord(
                event_id=f"intent-{len(self._intent_history) + 1:06d}",
                intent=parsed,
                previous_intent_digest=None if previous_intent is None else previous_intent.digest(),
                reason=normalized_reason,
                history_cursor=self.history_cursor,
            )
            self._intent = parsed
            self._intent_history.append(event)
            try:
                self._write_checkpoint(self._checkpoint_path)
            except Exception:
                self._intent = previous_intent
                self._intent_history = previous_history
                raise
            return event

    def _inspection_record(self, inspection_id: str) -> dict[str, Any]:
        requested = str(inspection_id).strip()
        for record in self._inspection_history:
            if str(record.get("inspection_id")) == requested:
                return deepcopy(record)
        raise ValueError(f"unknown inspection_id: {requested}")

    def record_residual(
        self,
        residual: ResidualRecord | None = None,
        **fields: Any,
    ) -> str:
        """Anchor one Agent-selected residual to the current inspection snapshot.

        Pass a ``ResidualRecord`` or its fields.  When fields are supplied, the
        before-state digest is derived from ``before_inspection_id`` rather than trusted
        from the caller.  Recording a concern after the drawing has already changed is
        rejected as stale.
        """

        if residual is not None and fields:
            raise TypeError("record_residual accepts a ResidualRecord or keyword fields, not both")
        with self._lock:
            if residual is None:
                values = dict(fields)
                before_id = values.get("before_inspection_id")
                if before_id is None:
                    raise TypeError("record_residual requires before_inspection_id")
                before = self._inspection_record(str(before_id))
                values.setdefault("residual_id", f"residual-{len(self._residuals) + 1:04d}")
                values["before_drawing_state_hash"] = before["drawing_state_hash"]
                values.setdefault("before_history_cursor", self.history_cursor)
                residual = ResidualRecord(**values)
            if not isinstance(residual, ResidualRecord):
                raise TypeError("record_residual requires a ResidualRecord")
            if residual.status != "open":
                raise ValueError("only open residuals can be recorded")
            before = self._inspection_record(residual.before_inspection_id)
            if before["drawing_state_hash"] != residual.before_drawing_state_hash:
                raise ValueError("residual before evidence digest does not match inspection")
            if (self.drawing_state_hash() != residual.before_drawing_state_hash
                    or before.get("history_cursor") != self.history_cursor):
                raise ValueError("residual evidence is stale; inspect the current drawing first")
            # Typed ResidualRecord inputs may omit the cursor (default zero).
            # The matched inspection supplies its authoritative lower bound.
            residual = replace(residual, before_history_cursor=self.history_cursor)
            if residual.observation_id not in {record["observation_id"] for record in self._observations}:
                raise ValueError(f"unknown observation_id: {residual.observation_id}")
            if any(record.get("residual_id") == residual.residual_id for record in self._residuals):
                raise ValueError(f"duplicate residual_id: {residual.residual_id}")
            payload = residual.to_dict()
            self._residuals.append(payload)
            try:
                self._write_checkpoint(self._checkpoint_path)
            except Exception:
                self._residuals.pop()
                raise
            return residual.residual_id

    def record_correction(
        self,
        residual_id: str,
        *,
        action_ids: Iterable[str],
        after_inspection_id: str,
        rationale: str,
        decision: str = "keep",
        correction_id: str | None = None,
    ) -> CorrectionRecord:
        """Bind explicit history actions to fresh after-inspection evidence.

        ``decision="revise"`` records an attempt while leaving the residual open.  The
        default ``keep`` marks it resolved only after the Agent supplies a current
        inspection whose digest differs from the before snapshot.
        """

        requested = str(residual_id).strip()
        with self._lock:
            index = next(
                (i for i, record in enumerate(self._residuals) if record.get("residual_id") == requested),
                None,
            )
            if index is None:
                raise ValueError(f"unknown residual_id: {requested}")
            residual = ResidualRecord.from_dict(self._residuals[index])
            if residual.status != "open":
                raise ValueError(f"residual is already resolved: {requested}")
            before = self._inspection_record(residual.before_inspection_id)
            after = self._inspection_record(after_inspection_id)
            if before["drawing_state_hash"] != residual.before_drawing_state_hash:
                raise ValueError("residual before inspection no longer matches its record")
            start = max(residual.before_history_cursor, int(before.get("history_cursor") or 0))
            end = after.get("history_cursor")
            if self.drawing_state_hash() != after["drawing_state_hash"] or end != self.history_cursor:
                raise ValueError("after inspection is stale; inspect the current drawing first")
            if after["drawing_state_hash"] == residual.before_drawing_state_hash:
                raise ValueError("correction requires a changed after drawing state")

            requested_actions = (action_ids,) if isinstance(action_ids, str) else tuple(action_ids)
            actions: dict[str, tuple[int, Any]] = {}
            stroke_refs: dict[str, list[tuple[int, str]]] = {}
            for position, action in enumerate(self._agent.history.actions):
                action_id = str((action.provenance or {}).get("action_id", "")).strip()
                if not action_id:
                    continue
                actions[action_id] = (position, action)
                # History actions use the target/source id at the payload level
                # and may assign a fresh generated id to the nested stroke.  Both
                # are useful caller references; the cursor filter below prevents
                # a pre-residual source stroke from being selected accidentally.
                stroke_ids = []
                payload_stroke_id = action.payload.get("stroke_id")
                if payload_stroke_id is not None:
                    stroke_ids.append(payload_stroke_id)
                element_id = action.payload.get("element_id")
                if element_id is not None:
                    stroke_ids.append(element_id)
                stroke = action.payload.get("stroke") or {}
                nested_stroke_id = stroke.get("stroke_id")
                if nested_stroke_id is not None:
                    stroke_ids.append(nested_stroke_id)
                for stroke_id in dict.fromkeys(str(stroke_id) for stroke_id in stroke_ids):
                    stroke_refs.setdefault(stroke_id, []).append((position, action_id))
            normalized_actions: list[str] = []
            for requested_action in requested_actions:
                requested_id = str(requested_action).strip()
                if not requested_id:
                    raise ValueError("correction action_ids must be non-empty")
                action_id = requested_id
                candidates = stroke_refs.get(requested_id, ())
                eligible = [item for item in candidates if start <= item[0] < end]
                # Construction marks are themselves action IDs.  Once that
                # mark has been revised, prefer the latest eligible action
                # carrying the same target stroke instead of rejecting the
                # original pre-residual action as stale.
                if action_id not in actions or (
                    actions[action_id][0] < start and eligible
                ):
                    if eligible:
                        action_id = eligible[-1][1]
                if action_id not in actions:
                    raise ValueError(f"correction references unknown action_id: {requested_id}")
                normalized_actions.append(action_id)
                position, action = actions[action_id]
                if position < start:
                    raise ValueError(f"correction action predates residual: {requested_id}")
                if position >= end:
                    raise ValueError(f"correction action follows inspection: {requested_id}")
                provenance = action.provenance or {}
                action_observation = provenance.get("observation_id")
                if action_observation != residual.observation_id:
                    raise ValueError(f"correction action observation mismatch: {requested_id}")
                if action.action in {"stroke.soft_lift", "stroke.delete"}:
                    eraser_reason = str(provenance.get("reason") or "").strip()
                    if not eraser_reason:
                        raise ValueError(
                            f"correction eraser action requires reason provenance: {requested_id}"
                        )
            if len(set(normalized_actions)) != len(normalized_actions):
                raise ValueError("correction action_ids must be unique")

            correction = CorrectionRecord(
                correction_id=correction_id or f"correction-{len(self._corrections) + 1:04d}",
                residual_id=residual.residual_id,
                observation_id=residual.observation_id,
                before_inspection_id=residual.before_inspection_id,
                before_drawing_state_hash=residual.before_drawing_state_hash,
                before_history_cursor=residual.before_history_cursor,
                action_ids=tuple(normalized_actions),
                after_inspection_id=str(after_inspection_id),
                after_drawing_state_hash=after["drawing_state_hash"],
                decision=decision,
                rationale=rationale,
            )
            if any(record.get("correction_id") == correction.correction_id for record in self._corrections):
                raise ValueError(f"duplicate correction_id: {correction.correction_id}")
            updated = residual
            if correction.decision == "keep":
                updated = replace(
                    residual,
                    status="resolved",
                    after_inspection_id=correction.after_inspection_id,
                    after_drawing_state_hash=correction.after_drawing_state_hash,
                )
            before_residuals = deepcopy(self._residuals)
            before_corrections = deepcopy(self._corrections)
            self._residuals[index] = updated.to_dict()
            self._corrections.append(correction.to_dict())
            try:
                self._write_checkpoint(self._checkpoint_path)
            except Exception:
                self._residuals = before_residuals
                self._corrections = before_corrections
                raise
            return correction

    def resolve_residual(
        self,
        residual_id: str,
        *,
        action_ids: Iterable[str],
        after_inspection_id: str,
        rationale: str,
        correction_id: str | None = None,
    ) -> CorrectionRecord:
        """Resolve a residual after the Agent accepts fresh visual evidence."""

        return self.record_correction(
            residual_id,
            action_ids=action_ids,
            after_inspection_id=after_inspection_id,
            rationale=rationale,
            decision="keep",
            correction_id=correction_id,
        )

    def inspect(
        self,
        *,
        registration: Registration | None = None,
        rois: Sequence[Any] = (),
        subject_dim: float = 0.35,
        grid: Any = None,
        guides: Sequence[Any] = (),
        measurements: Sequence[Any] = (),
        out_dir: str | Path | None = None,
        supersample: int = 3,
        mode: str | None = None,
        escalation_reason: str | None = None,
    ) -> InspectionSheet:
        """Render and inspect one authoritative snapshot atomically.

        The method intentionally has no ``drawing`` or ``drawing_state_hash``
        parameter. Both are produced from the same snapshot under the session
        lock, then handed to the single B02+B03 inspection implementation.
        """

        with self._lock:
            self._assert_subject_current()
            if self._intent is not None and not any(
                    record.history_cursor <= self.history_cursor
                    and record.intent_digest == self._intent.digest() for record in self._intent_history):
                raise ValueError("current intent was selected later in retained history; "
                                 "redo or explicitly set_intent at this cursor before inspection")
            roi_values = tuple(rois)
            guide_values = tuple(guides)
            measurement_values = tuple(measurements)
            if not self.has_reference and (
                registration is not None
                or roi_values
                or grid not in (None, False)
                or guide_values
                or measurement_values
                or float(subject_dim) != 0.35
            ):
                raise ReferenceUnavailableError(
                    "subject registration, overlay controls, subject-space ROIs, guides, "
                    "and measurements require a readable reference; use drawing-only "
                    "inspection for this subjectless session"
                )
            evidence_policy = EvidencePolicy.from_inputs(
                mode=mode,
                rois=roi_values,
                guides=guide_values,
                measurements=measurement_values,
                grid=grid,
                escalation_reason=escalation_reason,
            )
            inspection_started = time.perf_counter()
            snapshot = self._snapshot()
            if out_dir is None:
                destination = self.output_dir / "inspections"
            else:
                requested_output = Path(out_dir)
                destination = requested_output if requested_output.is_absolute() else self.output_dir / requested_output
            _portable_artifact(destination, self.output_dir)
            destination.mkdir(parents=True, exist_ok=True)
            inspection_id = self._next_inspection_id(destination)
            final_dir = destination / inspection_id
            temporary_dir = destination / f".{inspection_id}.{uuid.uuid4().hex}.tmp"
            temporary_dir.mkdir(parents=True, exist_ok=False)
            raw_path = temporary_dir / "raw_drawing.png"
            if self.has_reference and registration is None:
                subject_path = self.require_reference("inspection registration")
                if (self.width, self.height) != _subject_size(subject_path):
                    shutil.rmtree(temporary_dir)
                    raise ValueError("registration is required when subject and canvas sizes differ; "
                                     "use Registration.fit(subject_size, canvas_size, mode='contain') "
                                     "or an explicit observed mapping")
                registration = Registration.identity((self.width, self.height))
            try:
                profile = self._require_render_profile()
                renderer_kwargs = profile.renderer_kwargs()
                renderer_kwargs["supersample"] = int(supersample)
                # Registration/ROI/measurement geometry is defined in canvas-pixel space;
                # the inspection sheet always renders at 1x regardless of output_scale.
                renderer_kwargs["scale"] = 1
                render(profile.prepared_ir(snapshot), raw_path, **renderer_kwargs)
                sheet = InspectionSheet.create(
                    subject=self.subject,
                    drawing=raw_path,
                    drawing_ir=snapshot,
                    registration=registration,
                    rois=roi_values,
                    subject_dim=subject_dim,
                    grid=grid,
                    guides=guide_values,
                    measurements=measurement_values,
                    evidence_policy=evidence_policy.to_dict(),
                    reference_authority={
                        "mode": self._reference_authority.mode,
                        "digest": self._reference_authority.digest(),
                    },
                    out_dir=temporary_dir,
                )
                os.replace(temporary_dir, final_dir)
                sheet = replace(sheet, drawing=final_dir / "raw_drawing.png")
            except Exception:
                if temporary_dir.exists():
                    shutil.rmtree(temporary_dir)
                raise

            relative_manifest = _portable_artifact(final_dir / "inspection.json", self.output_dir)
            before_history = deepcopy(self._inspection_history)
            before_telemetry = self._evidence_telemetry
            self._inspection_history.append({
                "inspection_id": inspection_id,
                "manifest": relative_manifest,
                "drawing_state_hash": sheet.drawing_state_hash,
                "drawing_artifact_sha256": sheet.drawing_artifact_sha256,
                "history_cursor": self.history_cursor,
                "intent_digest": None if self._intent is None else self._intent.digest(),
                "reference_authority_digest": self._reference_authority.digest(),
            })
            inspection_manifest = json.loads(
                (final_dir / "inspection.json").read_text(encoding="utf-8")
            )
            artifact_names = tuple((inspection_manifest.get("artifacts") or {}).values())
            self._evidence_telemetry = self._evidence_telemetry.after_inspection(
                artifact_count=len(artifact_names),
                visual_artifact_count=sum(
                    str(name).lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
                    for name in artifact_names
                ),
                elapsed_seconds=time.perf_counter() - inspection_started,
            )
            try:
                self._write_checkpoint(self._checkpoint_path)
            except Exception:
                self._inspection_history = before_history
                self._evidence_telemetry = before_telemetry
                if final_dir.exists():
                    shutil.rmtree(final_dir)
                raise
            return sheet

    def record_evidence_read(
        self,
        inspection_id: str,
        *,
        artifact: str = "inspection_sheet.png",
    ) -> EvidenceReadRecord:
        """Record one readable artifact access and mark stale snapshots explicitly.

        Reads are observational only: an artifact from an older drawing state is
        accepted, but its event is marked ``stale`` so callers cannot mistake it
        for current evidence.
        """

        with self._lock:
            record = self._inspection_record(inspection_id)
            manifest_path = (self.output_dir / str(record["manifest"])).resolve()
            root = self.output_dir.resolve()
            try:
                manifest_path.relative_to(root)
            except ValueError as exc:
                raise ValueError("evidence unreadable: inspection manifest escapes output directory") from exc
            if not manifest_path.is_file():
                raise FileNotFoundError(f"evidence unreadable: {manifest_path}")
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception as exc:
                raise ValueError(f"evidence unreadable: {manifest_path}") from exc
            artifacts = manifest.get("artifacts") or {}
            requested = str(artifact).strip()
            if not requested:
                raise ValueError("evidence unreadable: artifact must be non-empty")
            if requested in artifacts:
                artifact_key = requested
            else:
                matching = [key for key, value in artifacts.items() if str(value) == requested]
                if len(matching) != 1:
                    raise ValueError(f"evidence unreadable: unknown artifact {requested!r}")
                artifact_key = str(matching[0])
            filename = str(artifacts[artifact_key])
            if not filename or Path(filename).is_absolute() or any(part in {"", ".", ".."} for part in Path(filename).parts):
                raise ValueError("evidence unreadable: artifact path is not confined to immutable inspection")
            artifact_path = (manifest_path.parent / filename).resolve()
            try:
                artifact_path.relative_to(manifest_path.parent.resolve())
            except ValueError as exc:
                raise ValueError("evidence unreadable: artifact escapes immutable inspection") from exc
            if not artifact_path.is_file() or artifact_path.stat().st_size <= 0:
                raise FileNotFoundError(f"evidence unreadable: {artifact_path}")
            try:
                if artifact_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                    with Image.open(artifact_path) as image:
                        image.verify()
                elif artifact_path.suffix.lower() == ".json":
                    json.loads(artifact_path.read_text(encoding="utf-8"))
                else:
                    artifact_path.read_bytes()
            except Exception as exc:
                raise ValueError(f"evidence unreadable: {artifact_path}") from exc

            inspection_hash = str(record["drawing_state_hash"])
            current_hash = self.drawing_state_hash()
            event = EvidenceReadRecord(
                event_id=f"evidence-read-{len(self._evidence_telemetry.read_events) + 1:06d}",
                inspection_id=str(record["inspection_id"]),
                artifact=artifact_key,
                stale=inspection_hash != current_hash,
                inspection_drawing_state_hash=inspection_hash,
                current_drawing_state_hash=current_hash,
            )
            before_telemetry = self._evidence_telemetry
            self._evidence_telemetry = self._evidence_telemetry.with_read(event)
            try:
                self._write_checkpoint(self._checkpoint_path)
            except Exception:
                self._evidence_telemetry = before_telemetry
                raise
            return event

    def _next_inspection_id(self, destination: Path) -> str:
        ids = [
            int(record["inspection_id"])
            for record in self._inspection_history
            if str(record.get("inspection_id", "")).isdigit()
        ]
        candidate = max(ids, default=0) + 1
        while (destination / f"{candidate:06d}").exists():
            candidate += 1
        return f"{candidate:06d}"

    def finish(
        self,
        metadata: Mapping[str, Any] | None = None,
        *,
        final_inspection_id: str | None = None,
        rationale: str | None = None,
        accepted_limitations: Sequence[str] = (),
        unresolved_nonmaterial_notes: Sequence[str] = (),
    ) -> FinishRecord:
        """Record an Agent completion decision bound to current immutable facts.

        Completion never locks the session. Later edits or intent changes preserve this
        record as historical provenance while making ``finish_is_current`` false.
        """

        if metadata is not None:
            raise TypeError(
                "arbitrary finish metadata is no longer a completion claim; pass "
                "final_inspection_id, rationale, accepted_limitations, and "
                "unresolved_nonmaterial_notes"
            )
        if final_inspection_id is None:
            raise TypeError("finish requires final_inspection_id")
        if rationale is None:
            raise TypeError("finish requires rationale")
        with self._lock:
            if self._intent is None:
                raise ValueError("finish requires a declared DrawingIntent")
            if not self._inspection_history:
                raise ValueError("finish requires a fresh inspection")
            inspection = self._inspection_record(final_inspection_id)
            if inspection["inspection_id"] != self._inspection_history[-1]["inspection_id"]:
                raise ValueError("finish requires the latest inspection")
            snapshot = self._snapshot()
            current_hash = drawing_state_hash(snapshot)
            if inspection["drawing_state_hash"] != current_hash:
                raise ValueError("final inspection is stale; inspect the current drawing first")
            if inspection.get("history_cursor") != self.history_cursor:
                raise ValueError("final inspection history cursor is stale")
            intent_digest = self._intent.digest()
            if inspection.get("intent_digest") != intent_digest:
                raise ValueError("final inspection predates the current intent")
            # Rendered state, not the action counter: a drawing whose marks were all erased
            # has a non-zero history cursor and an empty canvas.
            if (not snapshot.strokes and not snapshot.ink_elements) or self._inspection_is_blank(inspection):
                raise ValueError("finish requires authored marks on the canvas; the canvas is blank")
            if not any(
                event.inspection_id == inspection["inspection_id"] and not event.stale
                for event in self._evidence_telemetry.read_events
            ):
                raise ValueError(
                    "finish requires record_evidence_read() for the final inspection; "
                    "generating an inspection is not the same as the Agent having read it"
                )
            open_residual_ids = tuple(
                record.residual_id
                for record in (ResidualRecord.from_dict(raw) for raw in self._residuals)
                if record.status == "open"
            )
            if open_residual_ids:
                raise ValueError(
                    "finish requires all material residuals to be resolved: "
                    + ", ".join(open_residual_ids)
                )
            if self.finish_is_current:
                raise ValueError("a current finish decision is already recorded")
            record = FinishRecord(
                record_id=f"finish-{inspection['inspection_id']}",
                intent_digest=intent_digest,
                drawing_state_hash=current_hash,
                final_inspection_id=str(inspection["inspection_id"]),
                history_cursor=self.history_cursor,
                accepted_limitations=tuple(accepted_limitations),
                unresolved_nonmaterial_notes=tuple(unresolved_nonmaterial_notes),
                rationale=rationale,
            )
            before = self._finish_record
            self._finish_record = record
            try:
                self._write_checkpoint(self._checkpoint_path)
            except Exception:
                self._finish_record = before
                raise
            return self._finish_record


def _subject_size(path: Path) -> tuple[int, int]:
    with Image.open(path) as image:
        return image.size


def _coerce_intent(value: DrawingIntent | Mapping[str, Any]) -> DrawingIntent:
    if isinstance(value, DrawingIntent):
        return value
    if isinstance(value, Mapping):
        return DrawingIntent.from_dict(value)
    raise TypeError("intent must be a DrawingIntent or mapping")


def _coerce_reference_authority(
    value: ReferenceAuthority | Mapping[str, Any] | None,
) -> ReferenceAuthority:
    if isinstance(value, ReferenceAuthority):
        return value
    if isinstance(value, Mapping):
        return ReferenceAuthority.from_dict(value)
    raise TypeError(
        "reference_authority must be supplied as a ReferenceAuthority or mapping"
    )


def _validate_reference_context(
    authority: ReferenceAuthority,
    *,
    subject: Path | None,
    subject_sha256: str | None,
    intent: DrawingIntent | None,
) -> None:
    has_subject = subject is not None
    if authority.mode == "imaginative":
        if has_subject or subject_sha256 is not None:
            raise ValueError("imaginative authority requires a subjectless session")
    else:
        if not has_subject or subject_sha256 is None:
            raise ValueError(f"{authority.mode} authority requires a readable subject")
        if authority.subject_sha256 != str(subject_sha256).lower():
            raise ValueError("reference authority subject_sha256 does not match the subject")
    if intent is None:
        if authority.mode != "observed":
            raise ValueError(f"{authority.mode} authority requires a declared DrawingIntent")
    elif intent.reference_mode != authority.mode:
        raise ValueError(
            "DrawingIntent reference_mode does not match reference authority: "
            f"{intent.reference_mode!r} != {authority.mode!r}"
        )


def _portable_artifact(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError("inspection artifacts must live under the session output directory") from exc


def _relative_reference(path: Path, base: Path) -> str:
    """Return a portable relative reference for a checkpoint-owned path."""

    return Path(os.path.relpath(Path(path).resolve(), Path(base).resolve())).as_posix()


__all__ = ["DrawingSession", "SESSION_SCHEMA"]

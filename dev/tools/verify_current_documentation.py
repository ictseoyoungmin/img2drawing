#!/usr/bin/env python3
"""Verify current-facing documentation against generic release and package authority."""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLANNING = ROOT / "dev" / "planning" / "vnext"
RELEASE = ROOT / "dev" / "release" / "vnext"
PUBLISH = ROOT / "dev" / "release" / "publish"
DEVELOPMENT = ROOT / "dev" / "release" / "development"
PACKAGE = ROOT / "skills" / "img2drawing"
STABLE_VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")


def _text(path: Path) -> str:
    assert path.is_file(), f"missing current-facing document: {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def _json(path: Path) -> dict:
    value = json.loads(_text(path))
    assert isinstance(value, dict), path
    return value


def _package_version() -> str:
    text = _text(PACKAGE / "src" / "img2drawing" / "_version.py")
    match = re.search(r'^__version__ = "([^"]+)"$', text, flags=re.MULTILINE)
    assert match, "current package version declaration missing"
    return match.group(1)


def _updated_date(text: str, name: str) -> str:
    match = re.search(r"^Updated: (\d{4}-\d{2}-\d{2})$", text, flags=re.MULTILINE)
    assert match, f"{name} must declare an Updated date"
    return match.group(1)


def _validate_publish_manifest(path: Path) -> dict:
    manifest = _json(path)
    version = path.stem.removeprefix("v")
    assert STABLE_VERSION.fullmatch(version), "publish manifests require a stable package version"
    assert manifest["schema"] == "img2drawing.release.publish.v1", path
    assert manifest["tag"] == f"v{version}", path
    assert manifest["title"] == f"img2drawing v{version}", path
    assert manifest["package_dir"] == "skills/img2drawing", path
    notes = ROOT / manifest["notes_file"]
    assert notes.is_file(), notes
    assert _text(notes).startswith(f"# img2drawing v{version}\n"), notes
    for asset in manifest.get("assets", []):
        assert (ROOT / asset).is_file(), asset
    return manifest


def validate_development_target(target: dict, version: str) -> Path:
    """Resolve explicit development authority without implying publication."""
    fields = {"schema", "package_version", "published_stable", "runtime_freeze", "publish"}
    assert set(target) == fields, "invalid development target fields"
    assert target["schema"] == "img2drawing.development_target.v1", "invalid development target schema"
    match = re.fullmatch(r"(.+)\.dev(?:0|[1-9][0-9]*)", version)
    assert match and STABLE_VERSION.fullmatch(match.group(1)), "explicit development version required"
    assert target["package_version"] == version, "development package version mismatch"
    stable = target["published_stable"]
    assert isinstance(stable, str) and STABLE_VERSION.fullmatch(stable), "published stable must be stable"
    assert tuple(map(int, stable.split("."))) < tuple(map(int, match.group(1).split("."))), (
        "development target must follow published stable"
    )
    assert target["publish"] is False, "development target cannot authorize publication"
    assert not (PUBLISH / f"v{version}.json").exists(), "development version cannot have a publish manifest"
    relative = target["runtime_freeze"]
    assert isinstance(relative, str), "development contract path required"
    path = Path(relative)
    assert not path.is_absolute() and ".." not in path.parts, "invalid development contract path"
    path = (ROOT / path).resolve()
    assert path.parent == DEVELOPMENT.resolve() and path.name.startswith("CONTRACT_FREEZE"), (
        "development contract must be separate from published freezes"
    )
    assert path.suffix == ".json" and path.is_file(), "development contract is missing"
    frozen = _json(path)
    assert frozen.get("schema") == "img2drawing.development_contract.v1", "invalid development contract schema"
    assert frozen.get("package_version") == version, "development contract version mismatch"
    assert frozen.get("publication_status") == "development-only-not-published", (
        "development contract publication status mismatch"
    )
    return path


def release_context(version: str | None = None) -> dict:
    """Select source and published authorities; only current contracts match live code."""
    version = _package_version() if version is None else version
    development = None
    if STABLE_VERSION.fullmatch(version):
        stable = version
        runtime_freezes = None
    else:
        target_path = DEVELOPMENT / f"v{version}.json"
        assert target_path.is_file(), f"nonstable package version {version} requires explicit development metadata"
        development = _json(target_path)
        runtime_freezes = (validate_development_target(development, version),)
        stable = development["published_stable"]
    manifest_path = PUBLISH / f"v{stable}.json"
    assert manifest_path.is_file(), f"stable package version {stable} requires dev/release/publish/v{stable}.json"
    manifest = _validate_publish_manifest(manifest_path)
    stable_freezes = tuple(ROOT / asset for asset in manifest.get("assets", [])
                          if Path(asset).name.startswith("CONTRACT_FREEZE"))
    assert stable_freezes, "current stable release must attach a contract freeze"
    for path in stable_freezes:
        assert _json(path)["package_version"] == stable, "published freeze version mismatch"
    return {"package_version": version, "published_stable": stable, "manifest": manifest,
            "runtime_freezes": stable_freezes if runtime_freezes is None else runtime_freezes,
            "development": development}


def verify_readme_scope(text: str) -> None:
    """Keep the public entry page separate from the release ledger."""
    assert len(text.encode("utf-8")) <= 6500, "README exceeds the public introduction budget"
    headings = re.findall(r"^#{1,6}\s+([^\n]+)", text, flags=re.MULTILINE)
    version_heading = re.compile(r"\bv?\d+\.\d+\.\d+(?:[a-z]+\d*)?\b", re.IGNORECASE)
    assert not any(version_heading.search(h) for h in headings), (
        "move version-specific README sections to CHANGELOG.md or docs/releases/"
    )
    assert "[Changelog](CHANGELOG.md)" in text, "README must link to the release ledger"
    assert "(https://github.com/ictseoyoungmin/img2drawing/releases)" in text, (
        "README must link to the release index"
    )


def verify_runtime_freeze(freeze: dict) -> None:
    """Check the current freeze against live public authority, not a plausible-looking hash."""
    import img2drawing
    from img2drawing import RenderProfile

    frozen = freeze["canonical_render_profile"]
    live = RenderProfile.canonical(frozen["canvas_width"], frozen["canvas_height"]).to_dict()
    assert frozen == live, "canonical render profile drift"
    authority = freeze["renderer_authority"]
    assert authority["current"] == f'{live["renderer_id"]}/{live["renderer_version"]}', (
        "renderer identity drift"
    )
    assert authority["current_contract_digest"] == live["renderer_contract_digest"], (
        "renderer digest drift"
    )
    assert sorted(freeze["root_exports"]) == sorted(img2drawing.__all__), "root export drift"

    # Older freezes predate these opt-in contracts and intentionally retain their
    # original surface. A new mixed freeze must bind all three public selections.
    release = re.match(r"^(\d+)\.(\d+)(?:\.|$)", freeze["package_version"])
    assert release, "invalid freeze package version"
    if tuple(map(int, release.groups())) >= (1, 4):
        assert "mixed_media" in freeze, "mixed-media authority missing from release freeze"
        from img2drawing.render.artifact import RENDER_ARTIFACT_SCHEMA

        assert freeze.get("persisted_schemas", {}).get("render_artifact") == RENDER_ARTIFACT_SCHEMA, (
            "render artifact schema drift"
        )
    if "mixed_media" in freeze:
        from img2drawing import DrawingSession, authoring

        width, height = frozen["canvas_width"], frozen["canvas_height"]
        profiles = (
            RenderProfile.mixed_media(width, height, styled_paths=False),
            RenderProfile.mixed_media(width, height, screentones=False),
            RenderProfile.mixed_media(width, height),
        )
        assert freeze["mixed_media"] == {
            "default_profile": profiles[-1].renderer_version,
            "profiles": {profile.renderer_version: profile.to_dict() for profile in profiles},
        }, "mixed render profile drift"
        assert sorted(freeze["authoring_exports"]) == sorted(authoring.__all__), "authoring export drift"
        members = sorted(name for name in dir(DrawingSession) if not name.startswith("_"))
        assert sorted(freeze["drawing_session_members"]) == members, "session surface drift"

    if tuple(map(int, release.groups())) >= (1, 5):
        from img2drawing.core.layers import LAYER_DOCUMENT_SCHEMA, LAYER_ACTION_SCHEMA, LAYER_ACTION_KINDS
        from img2drawing.render.document import DOCUMENT_COMPOSITING_CONTRACT
        from img2drawing.render.layer_export import LAYER_EXPORT_SCHEMA
        from img2drawing.runtime import runtime_capabilities

        assert "document_layers" in freeze, "document layer authority missing from current contract"
        layers = freeze["document_layers"]
        assert isinstance(layers, dict) and set(layers) == {
            "schemas", "action_kinds", "compositing_contract", "compositing_contract_digest",
            "runtime_capabilities",
        }, "document layer authority fields drift"
        assert layers.get("schemas") == {
            "layer_document": LAYER_DOCUMENT_SCHEMA,
            "layer_action": LAYER_ACTION_SCHEMA,
            "layer_export": LAYER_EXPORT_SCHEMA,
        }, "document layer schema drift"
        assert layers.get("action_kinds") == sorted(LAYER_ACTION_KINDS), "document layer action drift"
        assert layers.get("compositing_contract") == DOCUMENT_COMPOSITING_CONTRACT.to_dict(), (
            "document compositing contract drift"
        )
        assert layers.get("compositing_contract_digest") == DOCUMENT_COMPOSITING_CONTRACT.digest(), (
            "document compositing digest drift"
        )
        assert freeze.get("runtime_capabilities") == runtime_capabilities().to_dict(), (
            "default runtime capability drift"
        )
        assert layers.get("runtime_capabilities") == runtime_capabilities(layered=True).to_dict(), (
            "layered runtime capability drift"
        )


    if tuple(map(int, release.groups())) >= (1, 6):
        from img2drawing import inspection, observation, session

        for module in (inspection, observation, session):
            field = module.__name__.split(".")[-1] + "_exports"
            assert freeze.get(field) == sorted(module.__all__), f"{field} drift"


def main() -> None:
    assert not (ROOT / "GATES.md").exists(), "retired root GATES.md reappeared"
    assert not (ROOT / "HANDOFF.md").exists(), "retired root HANDOFF.md reappeared"

    context = release_context()
    version = context["package_version"]
    stable = context["published_stable"]
    current_manifest = context["manifest"]
    root_readme = _text(ROOT / "README.md")
    verify_readme_scope(root_readme)
    changelog = _text(ROOT / "CHANGELOG.md")
    planning_readme = _text(PLANNING / "README.md")
    status = _text(PLANNING / "STATUS.md")
    roadmap = _text(PLANNING / "ROADMAP.md")
    contract = _text(PLANNING / "CONTRACT.md")
    attention_plan = _text(PLANNING / "INSTRUCTION_GRAPH_ATTENTION_ARCHITECTURE_PLAN.md")

    assert _updated_date(status, "STATUS.md") == _updated_date(roadmap, "ROADMAP.md")
    assert "canonical point-in-time development status" in status
    assert "canonical **point-in-time current-state authority**" in roadmap
    assert "does not create a second current-state truth" in roadmap
    assert "Status: Slice A CLOSED · Slice B CLOSED · Slice C CLOSED · Slice D CLOSED · Slice E CLOSED" in attention_plan

    # Every retained publish record is internally self-consistent and immutable by version.
    manifests = sorted(PUBLISH.glob("v*.json"))
    assert manifests, "no release publish manifests"
    for manifest_path in manifests:
        _validate_publish_manifest(manifest_path)

    assert f"**Current stable: v{stable}**" in root_readme
    assert f"version-v{stable}-" in root_readme
    assert f"## v{stable} —" in changelog
    assert (
        f"PUBLISHED STABLE:   v{stable}" in status
        or (context["development"] is None and f"SELECTED RELEASE:   v{stable}" in status)
    ), "STATUS.md release authority must match the published stable version"
    assert f"CURRENT SOURCE:     {version}" in status
    assert f"PACKAGE VERSION:    {version}" in status
    assert f"v{stable}" in roadmap
    assert f"GitHub Release v{stable}" in planning_readme
    assert f"v{stable} is the latest published stable" in contract
    if context["development"] is not None:
        target = version.split(".dev", 1)[0]
        assert f"## Unreleased — v{target}" in changelog, "development changes require an unreleased section"
        assert f"**Current stable: v{version}**" not in root_readme
        assert f"v{target} is the latest published stable" not in contract

    codex = _json(ROOT / ".codex-plugin" / "plugin.json")
    claude = _json(ROOT / ".claude-plugin" / "plugin.json")
    assert codex["version"] == version
    assert claude["version"] == version

    for freeze_path in context["runtime_freezes"]:
        freeze = _json(freeze_path)
        assert freeze["package_version"] == version
        assert freeze["canonical_render_profile"]["renderer_id"] == "img2drawing-pencil"
        assert str(freeze["canonical_render_profile"]["renderer_version"]) == "11"
        verify_runtime_freeze(freeze)
        from img2drawing.runtime import runtime_capabilities

        capabilities = runtime_capabilities()
        if tuple(map(int, version.split(".")[:2])) < (1, 5):
            assert freeze.get("runtime_capabilities") == {
                "schema": capabilities.schema,
                "authoring_operations": list(capabilities.authoring_operations),
                "output_operations": list(capabilities.output_operations),
                "compatibility_alias": "supported_authoring_operations -> supported_operations",
            }
        assert capabilities.supported_authoring_operations == capabilities.supported_operations

    # Historical release authority remains present and version-specific.
    for required in (
        RELEASE / "CONTRACT_FREEZE.json",
        RELEASE / "CONTRACT_FREEZE_V1_0_3.json",
        RELEASE / "CONTRACT_FREEZE_V1_1_0.json",
        PUBLISH / "v1.0.3.json",
        PUBLISH / "v1.1.0.json",
    ):
        assert required.is_file(), required

    # The accepted visual-proof limit remains explicit; maintenance must not inflate it.
    assert "S03 CAMPAIGN:      PASS / USER_ACCEPTED" in status
    assert "class runs remain NOT_RUN" in status
    assert "S03 fresh-worker visual dogfood" in roadmap
    assert "no class-level PASS claimed" in roadmap

    # Current control-plane text must not regress to superseded release sequencing.
    for marker in (
        "ACTIVE BOTTLENECK:  S07",
        "S07 mechanical release validation                       ACTIVE",
        "Current stable: v1.0.3",
        "CURRENT SOURCE:     1.0.4rc1",
        "RC CANDIDATE:       1.0.4rc1",
        "RC IN MAIN:         1.0.4rc1",
    ):
        assert marker not in status + "\n" + roadmap + "\n" + root_readme, marker

    workflow = _text(ROOT / ".github" / "workflows" / "ci.yml")
    assert "verify_package_boundary.py" in workflow
    assert "verify_vnext_b17.py" not in workflow
    assert "refs/heads/release/1.0.3-rc" not in workflow
    assert "refs/heads/release/1.0.3-stable" not in workflow

    # The release notes named by the current manifest are the human-facing release authority.
    notes = _text(ROOT / current_manifest["notes_file"])
    assert re.search(r"^Release date: \d{4}-\d{2}-\d{2}$", notes, flags=re.MULTILINE), "release notes must declare an ISO date"
    assert "img2drawing-pencil / 11" in notes
    assert "renderer pixels" in notes.lower() or "pixel" in notes.lower()

    print(f"CURRENT_DOCUMENTATION_CONSISTENCY_PASS (source={version}, stable={stable})")


if __name__ == "__main__":
    main()

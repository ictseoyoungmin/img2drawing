<div align="center">
  <img src="skills/img2drawing/assets/icon.svg" width="88" height="88" alt="img2drawing icon">
  <h1>img2drawing</h1>
  <p><strong>From observation to explicit, editable pencil and ink marks.</strong></p>
  <p>
    <a href="https://github.com/ictseoyoungmin/img2drawing/releases/latest"><img src="https://img.shields.io/badge/version-v1.5.1-6f5a46" alt="Version v1.5.1"></a>
    <a href="https://github.com/ictseoyoungmin/img2drawing/actions/workflows/ci.yml"><img src="https://github.com/ictseoyoungmin/img2drawing/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
    <img src="https://img.shields.io/badge/python-3.10%2B-3776AB" alt="Python 3.10+">
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-59636e" alt="Apache 2.0"></a>
  </p>

**Current stable: v1.5.1** · [Releases](https://github.com/ictseoyoungmin/img2drawing/releases) · [Release notes](docs/releases/v1.5.1.md) · [Changelog](CHANGELOG.md)

[Demo](#drawing-in-action) · [Capabilities](#what-it-does) · [Install](#install) · [Quickstart](#quickstart) · [Showcase](showcase/README.md)

</div>

An Agent Skill and Python drawing runtime for Claude Code, Codex, and other skill-capable agents.
Instead of requesting a finished image from a generator, the agent observes a subject, authors
explicit strokes, inspects the canvas, and corrects visible mismatches.

## Drawing in action

<p align="center">
  <img src="docs/media/img2drawing-1.5.0.gif" width="100%" alt="Three-panel timelapse: 01 GPT-6.2 (xhigh) pencil, 02 PENCIL CROQUIS GPT-6.2 (high), 03 MANGA INK GPT-6.2 (high)">
  <br>
  <sub><b>01</b> Pencil tonal study (GPT-6.2 xhigh) · <b>02</b> Pencil croquis (GPT-6.2 high) · <b>03</b> Manga ink (GPT-6.2 high)</sub>
</p>

<table>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="docs/media/hand-line-studies.gif" width="100%" alt="Hand line studies">
      <br><sub><b>Hand line studies</b> — early lines to finished contours</sub>
    </td>
    <td width="50%" align="center" valign="top">
      <a href="showcase/entries/croquis-sniper-girl-astra-v1/README.md"><img src="showcase/entries/croquis-sniper-girl-astra-v1/ref-vs-drawing.jpg" width="100%" alt="Observed croquis: reference and drawing"></a>
      <br><sub><b>Observed croquis</b> — <a href="showcase/entries/croquis-sniper-girl-astra-v1/README.md">Breakdown</a> · <a href="showcase/entries/croquis-sniper-girl-astra-v1/timelapse.gif">Timelapse GIF</a> · <a href="showcase/README.md">Showcase</a></sub>
    </td>
  </tr>
</table>

<p align="center"><sub>Curated examples, not a guarantee of quality across all subjects or agents.</sub></p>

## What it does

> **Croquis economizes marks, not observed geometry.**
> The agent owns artistic decisions; the runtime supplies authoring, editing, and inspection tools.

| Area | Capability |
|---|---|
| **Observation** | Establish proportions, orientation, silhouette, and form from a reference or declared goals. |
| **Pencil (default)** | Explicit lines, curves, and tonal marks with pressure, width, grade, and opacity—no auto-fills. |
| **Ink & tone (opt-in)** | G-pen, fineliner, wet ink, closed-contour black/white areas, and dot screentone—no tracing. |
| **Layers & edits (opt-in)** | Named paint layers, isolated groups, locks, opacity, ordering, and guarded multi-material transforms. |
| **Review & correction** | Compare against the reference, revise or undo/redo actions, and retire provisional construction. |
| **History & export** | Canonical PNG, end-to-end GIF replay, and transparent layer PNG / OpenRaster with native checkpoints. |

> [!NOTE]
> Pencil is the default; enable mixed tools and layers (`Normal` blend mode) when needed. External
> raster edits stay separate from native strokes—see [exchange notes](docs/releases/v1.5.0.md) for
> Krita exchange measurements and limits.

## Install

Requires **Python 3.10+**. **FFmpeg** is optional for fast GIF timelapse export.

```bash
# Agent Skill (Claude Code / Codex)
npx skills add ictseoyoungmin/img2drawing --skill img2drawing --agent claude-code
npx skills add ictseoyoungmin/img2drawing --skill img2drawing --agent codex

# Python runtime
python -m pip install skills/img2drawing/
```

<details>
<summary>Manual install and packaged releases</summary>

- **Manual skill install:** copy [skills/img2drawing/](skills/img2drawing/) into your agent's skills directory.
- **Packaged releases:** see [GitHub Releases](https://github.com/ictseoyoungmin/img2drawing/releases/latest) (on Windows, prefer a short extraction path).

</details>

## Quickstart

Prompt your agent with a reference and drawing goal:

> Read the img2drawing skill. Draw the attached reference with explicit pencil strokes.
> Establish the pose and major forms first, inspect and correct the drawing, and export
> the final PNG and full drawing timelapse. Do not use image generation or tracing.

Or use the Python runtime directly:

```python
from img2drawing import DrawingIntent, DrawingSession

intent = DrawingIntent(drawing_mode="croquis", finish_intent="subject")
session = DrawingSession.create(subject="subject.png", output_dir="out", intent=intent)

# After drawing and inspection
session.render_final("out/final.png")
plan = session.render_profile.estimate_timelapse(session.history_cursor, every_n=4)
print(plan)
if plan["within_budget"]:
    session.export_timelapse("out/timelapse", every_n=4)
```

See [SKILL.md](skills/img2drawing/SKILL.md), [API](skills/img2drawing/references/api/public-surface.md),
[layers](skills/img2drawing/references/api/layers-and-exchange.md) and
[large-page replay budgets](skills/img2drawing/references/output/render-profile-and-replay.md).

## Project structure

| Path | Contents |
|---|---|
| [`skills/img2drawing/`](skills/img2drawing/) | Deployable skill, runtime, and drawing guidance |
| [`docs/media/`](docs/media/) | README demonstration media |
| [`docs/releases/`](docs/releases/) | Detailed release notes |
| [`showcase/`](showcase/) | Curated results |
| [`dev/`](dev/) | Tests, benchmarks, and development tooling |
| [`CHANGELOG.md`](CHANGELOG.md) | Public version history |

## Development

[Release notes](docs/releases/) · [Status](dev/planning/vnext/STATUS.md) · [Roadmap](dev/planning/vnext/ROADMAP.md)

Keep private references and generated outputs outside the repository.

## License

[Apache License 2.0](LICENSE).

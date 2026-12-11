<div align="center">
  <img src="skills/img2drawing/assets/icon.svg" width="88" height="88" alt="img2drawing icon">
  <h1>img2drawing</h1>
  <p><strong>From observation to explicit, editable pencil and ink marks.</strong></p>
  <p>
    <a href="https://github.com/ictseoyoungmin/img2drawing/releases/latest"><img src="https://img.shields.io/badge/version-v1.7.0-6f5a46" alt="Version v1.7.0"></a>
    <a href="https://github.com/ictseoyoungmin/img2drawing/actions/workflows/ci.yml"><img src="https://github.com/ictseoyoungmin/img2drawing/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
    <img src="https://img.shields.io/badge/python-3.10%2B-3776AB" alt="Python 3.10+">
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-59636e" alt="Apache 2.0"></a>
  </p>

**Current stable: v1.7.0** · [Releases](https://github.com/ictseoyoungmin/img2drawing/releases) · [Release notes](docs/releases/v1.7.0.md) · [Changelog](CHANGELOG.md)

[Demo](#drawing-in-action) · [Capabilities](#what-it-does) · [Install](#install) · [Quickstart](#quickstart) · [Showcase](showcase/README.md)

</div>

An Agent Skill and Python drawing runtime for Claude Code, Codex, and other skill-capable agents.
The agent observes a subject, draws explicit strokes, inspects the canvas, and corrects visible mismatches.

## Drawing in action

<p align="center">
  <a href="docs/media/img2drawing-1.6.0.gif"><img src="docs/media/img2drawing-1.6.0.gif" width="640" alt="Ink drawing timelapse of a seated figure with windswept hair, a dark jacket and an articulated metal hand"></a>
  <br>
  <sub><b>Ink study</b> · 1,538 drawing actions · 1195 × 1316 · <a href="docs/media/img2drawing-1.5.0.gif">Earlier pencil and ink studies</a></sub>
</p>

<table>
  <tr><th width="50%">Reference</th><th width="50%">Drawing replay</th></tr>
  <tr>
    <td><img src="docs/media/portrait.jpg" width="100%" alt="Woman with a blonde braid"></td>
    <td><img src="docs/media/portrait.gif" width="100%" alt="Graphite portrait with a revised braid"></td>
  </tr>
  <tr>
    <td><img src="docs/media/steel.jpg" width="100%" alt="Cloth over a steel bowl"></td>
    <td><img src="docs/media/steel.gif" width="100%" alt="Graphite and ink study of cloth and steel"></td>
  </tr>
  <tr>
    <td><img src="docs/media/gallery.jpg" width="100%" alt="Easel in a sunlit gallery"></td>
    <td><img src="docs/media/gallery.gif" width="100%" alt="Ink study of light and perspective"></td>
  </tr>
</table>

<sub>Generated references at left. Each replay shows authored marks, from graphite portrait to mixed media and architectural ink. The portrait includes a post-review correction. Watermarks appear only in the gallery.</sub>

<table>
  <tr>
    <td width="50%" align="center" valign="top">
      <a href="docs/media/img2drawing-1.5.0.gif"><img src="docs/media/img2drawing-1.5.0.gif" width="100%" alt="Three-panel timelapse: 01 GPT-6.2 (xhigh) pencil, 02 PENCIL CROQUIS GPT-6.2 (high), 03 MANGA INK GPT-6.2 (high)"></a>
      <br><sub><b>01</b> Pencil tonal study (GPT-6.2 xhigh) · <b>02</b> Pencil croquis (GPT-6.2 high) · <b>03</b> Manga ink (GPT-6.2 high)</sub>
    </td>
    <td width="50%" align="center" valign="top">
      <a href="showcase/entries/croquis-sniper-girl-astra-v1/README.md"><img src="showcase/entries/croquis-sniper-girl-astra-v1/ref-vs-drawing.jpg" width="100%" alt="Observed croquis: reference and drawing"></a>
      <br><sub><b>Observed croquis</b> — <a href="showcase/entries/croquis-sniper-girl-astra-v1/README.md">Breakdown</a> · <a href="showcase/entries/croquis-sniper-girl-astra-v1/timelapse.gif">Timelapse GIF</a> · <a href="showcase/README.md">Showcase</a></sub>
    </td>
  </tr>
</table>

## What it does

Observe proportions and overlaps, draw with pressure-sensitive pencil or ink, then compare up to four local edits with the reference. Inspect changes outside the selected details before applying a correction.

- **Drawing** · Graphite by default. Optional G-pen, fineliner, ink areas and dot screentone.
- **Editing** · Undo, redo, fork, transform, lock and group layers. Compare contours and tonal relationships.
- **Output** · PNG, GIF, native checkpoints, transparent layers and [OpenRaster exchange](docs/releases/v1.5.0.md).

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

## Development

[Runtime and skill](skills/img2drawing/) · [Tests and benchmarks](dev/) · [Release notes](docs/releases/) · [Status](dev/planning/vnext/STATUS.md) · [Roadmap](dev/planning/vnext/ROADMAP.md)

Keep private references and working files outside the repository.

## License

[Apache License 2.0](LICENSE).

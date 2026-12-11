"""Exercise the public pencil comparison on its self-contained swatch."""
from pathlib import Path
import re
import tempfile


def test_broad_pencil_comparison(tmp_path, monkeypatch):
    guide = (Path(__file__).resolve().parents[2] / "skills" / "img2drawing"
             / "references" / "description" / "value-edge-and-graphite.md")
    example, = re.findall(r"```python\n(# graphite-turn-comparison\n.*?)\n```",
                          guide.read_text(encoding="utf-8"), flags=re.S)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    scope = {}
    exec(compile(example, str(guide), "exec"), scope)
    session, report = scope["s"], scope["report"]
    proposals = report["proposals"]
    assert report["comparison"]["edit_order"] == ["opacity", "release"]
    assert Path(report["comparison"]["image"]).is_file()

    def values(chains):
        return {p["label"]: p["drawing"]["mean_darkness"] for p in chains["across"]["patches"]}

    original = values(report["baseline"])
    opacity = values(proposals["opacity"]["chains"])
    release = values(proposals["release"]["chains"])
    for mark in ("turn", "shade"):
        assert release["paper"] < release[mark] < release["contact"]
        assert opacity["contact"] < opacity[mark] < original[mark]
    for anchor in ("paper", "contact"):
        assert original[anchor] == opacity[anchor] == release[anchor]

    assert session.history_cursor == report["base_cursor"] + 2
    assert session.inspection_history[-1]["history_cursor"] == session.history_cursor
    assert session.inspection_history[-1]["drawing_state_hash"] == session.drawing_state_hash()
    assert scope["checked"].pixel_sha256 == proposals["release"]["preview"]["pixel_sha256"]

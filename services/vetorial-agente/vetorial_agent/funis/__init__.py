"""Briefings by sales funnel. The CRM says which funnel; only files here are ever loaded."""
from pathlib import Path

HERE = Path(__file__).parent


def briefing(slug):
    known = {path.stem: path for path in HERE.glob("*.md")}
    return "\n\n" + known[slug].read_text() if isinstance(slug, str) and slug in known else ""

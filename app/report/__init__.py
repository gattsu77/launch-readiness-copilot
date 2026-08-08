"""Output generation. Renderers read a finished report and never compute anything."""

from app.report.json_renderer import render_json, to_dict
from app.report.markdown import REQUIRED_FIELDS, render_markdown

__all__ = ["REQUIRED_FIELDS", "render_json", "render_markdown", "to_dict"]

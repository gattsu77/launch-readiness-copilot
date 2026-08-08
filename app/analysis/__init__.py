"""Risk detection, one module per domain.

Nothing in this package imports ``app.llm``. Analysis reads structured records
and validated theme labels, and every number it produces is computed here in
Python. That is the enforcement point for the deterministic-core rule, and
``tests/test_analysis.py`` asserts the import graph stays that way.
"""

from app.analysis.campaign import analyze_campaign
from app.analysis.catalog import analyze_catalog
from app.analysis.context import AnalysisContext
from app.analysis.feedback import analyze_feedback, theme_agreement
from app.analysis.inventory import analyze_inventory
from app.analysis.notes import NotesAnalysis, analyze_notes, orphaned_signal_findings

__all__ = [
    "AnalysisContext",
    "NotesAnalysis",
    "analyze_campaign",
    "analyze_catalog",
    "analyze_feedback",
    "analyze_inventory",
    "analyze_notes",
    "orphaned_signal_findings",
    "theme_agreement",
]

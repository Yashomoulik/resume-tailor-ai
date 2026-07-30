"""
resume_parser_service.py

This module is a thin re-export shim.  The canonical LaTeX parsing logic lives
in latex_service.py.  Callers that previously imported parse_latex_resume from
this module will continue to work without changes.
"""

from app.services.latex_service import parse_latex_resume  # noqa: F401

__all__ = ["parse_latex_resume"]
"""NL2SQL evaluation — golden set runner (offline mock + real LLM modes)."""
from .runner import EvalReport, load_cases, run_eval

__all__ = ["EvalReport", "load_cases", "run_eval"]

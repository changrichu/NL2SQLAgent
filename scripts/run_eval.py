"""CLI: run the NL2SQL eval golden set.

  python scripts/run_eval.py --mode offline [--out report.md] [--json report.json]
  python scripts/run_eval.py --mode llm     # needs LLM API key in .env
"""
import argparse
import json
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_ROOT, os.path.join(_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
os.chdir(_ROOT)  # config/metrics.yaml etc. are repo-relative

from askdata.eval import run_eval  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="NL2SQLAgent eval golden set")
    parser.add_argument("--mode", choices=["offline", "llm"], default="offline")
    parser.add_argument("--out", help="write Markdown report to this path")
    parser.add_argument("--json", help="write JSON report to this path")
    args = parser.parse_args()

    llm = None
    if args.mode == "llm":
        from askdata.llm_client import LLMClient

        llm = LLMClient()

    report = run_eval(mode=args.mode, llm=llm)
    md = report.to_markdown()
    print(md)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
    failed = [r for r in report.results if not r.passed]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

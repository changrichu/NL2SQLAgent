"""Business metrics registry — single source of truth for shared KPIs.

Define metrics in `config/metrics.yaml` so product/ops folks can edit them
without touching code. The agent uses this to translate fuzzy terms like
"复购率" into a deterministic SQL template.
"""
from pathlib import Path
from typing import Any, Dict, List

import yaml

from .tokenize import tokenize


class MetricsRegistry:
    def __init__(self, config_path: str = "config/metrics.yaml"):
        self.config_path = config_path
        self.metrics: Dict[str, Dict[str, Any]] = {}
        self.reload()

    def reload(self) -> None:
        path = Path(self.config_path)
        if not path.exists():
            self.metrics = {}
            return
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        self.metrics = data.get("metrics", {})

    def search(self, query: str) -> List[Dict[str, Any]]:
        """Match metrics whose name/alias appears in the question, or whose
        description shares enough tokens with it. (v0.1 checked whether the
        whole question was a substring of the description — backwards, so
        real questions like "Q3 华东区复购率多少" never matched.)"""
        q = query.lower()
        q_tokens = set(tokenize(query))
        scored: List[tuple[int, str, Dict[str, Any]]] = []
        for name, defn in self.metrics.items():
            score = 0
            if name.lower() in q:
                score += 10
            for alias in defn.get("aliases", []) or []:
                if str(alias).lower() in q:
                    score += 8
            desc_tokens = set(tokenize(str(defn.get("description", ""))))
            shared = {tok for tok in (q_tokens & desc_tokens) if len(tok) >= 2}
            score += len(shared)
            # Name/alias hit always counts; description-only needs at least
            # one shared multi-char token (e.g. "活跃").
            if score >= 1:
                scored.append((score, name, defn))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [{"name": name, **defn} for _, name, defn in scored]

    def get_sql_template(self, metric_name: str) -> str:
        return self.metrics.get(metric_name, {}).get("sql_template", "")

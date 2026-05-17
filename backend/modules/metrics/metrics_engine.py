"""
Engineering Metrics Engine: computes hard metrics and asks IBM Bob for qualitative estimates.
"""

from __future__ import annotations

import json
import re

from core.watsonx import watsonx_generate
from utils.cache import repo_cache


def _language_name(language) -> str:
    if isinstance(language, dict):
        return str(language.get("name") or "").strip()
    return str(language or "").strip()


async def compute_engineering_metrics(repo_id: str) -> dict:
    repo_data = repo_cache.get(repo_id)
    if not repo_data:
        raise ValueError("Repository not loaded")

    structure = repo_data["structure"]
    technologies = repo_data["technologies"]
    dependencies = repo_data["dependencies"]

    total_files = structure["total_files"]
    total_lines = structure["total_lines"]
    total_deps = sum(len(value) for value in dependencies.values())
    language_count = len(technologies.get("languages", []))
    framework_count = len(technologies.get("frameworks", []))
    complexity_score = min(
        100,
        int((total_files / 10) * 0.3 + (total_lines / 1000) * 0.3 + (total_deps / 5) * 0.2 + (framework_count * 8) * 0.2),
    )
    dep_density = round(total_deps / max(total_files, 1), 2)

    summary_context = f"""Repository stats:
- Files: {total_files}, Lines: {total_lines}
- Languages: {[name for name in [_language_name(language) for language in technologies.get('languages', [])[:3]] if name]}
- Frameworks: {technologies.get('frameworks', [])}
- Dependencies: {total_deps} total
- Databases: {technologies.get('databases', [])}
- DevOps: {technologies.get('devops', [])}"""

    ai_prompt = f"""Based on this codebase profile, estimate engineering health metrics.

{summary_context}

Return ONLY valid JSON:
{{
  "documentation_coverage": 0,
  "technical_debt_score": 0,
  "onboarding_difficulty": "Easy|Moderate|Hard|Very Hard",
  "onboarding_hours_saved": 0,
  "high_risk_modules": ["module1", "module2", "module3"],
  "health_score": 0,
  "maintainability_index": "A|B|C|D|F",
  "estimated_bus_factor": 1,
  "key_insights": ["Insight about this codebase", "Second insight", "Third insight"]
}}
###END###"""

    computed_quality = {
        "documentation_coverage": min(90, max(20, 35 + total_files // 80)),
        "technical_debt_score": min(100, 25 + total_deps // 3 + total_files // 100),
        "onboarding_difficulty": "Easy" if total_files < 100 else "Moderate" if total_files < 800 else "Hard",
        "onboarding_hours_saved": min(200, max(24, total_files // 10 + total_deps)),
        "high_risk_modules": ["entry points", "security/authentication", "shared data contracts"],
        "health_score": max(45, 90 - min(35, total_files // 80) - min(20, total_deps // 8)),
        "maintainability_index": "B",
        "estimated_bus_factor": max(2, min(10, total_files // 150 + 2)),
        "key_insights": [
            "Entry points and shared modules deserve the first onboarding pass.",
            "Dependency count and file volume are the main complexity drivers.",
        ],
    }

    ai_source = "ibm_bob"
    ai_response = await watsonx_generate(
        ai_prompt,
        max_tokens=900,
        use_code_model=False,
        working_dir=repo_data.get("repo_path"),
    )
    ai_metrics = {}
    json_match = re.search(r"\{.*\}", ai_response, re.DOTALL)
    if json_match:
        try:
            ai_metrics = json.loads(json_match.group())
        except json.JSONDecodeError:
            ai_metrics = {}

    def is_missing(value) -> bool:
        return value is None or value == "" or value == []

    missing_required = any(
        key not in ai_metrics or is_missing(ai_metrics.get(key))
        for key in ("health_score", "documentation_coverage", "technical_debt_score", "high_risk_modules")
    )
    if missing_required:
        ai_metrics = {**computed_quality, **{key: value for key, value in ai_metrics.items() if not is_missing(value)}}
        ai_source = "ibm_bob_with_computed_defaults" if ai_source == "ibm_bob" else ai_source

    return {
        "complexity_score": complexity_score,
        "dependency_density": dep_density,
        "total_files": total_files,
        "total_lines": total_lines,
        "total_dependencies": total_deps,
        "language_count": language_count,
        "framework_count": framework_count,
        "metrics_source": ai_source,
        **ai_metrics,
    }

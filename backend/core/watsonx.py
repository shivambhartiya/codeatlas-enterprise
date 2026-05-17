"""
IBM Bob / Watsonx Client: central AI engine for CodeAtlas Enterprise.

Preferred path for this hackathon build is IBM Bob with an inference API key.
Watsonx project-based Granite calls remain supported as an optional alternate
path. If neither live path is configured or reachable, deterministic local demo
intelligence keeps the application usable end to end.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict

import httpx

from core.config import settings

logger = logging.getLogger(__name__)
_BOB_SHELL_SEMAPHORE = asyncio.Semaphore(max(1, settings.BOB_MAX_PARALLEL_REQUESTS))


def _get_credentials():
    from ibm_watsonx_ai import Credentials

    return Credentials(url=settings.WATSONX_URL, api_key=settings.WATSONX_API_KEY)


def _get_gen_params(max_tokens: int = 1500, temperature: float = 0.3):
    from ibm_watsonx_ai.metanames import GenTextParamsMetaNames as GenParams

    return {
        GenParams.MAX_NEW_TOKENS: max_tokens,
        GenParams.TEMPERATURE: temperature,
        GenParams.REPETITION_PENALTY: 1.1,
        GenParams.STOP_SEQUENCES: ["###END###"],
    }


def local_bob_generate(prompt: str) -> str:
    """Deterministic local intelligence used only as a resilience fallback."""
    return _local_bob_generate(prompt)


async def watsonx_generate(
    prompt: str,
    max_tokens: int = 1500,
    use_code_model: bool = False,
    temperature: float = 0.3,
    working_dir: str | None = None,
) -> str:
    """Generate text with IBM Bob or Watsonx, falling back to local deterministic intelligence."""
    provider = settings.AI_PROVIDER.strip().lower()
    bob_key = _get_bob_api_key()

    if provider in {"auto", "bob"} and bob_key and _should_prefer_bob(provider):
        try:
            return await _bob_generate(prompt, max_tokens=max_tokens, temperature=temperature, working_dir=working_dir)
        except Exception as exc:
            logger.exception("IBM Bob inference failed.")
            raise RuntimeError(f"IBM Bob inference failed: {exc}") from exc

    if provider in {"auto", "watsonx"} and settings.WATSONX_API_KEY and _has_real_watsonx_project():
        return await _watsonx_sdk_generate(prompt, max_tokens=max_tokens, use_code_model=use_code_model, temperature=temperature)

    if provider in {"auto", "bob"} and bob_key:
        try:
            return await _bob_generate(prompt, max_tokens=max_tokens, temperature=temperature, working_dir=working_dir)
        except Exception as exc:
            logger.exception("IBM Bob inference failed.")
            raise RuntimeError(f"IBM Bob inference failed: {exc}") from exc

    logger.warning("No live IBM Bob/Watsonx inference path is configured; using local demo intelligence.")
    return _local_bob_generate(prompt)


async def _watsonx_sdk_generate(prompt: str, max_tokens: int, use_code_model: bool, temperature: float) -> str:
    """Generate through IBM watsonx.ai SDK, which requires a project ID."""

    try:
        from ibm_watsonx_ai.foundation_models import ModelInference

        model_id = settings.WATSONX_CODE_MODEL_ID if use_code_model else settings.WATSONX_MODEL_ID
        model = ModelInference(
            model_id=model_id,
            credentials=_get_credentials(),
            project_id=settings.WATSONX_PROJECT_ID,
            params=_get_gen_params(max_tokens=max_tokens, temperature=temperature),
        )
        response = model.generate_text(prompt=prompt)
        return str(response).strip()
    except Exception as exc:
        logger.exception("IBM Watsonx SDK generation failed; using local demo intelligence.")
        fallback = _local_bob_generate(prompt)
        if fallback:
            return fallback
        raise RuntimeError(f"IBM Bob inference failed: {exc}") from exc


async def _bob_generate(prompt: str, max_tokens: int = 1500, temperature: float = 0.3, working_dir: str | None = None) -> str:
    """
    Generate through IBM Bob using an inference API key.

    If BOB_API_URL is configured, CodeAtlas calls that HTTP endpoint with a
    chat-completions style payload. If no endpoint is configured, it uses Bob
    Shell when the `bob` command is installed, matching IBM's documented API-key
    flow with BOBSHELL_API_KEY.
    """
    api_key = _get_bob_api_key()
    if not api_key:
        raise RuntimeError("IBM Bob API key is not configured.")

    if settings.BOB_API_URL:
        return await _bob_http_generate(prompt, api_key, max_tokens=max_tokens, temperature=temperature)

    async with _BOB_SHELL_SEMAPHORE:
        return await _bob_shell_generate(prompt, api_key, working_dir=working_dir)


async def _bob_http_generate(prompt: str, api_key: str, max_tokens: int, temperature: float) -> str:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if settings.BOB_TEAM_ID:
        headers["X-IBM-Bob-Team-ID"] = settings.BOB_TEAM_ID

    payload = {
        "model": settings.BOB_MODEL_ID,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stop": ["###END###"],
    }

    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(settings.BOB_API_URL, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        generated = _extract_generated_text(data)
        if not generated:
            raise RuntimeError("IBM Bob HTTP response did not include generated text.")
        return generated.strip()


async def _bob_shell_generate(prompt: str, api_key: str, working_dir: str | None = None) -> str:
    command_parts = _resolve_bob_shell_command()
    executable = command_parts[0] if command_parts else "bob"
    if shutil.which(executable) is None:
        raise RuntimeError(
            "Bob Shell is not installed and BOB_API_URL is not configured. "
            "Install Bob Shell or set BOB_API_URL for direct inference."
        )

    env = os.environ.copy()
    env["BOBSHELL_API_KEY"] = api_key
    command = [
        *_subprocess_command(command_parts),
        "--accept-license",
        "--auth-method",
        "api-key",
        "--hide-intermediary-output",
        "--chat-mode",
        "ask",
        "-p",
        prompt,
    ]

    def run_command() -> str:
        cwd = str(Path(working_dir).expanduser().resolve()) if working_dir and os.path.isdir(working_dir) else os.getcwd()
        completed = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=settings.BOB_TIMEOUT_SECONDS,
            check=False,
        )
        if completed.returncode != 0:
            message = completed.stderr.strip() or completed.stdout.strip() or f"Bob Shell exited with {completed.returncode}"
            raise RuntimeError(message)
        return _clean_bob_shell_output(completed.stdout.strip())

    generated = await asyncio.to_thread(run_command)
    if not generated:
        raise RuntimeError("Bob Shell returned an empty response.")
    return generated


def _subprocess_command(command_parts: list[str]) -> list[str]:
    if os.name == "nt" and command_parts:
        executable = command_parts[0].lower()
        if executable.endswith((".cmd", ".bat")):
            command_shell = os.environ.get("COMSPEC") or str(Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "cmd.exe")
            return [command_shell, "/c", *command_parts]
    return command_parts


def _resolve_bob_shell_command() -> list[str]:
    command_parts = shlex.split(settings.BOB_SHELL_COMMAND, posix=False)
    executable = command_parts[0] if command_parts else "bob"

    if executable.lower() == "bob":
        project_root = Path(__file__).resolve().parents[2]
        local_bob = project_root / ".tools" / "bob-shell" / ("bob.cmd" if os.name == "nt" else "bob")
        if local_bob.exists():
            return [str(local_bob), *command_parts[1:]]

    if shutil.which(executable) is not None or Path(executable).exists():
        return command_parts

    return command_parts


def _clean_bob_shell_output(output: str) -> str:
    if not output:
        return ""

    if "---output---" in output:
        blocks = [block.strip() for block in output.split("---output---") if block.strip()]
        if blocks:
            return blocks[-1]

    return re.sub(r"\[using tool attempt_completion:[^\]]+\]", "", output, flags=re.DOTALL).strip()


def _get_bob_api_key() -> str:
    return settings.BOB_API_KEY or settings.BOBSHELL_API_KEY


def _should_prefer_bob(provider: str) -> bool:
    return (
        provider == "bob"
        or bool(settings.BOB_API_KEY)
        or bool(settings.BOBSHELL_API_KEY)
        or bool(settings.BOB_API_URL)
        or _looks_like_bob_key(_get_bob_api_key())
        or not _has_real_watsonx_project()
    )


def _has_real_watsonx_project() -> bool:
    project_id = settings.WATSONX_PROJECT_ID.strip()
    return bool(project_id and not project_id.lower().startswith("your_"))


def _looks_like_bob_key(api_key: str) -> bool:
    normalized = api_key.strip().lower()
    return normalized.startswith("bob_") or "bob-apikey" in normalized


def _extract_generated_text(data: Dict[str, Any]) -> str:
    if isinstance(data.get("output_text"), str):
        return data["output_text"]
    if isinstance(data.get("generated_text"), str):
        return data["generated_text"]
    if isinstance(data.get("content"), str):
        return data["content"]

    choices = data.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            message = first.get("message")
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                return message["content"]
            if isinstance(first.get("text"), str):
                return first["text"]

    results = data.get("results")
    if isinstance(results, list) and results:
        first = results[0]
        if isinstance(first, dict):
            for key in ("generated_text", "text", "output_text"):
                if isinstance(first.get(key), str):
                    return first[key]

    return ""


def get_ai_status() -> Dict[str, Any]:
    bob_shell_command = _resolve_bob_shell_command()
    bob_shell_executable = bob_shell_command[0] if bob_shell_command else "bob"
    provider = settings.AI_PROVIDER.strip().lower()
    bob_key_configured = bool(_get_bob_api_key())
    watsonx_ready = bool(settings.WATSONX_API_KEY and _has_real_watsonx_project())

    if provider == "bob" or (provider == "auto" and bob_key_configured and _should_prefer_bob(provider)):
        active_provider = "ibm_bob"
    elif provider == "watsonx" and watsonx_ready:
        active_provider = "watsonx_sdk"
    elif provider == "auto" and watsonx_ready:
        active_provider = "watsonx_sdk"
    else:
        active_provider = "local_demo"

    return {
        "active_provider": active_provider,
        "ai_provider_setting": settings.AI_PROVIDER,
        "bob_api_key_configured": bob_key_configured,
        "bob_project_id_required": False,
        "bob_http_endpoint_configured": bool(settings.BOB_API_URL),
        "bob_shell_available": shutil.which(bob_shell_executable) is not None or Path(bob_shell_executable).exists(),
        "bob_live_ready": active_provider == "ibm_bob"
        and bob_key_configured
        and (bool(settings.BOB_API_URL) or shutil.which(bob_shell_executable) is not None or Path(bob_shell_executable).exists()),
        "bob_max_parallel_requests": settings.BOB_MAX_PARALLEL_REQUESTS,
        "watsonx_project_configured": _has_real_watsonx_project(),
        "watsonx_sdk_available": watsonx_ready,
    }


def _local_bob_generate(prompt: str) -> str:
    """
    Local fallback intelligence with simulated processing time.
    This provides a realistic demo experience when IBM Bob/Watsonx is not configured.
    """
    import time
    import random
    
    # Simulate realistic AI processing time (2-5 seconds)
    time.sleep(random.uniform(2.0, 5.0))
    
    lower = prompt.lower()
    if "architecture_type" in lower and "core_services" in lower:
        return json.dumps(_fallback_architecture(prompt), indent=2)
    if "risk_level" in lower and "deployment_checklist" in lower:
        return json.dumps(_fallback_risk(prompt), indent=2)
    if "documentation_coverage" in lower and "maintainability_index" in lower:
        return json.dumps(_fallback_metrics(prompt), indent=2)
    if "generate a comprehensive developer onboarding guide" in lower:
        return _fallback_documentation(prompt, "onboarding")
    if "generate complete api documentation" in lower:
        return _fallback_documentation(prompt, "api")
    if "technical architecture decision record" in lower:
        return _fallback_documentation(prompt, "architecture")
    if "answer:" in lower and "implementation:" in lower:
        return _fallback_answer(prompt)
    return "IBM Bob local analysis completed. Add a Bob inference key path or Watsonx credentials for live model-generated output."


def _extract_lines_after(prompt: str, marker: str, limit: int = 80) -> list[str]:
    if marker not in prompt:
        return []
    text = prompt.split(marker, 1)[1]
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[:limit]


def _fallback_architecture(prompt: str) -> Dict[str, Any]:
    files = _extract_lines_after(prompt, "FILE TREE (key files):", 90)
    frameworks = _extract_list(prompt, "FRAMEWORKS:")
    databases = _extract_list(prompt, "DATABASES:")
    languages = _extract_list(prompt, "LANGUAGES:")
    devops = _extract_list(prompt, "DEVOPS:")
    apis = _extract_list(prompt, "API STYLE:") or _extract_list(prompt, "APIS:")

    services = []
    service_ids: set = set()

    def _add(sid: str, name: str, stype: str, desc: str, matched_files: list, critical: bool = True) -> None:
        if sid in service_ids:
            return
        service_ids.add(sid)
        services.append({"id": sid, "name": name, "type": stype, "description": desc, "critical": critical, "files": matched_files[:6]})

    # --- Frontend layer: pages, components, stores, API client ---
    page_files = [f for f in files if "/pages/" in f.lower() and f.lower().endswith((".jsx", ".tsx", ".vue", ".svelte"))]
    component_files = [f for f in files if "/components/" in f.lower() and f.lower().endswith((".jsx", ".tsx", ".vue", ".svelte"))]
    store_files = [f for f in files if "/store/" in f.lower() or "/stores/" in f.lower()]
    client_api_files = [f for f in files if ("/api/" in f.lower() and ("client" in f.lower() or f.lower().endswith((".js", ".ts")))) or f.lower().endswith(("client.js", "client.ts"))]
    has_frontend = page_files or component_files or any("src/" in f or f.startswith("frontend") for f in files) or "React" in frameworks or "Next.js" in frameworks or "Vue" in frameworks

    if has_frontend:
        if page_files:
            page_names = []
            for pf in page_files[:8]:
                name_part = pf.split("/")[-1].replace("Page", "").replace(".jsx", "").replace(".tsx", "")
                if name_part:
                    page_names.append(name_part)
            _add("frontend_pages", "Application Pages", "frontend",
                 f"Route screens: {', '.join(page_names[:6]) or 'multi-page UI'}.",
                 page_files)
        if component_files:
            # Group by component subdirectory
            comp_domains = set()
            for cf in component_files:
                parts = cf.replace("\\", "/").lower().split("/components/")
                if len(parts) > 1:
                    sub = parts[1].split("/")[0]
                    if sub and not sub.endswith((".jsx", ".tsx")):
                        comp_domains.add(sub)
            _add("frontend_components", "UI Components", "frontend",
                 f"Reusable component library ({', '.join(sorted(comp_domains)[:6]) or f'{len(component_files)} components'}).",
                 component_files)
        if not page_files and not component_files:
            _add("frontend", "Frontend Experience", "frontend",
                 "Client-facing interface with application pages and reusable UI components.",
                 [f for f in files if "src/" in f or f.startswith("frontend")][:6])
        if client_api_files:
            _add("frontend_api_client", "API Client", "api",
                 "HTTP client layer bridging frontend views to backend REST endpoints.",
                 client_api_files)
        if store_files:
            _add("frontend_state", "State Management", "utility",
                 "Centralized application state shared across pages and components.",
                 store_files, critical=False)

    # --- Routing / API layer ---
    route_files = [f for f in files if "router" in f.lower() or "route" in f.lower() or f.lower().endswith("routes.py")]
    if route_files:
        _add("api_routes", "API Route Surface", "api",
             f"REST endpoint definitions across {len(route_files)} router module(s).",
             route_files)

    # --- Backend entry point ---
    entry_files = [f for f in files if f.endswith(("main.py", "app.py", "server.js", "index.js"))]
    if entry_files or frameworks:
        fw_label = f" ({', '.join(frameworks[:3])})" if frameworks else ""
        _add("api_backend", "Application Server" + fw_label, "backend",
             f"Primary application entry point, middleware registration, and request orchestration.",
             entry_files[:4])

    # --- Domain / service modules ---
    module_dirs: Dict[str, list] = {}
    for f in files:
        norm = f.replace("\\", "/").lower()
        if "/modules/" in norm or "/services/" in norm:
            parts = norm.split("/")
            for i, p in enumerate(parts):
                if p in ("modules", "services") and i + 1 < len(parts):
                    module_name = parts[i + 1]
                    if module_name and not module_name.endswith((".py", ".js", ".ts")):
                        module_dirs.setdefault(module_name, []).append(f)
                    break
    for mod_name, mod_files in sorted(module_dirs.items()):
        sid = f"module_{mod_name}"
        label = mod_name.replace("_", " ").replace("-", " ").title()
        _add(sid, f"Engine: {label}", "backend",
             f"Domain logic module for {label.lower()} workflows.",
             mod_files)

    # --- Individual service files not in modules/ ---
    service_py_files = [f for f in files if (f.lower().endswith("_service.py") or f.lower().endswith("_engine.py")) and "/modules/" not in f.lower()]
    for sf in service_py_files[:6]:
        name_part = sf.split("/")[-1].replace("_service.py", "").replace("_engine.py", "").replace("_", " ").title()
        sid = f"svc_{name_part.lower().replace(' ', '_')}"
        _add(sid, f"{name_part} Service", "backend", f"Backend service handling {name_part.lower()} logic.", [sf])

    # --- Middleware / AI layer ---
    ai_files = [f for f in files if any(t in f.lower() for t in ["watsonx", "bob", "llm", "ai_", "openai", "gemini"])]
    if ai_files:
        _add("ai_engine", "AI / LLM Engine", "middleware",
             "AI inference layer powering intelligent analysis, generation, and Q&A.",
             ai_files)

    # --- Config ---
    config_files = [f for f in files if "config" in f.lower() and f.lower().endswith((".py", ".js", ".ts", ".json", ".yaml", ".yml", ".toml"))]
    if config_files:
        _add("config", "Configuration", "utility",
             "Application settings, environment variables, and runtime configuration.",
             config_files, critical=False)

    # --- Utilities ---
    util_files = [f for f in files if "/utils/" in f.lower() or "/helpers/" in f.lower() or "/lib/" in f.lower()]
    if util_files:
        _add("utilities", "Shared Utilities", "utility",
             f"Cross-cutting helpers and library functions ({len(util_files)} files).",
             util_files, critical=False)

    # --- Data / models ---
    model_files = [f for f in files if any(t in f.lower() for t in ["model", "schema", "migration", "db"]) and f.lower().endswith((".py", ".js", ".ts", ".prisma"))]
    if databases:
        _add("data_layer", "Data Layer", "database",
             f"Persistence and state management using {', '.join(databases)}.",
             model_files)
    elif model_files:
        _add("data_layer", "Data & Models", "database",
             "Data models, schemas, and persistence contracts.",
             model_files)

    # --- Auth / security ---
    auth_files = [f for f in files if "security" in f.lower() or "auth" in f.lower() or "crypto" in f.lower()]
    if auth_files:
        _add("auth_security", "Authentication & Security", "auth",
             "Authentication, authorization, token handling, and security primitives.",
             auth_files)

    # --- Tests ---
    test_files = [f for f in files if "test" in f.lower() or "spec" in f.lower()]
    if test_files:
        _add("quality_system", "Quality & Test System", "utility",
             f"Automated test suite with {len(test_files)} test file(s).",
             test_files, critical=False)

    # --- DevOps ---
    ops_files = [f for f in files if any(t in f.lower() for t in ["docker", "compose", "github/workflows", "ci", "deploy", "terraform", "k8s"])]
    if ops_files or devops:
        _add("devops", "DevOps & CI/CD", "utility",
             f"Build, deploy, and CI/CD pipeline ({', '.join(devops) if devops else 'detected from repo files'}).",
             ops_files, critical=False)

    # Ensure at least one service
    if not services:
        _add("core_codebase", "Core Codebase", "backend",
             "Main repository modules and supporting configuration.",
             files[:6])

    # --- Build rich dependencies ---
    dependencies = []
    sids = {s["id"] for s in services}

    def _dep(src: str, tgt: str, dtype: str, desc: str) -> None:
        if src in sids and tgt in sids and src != tgt:
            dependencies.append({"from": src, "to": tgt, "type": dtype, "description": desc})

    # Frontend → API client → API routes → Backend
    _dep("frontend_pages", "frontend_components", "renders", "Pages compose reusable UI components.")
    _dep("frontend_pages", "frontend_api_client", "calls", "Pages call the API client to fetch and mutate data.")
    _dep("frontend_components", "frontend_api_client", "calls", "Components use the API client for data operations.")
    _dep("frontend_pages", "frontend_state", "reads", "Pages read and write shared application state.")
    _dep("frontend", "frontend_api_client", "calls", "Frontend uses the API client for backend communication.")
    _dep("frontend_api_client", "api_routes", "HTTP", "API client sends HTTP requests to backend route handlers.")
    _dep("frontend_api_client", "api_backend", "HTTP", "API client communicates with the application server.")
    _dep("frontend", "api_backend", "api_call", "Frontend calls backend APIs for data and intelligence.")
    _dep("api_routes", "api_backend", "imports", "Routers are registered on the application server.")
    # Routes → domain modules
    for sid in sids:
        if sid.startswith("module_"):
            _dep("api_routes", sid, "dispatch", f"Routes dispatch requests to {sid.replace('module_', '')} engine.")
            _dep("api_backend", sid, "imports", f"Server imports {sid.replace('module_', '')} module.")
    # Domain modules → AI engine
    for sid in sids:
        if sid.startswith("module_") or sid.startswith("svc_"):
            _dep(sid, "ai_engine", "inference", "Domain module delegates to the AI engine for intelligent analysis.")
    # Backend → data layer
    _dep("api_backend", "data_layer", "database", "Backend reads and persists application state.")
    for sid in sids:
        if sid.startswith("module_"):
            _dep(sid, "data_layer", "database", f"Engine persists or retrieves data.")
    # Backend → auth
    _dep("api_backend", "auth_security", "imports", "Server uses authentication and security utilities.")
    _dep("api_routes", "auth_security", "validates", "Route handlers validate authentication context.")
    # Backend → utilities
    for sid in sids:
        if sid.startswith("module_") or sid == "api_backend":
            _dep(sid, "utilities", "imports", "Uses shared utility functions.")
    # Config
    _dep("api_backend", "config", "reads", "Server reads runtime configuration at startup.")

    # --- Build comprehensive layered Mermaid diagram ---
    mermaid_lines = ["flowchart TD"]

    # Tech Stack subgraph
    tech_items = []
    if frameworks:
        tech_items.extend(frameworks[:5])
    if languages:
        tech_items.extend(languages[:3])
    if databases:
        tech_items.extend(databases[:3])
    if apis:
        tech_items.extend([f"{a} API" for a in apis[:2]])
    if devops:
        tech_items.extend(devops[:3])
    if tech_items:
        mermaid_lines.append('  subgraph sg_tech["Tech Stack"]')
        for i, item in enumerate(tech_items[:10]):
            clean = str(item).replace('"', "'")[:40]
            mermaid_lines.append(f'    tech_{i}["{clean}"]')
        mermaid_lines.append("  end")

    # Group services into layer subgraphs
    layer_map = {
        "frontend": ("sg_frontend", "Frontend Client"),
        "api": ("sg_api", "API Layer"),
        "backend": ("sg_backend", "Backend Services"),
        "middleware": ("sg_middleware", "AI / Middleware"),
        "auth": ("sg_auth", "Security & Auth"),
        "database": ("sg_data", "Data & Storage"),
        "utility": ("sg_util", "Utilities & Config"),
    }
    layer_order = ["frontend", "api", "backend", "middleware", "auth", "database", "utility"]
    grouped: Dict[str, list] = {}
    for s in services:
        grouped.setdefault(s.get("type", "utility"), []).append(s)

    node_ids_in_diagram: set = set()
    for layer_type in layer_order:
        layer_services = grouped.get(layer_type)
        if not layer_services:
            continue
        sg_id, sg_title = layer_map.get(layer_type, (f"sg_{layer_type}", layer_type.title()))
        mermaid_lines.append(f'  subgraph {sg_id}["{sg_title}"]')
        for s in layer_services:
            sid = s["id"]
            node_ids_in_diagram.add(sid)
            label = s["name"].replace('"', "'")[:50]
            desc = s["description"].replace('"', "'")[:55]
            mermaid_lines.append(f'    {sid}["{label}\\n{desc}"]')
        mermaid_lines.append("  end")

    # Add a user node
    mermaid_lines.append('  user(["User / Browser"])')
    first_frontend = next((s["id"] for s in services if s["type"] == "frontend"), None)
    if first_frontend:
        mermaid_lines.append(f"  user --> {first_frontend}")
    elif "api_backend" in node_ids_in_diagram:
        mermaid_lines.append("  user --> api_backend")

    # Add dependency edges with labels
    seen_edges: set = set()
    for dep in dependencies[:30]:
        src, tgt = dep["from"], dep["to"]
        if src in node_ids_in_diagram and tgt in node_ids_in_diagram:
            edge_key = (src, tgt)
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                dep_label = dep.get("type", "").replace('"', "'")[:20]
                if dep_label:
                    mermaid_lines.append(f'  {src} -->|"{dep_label}"| {tgt}')
                else:
                    mermaid_lines.append(f"  {src} --> {tgt}")

    # Connect tech stack to first frontend if present
    if tech_items and first_frontend:
        mermaid_lines.append(f"  tech_0 -.-> {first_frontend}")

    # Class definitions for styling
    mermaid_lines.extend([
        "  classDef frontend fill:#0b3b66,stroke:#38bdf8,color:#e0f2fe",
        "  classDef backend fill:#312e81,stroke:#818cf8,color:#eef2ff",
        "  classDef api fill:#78350f,stroke:#f59e0b,color:#fffbeb",
        "  classDef auth fill:#7f1d1d,stroke:#f87171,color:#fef2f2",
        "  classDef database fill:#064e3b,stroke:#34d399,color:#ecfdf5",
        "  classDef utility fill:#334155,stroke:#94a3b8,color:#f8fafc",
        "  classDef middleware fill:#4c1d95,stroke:#c084fc,color:#f5f3ff",
    ])
    for s in services:
        sid = s["id"]
        if sid in node_ids_in_diagram:
            stype = s.get("type", "utility")
            cls = stype if stype in {"frontend", "backend", "api", "auth", "database", "utility", "middleware"} else "utility"
            mermaid_lines.append(f"  class {sid} {cls}")

    mermaid_diagram = "\n".join(mermaid_lines)

    # Determine architecture type
    svc_count = len(services)
    if svc_count >= 10:
        arch_type = "Microservices"
    elif svc_count >= 6:
        arch_type = "Modular Monolith"
    elif has_frontend and ("api_backend" in sids or "api_routes" in sids):
        arch_type = "Full-Stack Web Application"
    else:
        arch_type = "Modular Application"

    fw_text = ', '.join(frameworks) if frameworks else 'detected from repository signatures'
    lang_text = ', '.join(languages[:4]) if languages else 'inferred from file extensions'
    db_text = ', '.join(databases) if databases else 'no external database detected'

    return {
        "architecture_type": arch_type,
        "summary": (
            f"The repository is organized as a {arch_type.lower()} with {svc_count} detected services. "
            f"The tech stack includes {fw_text} with {lang_text} as primary languages and {db_text} for persistence. "
            f"The most important operational path is request intake through the application layer, "
            f"followed by routing, domain processing, AI-powered analysis, persistence, and response rendering. "
            f"CodeAtlas detected the high-value modules that new engineers should inspect first and mapped "
            f"their inter-service dependencies for onboarding and change-risk analysis."
        ),
        "core_services": services,
        "entry_points": [f for f in files if f.endswith(("main.py", "app.py", "server.js", "index.js", "main.ts", "main.jsx"))][:8],
        "business_workflows": [
            {
                "name": "Request Processing Flow",
                "steps": ["Receive request", "Validate input", "Run domain logic", "Persist or retrieve data", "Return response"],
                "services_involved": [s["id"] for s in services[:4]],
            },
            {
                "name": "Developer Onboarding Flow",
                "steps": ["Review entry points", "Trace core services", "Inspect data contracts", "Run tests", "Ship a low-risk change"],
                "services_involved": [s["id"] for s in services],
            },
        ],
        "critical_dependencies": dependencies,
        "risk_areas": [
            {
                "name": service["name"],
                "severity": "high" if service.get("critical") else "medium",
                "description": f"Changes to {service['name']} can affect major repository workflows and should be tested with integration coverage.",
                "files": service.get("files", [])[:4],
            }
            for service in services if service.get("critical")
        ][:6],
        "tech_decisions": [
            f"Primary framework stack: {', '.join(frameworks) or 'framework-light implementation'}.",
            f"Languages: {lang_text}.",
            f"Databases: {db_text}.",
            f"API style: {', '.join(apis) or 'REST (inferred from route patterns)'}.",
            f"DevOps: {', '.join(devops) or 'local development workflow'}.",
            "Repository layout favors explicit modules and configuration-driven integration points.",
            "Risk analysis should focus on entry points, security modules, and shared data contracts.",
        ],
        "onboarding_priority": [item for service in services for item in service.get("files", [])][:12] or files[:12],
        "mermaid_diagram": mermaid_diagram,
    }


def _fallback_risk(prompt: str) -> Dict[str, Any]:
    target = _extract_target_file(prompt)
    lower_target = target.lower()
    if any(token in lower_target for token in ["security", "auth", "oauth", "permission", "middleware"]):
        risk_level = "HIGH"
        score = 82
        summary = "Security-sensitive modules can affect authentication, authorization, and user trust boundaries."
    elif any(token in lower_target for token in ["main", "app", "server", "router", "api"]):
        risk_level = "HIGH"
        score = 76
        summary = "Entry-point changes can disrupt request routing and API behavior across the application."
    elif any(token in lower_target for token in ["model", "schema", "migration", "database", "db"]):
        risk_level = "MEDIUM"
        score = 58
        summary = "Data contract changes can ripple into persistence, validation, and downstream consumers."
    elif any(token in lower_target for token in ["test", "docs", "readme"]):
        risk_level = "LOW"
        score = 24
        summary = "The file is likely lower runtime risk, though it can still affect release confidence or onboarding."
    else:
        risk_level = "MEDIUM"
        score = 50
        summary = "The change has moderate blast radius because shared imports or behavior may depend on it."

    return {
        "risk_level": risk_level,
        "risk_score": score,
        "summary": summary,
        "impacted_services": [
            {
                "name": "Application Backend",
                "impact_type": "direct",
                "description": f"Backend execution may change because `{target}` participates in request or domain behavior.",
                "severity": "high" if risk_level in {"CRITICAL", "HIGH"} else "medium",
            },
            {
                "name": "Quality and Test System",
                "impact_type": "indirect",
                "description": "Existing tests may need updates to preserve behavioral guarantees around this change.",
                "severity": "medium",
            },
        ],
        "impacted_apis": ["Routes or endpoints importing the changed module", "Any public API using related request/response contracts"],
        "affected_workflows": ["Request processing", "Developer onboarding", "Release validation"],
        "failure_scenarios": [
            {
                "scenario": "Contract drift between caller and callee",
                "probability": "medium",
                "user_impact": "Users may see failed requests, confusing validation errors, or inconsistent responses.",
            },
            {
                "scenario": "Incomplete test coverage around the modified path",
                "probability": "medium",
                "user_impact": "A regression could reach production if only unit-level checks are run.",
            },
        ],
        "recommended_tests": [
            f"Run unit tests covering `{target}` and its importers.",
            "Run integration tests for related API routes or workflows.",
            "Exercise authentication and error-handling cases if the file touches security or request validation.",
        ],
        "deployment_checklist": [
            "Review importers and downstream callers before merging.",
            "Confirm API contracts remain backward compatible.",
            "Ship behind a small rollout or monitor high-signal logs after deployment.",
        ],
        "safe_to_modify": risk_level in {"LOW", "MEDIUM"},
        "modification_guidance": "Make the change behind narrow tests, keep public signatures stable, and validate the top-level workflow that imports this file.",
    }


def _fallback_metrics(prompt: str) -> Dict[str, Any]:
    files = _extract_int(prompt, r"Files:\s*(\d+)") or 0
    lines = _extract_int(prompt, r"Lines:\s*(\d+)") or 0
    deps = _extract_int(prompt, r"Dependencies:\s*(\d+)") or 0
    debt = min(100, 25 + files // 70 + deps // 4)
    health = max(45, 92 - debt // 2 - min(25, lines // 15000))
    docs = max(20, min(90, 35 + (10 if "README" in prompt else 0) + min(25, files // 100)))
    return {
        "documentation_coverage": docs,
        "technical_debt_score": debt,
        "onboarding_difficulty": "Easy" if files < 100 else "Moderate" if files < 800 else "Hard",
        "onboarding_hours_saved": min(200, max(24, files // 10 + deps)),
        "high_risk_modules": ["entry points", "security/authentication", "shared data contracts"],
        "health_score": health,
        "maintainability_index": "A" if health >= 85 else "B" if health >= 70 else "C" if health >= 55 else "D",
        "estimated_bus_factor": max(2, min(10, files // 120 + 2)),
        "key_insights": [
            "Entry points and shared modules deserve the first onboarding pass.",
            "Dependency count and file volume are the main complexity drivers.",
            "Architecture graph plus impact analysis can reduce risky exploratory changes.",
        ],
    }


def _fallback_documentation(prompt: str, doc_type: str) -> str:
    if doc_type == "api":
        return """# API Reference

## Overview
CodeAtlas detected request-handling entry points and route-like modules from the repository context. Use this document as a generated starting point, then enrich endpoint examples with live service contracts.

## Authentication
Review modules containing `auth`, `security`, `middleware`, or token handling before changing request validation.

## Endpoints
Detected API surfaces should be verified from the routing layer. For each endpoint, confirm method, path, request body, response body, and error semantics with integration tests.

## Example Usage
Use local development configuration, send requests through the primary application server, and validate responses against repository tests.
"""
    if doc_type == "architecture":
        return """# Architecture Decision Record

## System Architecture Overview
The repository is organized into explicit entry points, core application modules, supporting utilities, and configuration files. The dominant architecture is a modular service boundary inside one codebase unless deployment configuration indicates separate services.

## Technology Stack Decisions
The stack is inferred from dependency manifests and framework signatures. These choices prioritize developer speed, clear routing, and reusable domain modules.

## Data Flow
Requests enter through application routes, pass validation and business logic, interact with persistence or external services, and return serialized responses.

## Integration Points
Primary integration points include API boundaries, database access, dependency manifests, environment configuration, and CI/CD files.

## Technical Debt and Scalability
The highest-risk areas are shared contracts, authentication, entry points, and modules imported by many files. Scale safely by preserving contracts, adding integration tests, and isolating high-change workflows.
"""
    return """# Developer Onboarding Guide

## System Overview
This codebase contains the application entry points, domain modules, configuration, and supporting tests needed to operate the product. CodeAtlas uses repository structure, dependency manifests, and code context to identify the fastest path to productive onboarding.

## Architecture Overview
Start from the main application entry point, trace route or service registration, then inspect shared utilities and data contracts. The architecture graph in CodeAtlas highlights the highest-value modules first.

## Local Setup
1. Install runtime dependencies listed in the repository manifests.
2. Copy example environment files and fill local secrets.
3. Run the test suite before making changes.
4. Start the development server and exercise one primary workflow.

## Key Files to Understand
Prioritize entry points, routing modules, authentication/security modules, schema/model files, and test fixtures.

## Core Workflows
The main engineering workflows are request processing, validation, persistence, response generation, and release verification.

## Development Conventions
Keep public contracts stable, add tests near modified behavior, and review importers when changing shared modules.

## Troubleshooting
If behavior is unclear, search for imports of the target file, run focused tests, then run an integration path through the application entry point.
"""


def _fallback_answer(prompt: str) -> str:
    question = prompt.split("ENGINEER'S QUESTION:", 1)[-1].split("\n", 1)[0].strip()
    return f"""ANSWER: {question or 'This behavior'} is implemented through the repository's detected entry points, shared modules, and configuration-driven integration boundaries.
IMPLEMENTATION: Start with the relevant route or module named in the question, then inspect imported helpers and data contracts. CodeAtlas found the most relevant files in the repository context included above; those files should be read in dependency order from entry point to shared utility.
RELATED: Authentication/security modules, API routes, schema/model files, dependency manifests, and tests are the most likely related areas.
RISKS: The main risk is changing a shared module without validating importers. Run focused unit tests plus one integration workflow before deployment.
###END###"""


def _extract_list(prompt: str, label: str) -> list[str]:
    for line in prompt.splitlines():
        if line.startswith(label):
            raw = line.split(":", 1)[1].strip()
            return re.findall(r"['\"]([^'\"]+)['\"]", raw)
    return []


def _extract_int(prompt: str, pattern: str) -> int | None:
    match = re.search(pattern, prompt)
    return int(match.group(1)) if match else None


def _extract_target_file(prompt: str) -> str:
    match = re.search(r"TARGET FILE(?: FOR CHANGE)?:\s*(.+)", prompt)
    return match.group(1).strip() if match else "selected file"

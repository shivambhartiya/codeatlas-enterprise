"""
Architecture Intelligence Engine powered by IBM Bob.
"""

from __future__ import annotations

import json
import re

from core.watsonx import local_bob_generate, watsonx_generate
from utils.context_builder import build_architecture_context


async def analyze_architecture(repo_data: dict) -> dict:
    """Use IBM Bob to generate full architecture analysis."""
    context = build_architecture_context(repo_data)

    prompt = _bob_architecture_prompt(context)

    response = await watsonx_generate(
        prompt,
        max_tokens=3500,
        use_code_model=True,
        working_dir=repo_data.get("repo_path"),
    )
    parsed = _parse_json_object(response)
    if parsed.get("error"):
        retry_response = await watsonx_generate(
            _bob_architecture_prompt(context, retry=True),
            max_tokens=3500,
            use_code_model=True,
            working_dir=repo_data.get("repo_path"),
        )
        parsed = _parse_json_object(retry_response)
        if not parsed.get("error"):
            response = retry_response

    normalized = _normalize_bob_analysis(parsed, repo_data, response)
    if normalized.get("core_services"):
        normalized["analysis_source"] = "ibm_bob"
        return _finalize_architecture_output(normalized, repo_data)

    fallback = _normalize_bob_analysis(_parse_json_object(local_bob_generate(prompt)), repo_data, "")
    fallback["analysis_source"] = "repository_scan_fallback"
    if fallback.get("core_services"):
        return _finalize_architecture_output(fallback, repo_data)
    return fallback


def _parse_json_object(response: str) -> dict:
    cleaned = response.strip()
    cleaned = re.sub(r"^```(?:json)?|```$", "", cleaned, flags=re.IGNORECASE | re.MULTILINE).strip()
    json_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not json_match:
        return {"error": "Analysis failed", "raw": response, "core_services": [], "critical_dependencies": []}
    try:
        return json.loads(json_match.group())
    except json.JSONDecodeError:
        return {"error": "Analysis JSON parse failed", "raw": response, "core_services": [], "critical_dependencies": []}


def _bob_architecture_prompt(context: str, retry: bool = False) -> str:
    retry_line = "This is a retry. Your previous response was not JSON. " if retry else ""
    return f"""{retry_line}Analyze ONLY this repository context and output the architecture JSON now.
Do not introduce yourself. Do not say you are ready. Do not ask a follow-up question.
Do not save files, edit files, or describe CodeAtlas unless the repository itself is CodeAtlas.
Return ONLY valid JSON. No markdown fences.

REPOSITORY CONTEXT:
{context}

Required top-level JSON fields:
- architecture_type
- summary
- core_services
- entry_points
- business_workflows
- critical_dependencies
- risk_areas
- tech_decisions
- onboarding_priority
- mermaid_diagram

Make every service, workflow, dependency, and risk specific to this repository's actual files and domain.
For business_workflows, return exactly ONE item named "Unified Project Workflow". It must be a single end-to-end workflow for the whole project, not separate workflows for features, modules, or layers. Its steps should connect the user/client entry point, frontend/client code, API/routing layer, core services/tools, storage/state, and final user-facing result.
For mermaid_diagram, return a rich Mermaid flowchart TD with a top-level title matching the repository/project name (never "unnamed"), a Tech Stack section listing detected frameworks/libraries, and concrete React modules (pages, components, routing, API client, state) plus backend modules when present. Use quoted node labels. Do not return a generic two-node frontend/backend-only diagram.
###END###"""


def _normalize_bob_analysis(parsed: dict, repo_data: dict, raw_response: str) -> dict:
    """Convert Bob's rich/free JSON into the frontend graph schema."""
    if not isinstance(parsed, dict):
        return {"error": "Analysis failed", "raw": raw_response, "core_services": [], "critical_dependencies": []}
    if parsed.get("error"):
        return parsed

    if parsed.get("core_services"):
        return _coerce_direct_schema(parsed, repo_data)

    services = []
    dependencies = []
    service_ids = set()

    def add_service(name: str, service_type: str, description: str, files: list[str] | None = None, critical: bool = True) -> str:
        name = _pretty_service_name(name)
        service_id = _service_id(name)
        original_id = service_id
        counter = 2
        while service_id in service_ids:
            service_id = f"{original_id}_{counter}"
            counter += 1
        service_ids.add(service_id)
        services.append(
            {
                "id": service_id,
                "name": name,
                "type": service_type,
                "description": description,
                "critical": critical,
                "files": _clean_file_list(files or _files_for_service(repo_data, name)),
            }
        )
        return service_id

    architecture = parsed.get("architecture", {}) if isinstance(parsed.get("architecture"), dict) else {}
    repository = parsed.get("repository", {}) if isinstance(parsed.get("repository"), dict) else {}
    backend = parsed.get("backendStructure", {}) if isinstance(parsed.get("backendStructure"), dict) else {}
    security = parsed.get("securityModel", {}) if isinstance(parsed.get("securityModel"), dict) else {}
    endpoints = parsed.get("apiEndpoints", []) if isinstance(parsed.get("apiEndpoints"), list) else []
    components = parsed.get("components", {}) if isinstance(parsed.get("components"), dict) else {}

    component_ids = {}
    for component in architecture.get("components", []) if isinstance(architecture.get("components"), list) else []:
        if not isinstance(component, dict):
            continue
        name = component.get("name") or component.get("technology") or "Runtime Component"
        description = component.get("purpose") or component.get("technology") or f"{name} runtime component."
        component_ids[name.lower()] = add_service(name, _infer_type(name, description), description)

    frontend_component = components.get("frontend") if isinstance(components.get("frontend"), dict) else {}
    if frontend_component:
        ui_components = frontend_component.get("ui_components") or frontend_component.get("components") or []
        frontend_location = frontend_component.get("location", "frontend/src")
        files = [
            frontend_component.get("entry_point"),
            frontend_component.get("root_component"),
            *_files_matching(repo_data, (frontend_location,))[:4],
            *_files_matching(repo_data, ("frontend/src/components", "frontend/src/lib"))[:6],
        ]
        description = (
            f"{frontend_component.get('framework') or frontend_component.get('technology') or 'Frontend'} "
            f"{frontend_component.get('type', 'application')} built with "
            f"{frontend_component.get('build_tool', 'the detected build tool')}. "
            f"Key UI modules include {', '.join(_stringify_items(ui_components[:6]))}."
            if isinstance(ui_components, list) and ui_components
            else f"{frontend_component.get('framework') or frontend_component.get('technology') or 'Frontend'} user interface for repository workflows."
        )
        component_ids["frontend"] = add_service(
            "Frontend Experience",
            "frontend",
            description,
            _dedupe([file for file in files if file])[:8],
        )
        frontend_libraries = frontend_component.get("libraries", {})
        if isinstance(frontend_libraries, dict):
            for library_name, library_value in frontend_libraries.items():
                file_path = str(library_value) if str(library_value).endswith((".js", ".jsx", ".ts", ".tsx", ".py")) else ""
                component_ids[f"frontend_{library_name.lower()}"] = add_service(
                    _humanize(f"frontend_{library_name}"),
                    _infer_type(library_name, str(library_value)),
                    str(library_value) if not file_path else f"Frontend library module `{file_path}`.",
                    [file_path] if file_path else _files_for_service(repo_data, library_name),
                    critical=library_name.lower() in {"api", "crypto"},
                )

    backend_component = components.get("backend") if isinstance(components.get("backend"), dict) else {}
    if backend_component:
        api_layer = backend_component.get("api_layer") or backend_component.get("api") or {}
        api_layer = api_layer if isinstance(api_layer, dict) else {}
        backend_files = [
            backend_component.get("entry_point"),
            backend_component.get("configuration"),
            api_layer.get("routes"),
            api_layer.get("location"),
        ]
        component_ids["backend"] = add_service(
            "Backend API Runtime",
            "backend",
            (
                f"{backend_component.get('framework') or backend_component.get('technology') or 'Backend'} REST API server in "
                f"{backend_component.get('language', 'the detected language')} with entry point "
                f"`{backend_component.get('entry_point', 'unknown')}`."
            ),
            _dedupe([file for file in backend_files if file]),
        )
        if api_layer.get("routes") or api_layer.get("location"):
            component_ids["api_routes"] = add_service(
                "REST API Route Surface",
                "api",
                api_layer.get("description", "REST API route layer that exposes backend capabilities to the frontend."),
                _dedupe([file for file in [api_layer.get("routes"), api_layer.get("location")] if file] + _files_matching(repo_data, ("routes.py", "api/"))[:4]),
            )

        backend_services = backend_component.get("services", {})
        if isinstance(backend_services, dict):
            for service_name, purpose in backend_services.items():
                service_id = add_service(
                    _humanize(service_name),
                    _infer_type(service_name, str(purpose)),
                    str(purpose),
                    _files_for_service(repo_data, service_name),
                )
                component_ids[service_name.lower()] = service_id
        elif isinstance(backend_services, list):
            for service in backend_services:
                if not isinstance(service, dict):
                    continue
                service_name = service.get("name", "backend_service")
                purpose = service.get("purpose", "Backend service module.")
                service_id = add_service(
                    _humanize(service_name),
                    _infer_type(service_name, str(purpose)),
                    str(purpose),
                    _files_for_service(repo_data, service_name),
                )
                component_ids[service_name.lower()] = service_id

        backend_structure = backend_component.get("structure") if isinstance(backend_component.get("structure"), dict) else {}
        structured_api = backend_structure.get("api_layer") or backend_structure.get("api") or {}
        structured_api = structured_api if isinstance(structured_api, dict) else {}
        if structured_api and "api_routes" not in component_ids:
            structured_files = [
                _join_module_file(structured_api.get("location", ""), item)
                for item in structured_api.get("files", [])
                if isinstance(item, str)
            ]
            component_ids["api_routes"] = add_service(
                "REST API Route Surface",
                "api",
                structured_api.get("purpose", "HTTP endpoint definitions and request handling."),
                structured_files or _files_matching(repo_data, ("routes.py", "api/"))[:4],
            )

        structured_service_layer = backend_structure.get("service_layer") or backend_structure.get("services") or {}
        structured_service_layer = structured_service_layer if isinstance(structured_service_layer, dict) else {}
        structured_services = structured_service_layer.get("services") or structured_service_layer.get("modules") or {}
        if isinstance(structured_services, dict):
            for service_name, purpose in structured_services.items():
                if service_name.lower() in component_ids:
                    continue
                service_id = add_service(
                    _humanize(service_name),
                    _infer_type(service_name, str(purpose)),
                    str(purpose),
                    _files_for_service(repo_data, service_name),
                )
                component_ids[service_name.lower()] = service_id
        elif isinstance(structured_services, list):
            for service in structured_services:
                if not isinstance(service, dict):
                    continue
                service_name = service.get("name", "backend_service")
                if service_name.lower() in component_ids:
                    continue
                purpose = service.get("purpose", "Backend service module.")
                service_id = add_service(
                    _humanize(service_name),
                    _infer_type(service_name, str(purpose)),
                    str(purpose),
                    _files_for_service(repo_data, service_name),
                )
                component_ids[service_name.lower()] = service_id

        structured_utilities = backend_structure.get("utilities") if isinstance(backend_structure.get("utilities"), dict) else {}
        if structured_utilities:
            for utility_file in structured_utilities.get("files", []) if isinstance(structured_utilities.get("files"), list) else []:
                utility_path = _join_module_file(structured_utilities.get("location", ""), str(utility_file))
                utility_key = _service_key_from_file(utility_path)
                if utility_key in component_ids:
                    continue
                component_ids[utility_key] = add_service(
                    _humanize(utility_key),
                    "utility",
                    structured_utilities.get("purpose", "Backend utility module."),
                    [utility_path],
                    critical=False,
                )

        backend_utilities = backend_component.get("utilities", {})
        if isinstance(backend_utilities, dict):
            for utility_name, purpose in backend_utilities.items():
                service_id = add_service(
                    _humanize(utility_name),
                    "utility",
                    str(purpose),
                    _files_for_service(repo_data, utility_name),
                    critical=False,
                )
                component_ids[utility_name.lower()] = service_id

    security_tools = components.get("security_tools") if isinstance(components.get("security_tools"), dict) else {}
    security_infrastructure = components.get("security_infrastructure") if isinstance(components.get("security_infrastructure"), dict) else {}
    if security_infrastructure:
        security_tools = {**security_tools, **security_infrastructure}
    external_tools = parsed.get("external_tools") if isinstance(parsed.get("external_tools"), dict) else {}
    if external_tools:
        security_tools = {**security_tools, **external_tools}
    for tool_name, details in security_tools.items():
        if not isinstance(details, dict):
            continue
        display_name = details.get("tool") or _humanize(tool_name)
        files = [
            details.get("config_path"),
            details.get("config_location"),
            details.get("setup_script"),
            details.get("alert_log"),
            details.get("installer"),
            details.get("integration"),
        ]
        service_id = add_service(
            display_name,
            _infer_type(display_name, details.get("description", "")),
            f"{details.get('type', display_name)}: {details.get('description', 'Security tool integration.')}",
            _dedupe([file for file in files if file] + _files_for_service(repo_data, tool_name))[:6],
        )
        component_ids[tool_name.lower()] = service_id
        component_ids[display_name.lower()] = service_id

    _add_directory_structure_services(parsed, repo_data, add_service, component_ids)
    _add_integration_point_services(parsed, repo_data, add_service, component_ids)
    _add_repo_file_services(repo_data, add_service, component_ids)

    if backend.get("entryPoint") or backend.get("apiModule"):
        backend_id = component_ids.get("backend") or add_service(
            "Backend API Runtime",
            "backend",
            f"Application backend entry point `{backend.get('entryPoint', 'unknown')}` with API module `{backend.get('apiModule', 'unknown')}`.",
            [item for item in [backend.get("entryPoint"), backend.get("apiModule")] if item],
        )
        component_ids["backend"] = backend_id

    frontend_files = _files_matching(repo_data, ("frontend/src", "src/App", "src/main", "components"))
    if frontend_files and "frontend" not in component_ids:
        component_ids["frontend"] = add_service(
            "Frontend Dashboard",
            "frontend",
            "User-facing React/Vite dashboard that visualizes system state, threats, scans, and defense controls.",
            frontend_files[:6],
        )

    api_id = component_ids.get("api_routes")
    if endpoints:
        api_id = add_service(
            "API Route Surface",
            "api",
            f"HTTP API surface with {len(endpoints)} detected endpoints including {', '.join(_endpoint_names(endpoints[:4]))}.",
            _files_matching(repo_data, ("routes", "api", "app.py"))[:6],
        )

    for item in backend.get("services", []) if isinstance(backend.get("services"), list) else []:
        if not isinstance(item, dict):
            continue
        name = item.get("name", "Backend Service")
        purpose = item.get("purpose", "Backend service module.")
        add_service(_humanize(name), _infer_type(name, purpose), purpose)

    if security:
        add_service(
            "Security and Encryption Model",
            "auth",
            _security_description(security),
            _files_matching(repo_data, ("crypto", "security", "key", "auth"))[:6],
        )

    if not services:
        fallback = _parse_json_object(local_bob_generate(_fallback_prompt(repo_data)))
        return fallback

    ids_by_type = {}
    for service in services:
        ids_by_type.setdefault(service["type"], []).append(service["id"])

    frontend_id = ids_by_type.get("frontend", [None])[0]
    backend_id = component_ids.get("backend") or ids_by_type.get("backend", [None])[0]
    database_id = ids_by_type.get("database", [None])[0]
    auth_id = ids_by_type.get("auth", [None])[0]
    service_by_id = {service["id"]: service for service in services}

    if frontend_id and backend_id:
        dependencies.append(_dep(frontend_id, backend_id, "api_call", "Frontend dashboard calls backend APIs for telemetry, scans, alerts, and defense actions."))
    if backend_id and api_id:
        dependencies.append(_dep(backend_id, api_id, "imports", "Backend runtime registers and serves the API route surface."))
    if api_id:
        for service in services:
            if service["id"] not in {api_id, frontend_id, backend_id, database_id} and service["type"] in {"backend", "utility", "auth", "middleware"}:
                dependencies.append(_dep(api_id, service["id"], "imports", f"API handlers delegate to {service['name']} for domain behavior."))
    if database_id:
        for service in services:
            if service["id"] != database_id and _has_any(service["name"] + service["description"], ("storage", "store", "database", "event")):
                dependencies.append(_dep(service["id"], database_id, "database", f"{service['name']} persists or retrieves operational state."))
    if auth_id and frontend_id:
        dependencies.append(_dep(frontend_id, auth_id, "api_call", "Client participates in the security/encryption handshake before protected API workflows."))

    if api_id:
        for key, service_id in component_ids.items():
            if key.endswith("_service") and service_id in service_by_id:
                dependencies.append(_dep(api_id, service_id, "api_call", f"API routes call {service_by_id[service_id]['name']} for request handling."))

    for source_key, target_key, dep_type, description in [
        ("nmap_service", "nmap", "integration", "Network scanning service invokes Nmap for discovery and security auditing."),
        ("snort_service", "snort", "integration", "Intrusion detection service consumes Snort alerts and detection output."),
        ("simulation_service", "defense_service", "imports", "Simulation workflows exercise defense mechanisms and attack scenarios."),
        ("defense_service", "rule_engine", "imports", "Defense logic evaluates rule engine decisions before action."),
        ("snort_service", "rule_engine", "imports", "Threat alerts are evaluated against security rules."),
        ("crypto_service", "storage_service", "database", "Secure channel material and generated artifacts are persisted through storage."),
    ]:
        source = component_ids.get(source_key)
        target = component_ids.get(target_key)
        if source and target:
            dependencies.append(_dep(source, target, dep_type, description))

    workflows = _normalize_workflows(parsed, services)
    risks = _normalize_risks(parsed, services)
    entry_points = _entry_points(repo_data, backend)
    tech_decisions = _tech_decisions(parsed, repo_data)
    onboarding = entry_points + [file for service in services for file in service.get("files", [])]

    project = parsed.get("project", {}) if isinstance(parsed.get("project"), dict) else {}
    repo_name = (
        repository.get("fullName")
        or repository.get("name")
        or project.get("name")
        or parsed.get("system_name")
        or repo_data.get("github_url", "Repository")
    )
    pattern = architecture.get("pattern") or parsed.get("architecture_type") or "Modular application"

    result = {
        "architecture_type": _architecture_type(pattern),
        "summary": _summary(parsed, repo_name, pattern),
        "core_services": services[:12],
        "entry_points": entry_points[:10],
        "business_workflows": workflows,
        "critical_dependencies": _dedupe_dependencies(dependencies)[:18],
        "risk_areas": risks[:8],
        "tech_decisions": tech_decisions[:10],
        "onboarding_priority": _dedupe(onboarding)[:12],
        "bob_raw_analysis": parsed,
    }
    result["mermaid_diagram"] = _extract_mermaid(parsed) or _build_mermaid_diagram(result, repo_data)
    return result


def _fallback_prompt(repo_data: dict) -> str:
    return f"""REPOSITORY CONTEXT:
{build_architecture_context(repo_data)}

Return architecture JSON."""


def _coerce_direct_schema(parsed: dict, repo_data: dict) -> dict:
    services = []
    name_to_id = {}
    for index, service in enumerate(parsed.get("core_services") or []):
        if not isinstance(service, dict):
            continue
        name = _pretty_service_name(service.get("name") or service.get("label") or service.get("id") or f"Service {index + 1}")
        description = service.get("description") or service.get("purpose") or f"{name} repository service."
        service_id = service.get("id") or _service_id(name)
        if any(item["id"] == service_id for item in services):
            service_id = f"{service_id}_{index + 1}"
        name_to_id[name.lower()] = service_id
        name_to_id[service_id.lower()] = service_id
        services.append(
            {
                "id": service_id,
                "name": name,
                "type": service.get("type") or _infer_type(name, description),
                "description": description,
                "critical": bool(service.get("critical", True)),
                "files": _clean_file_list(service.get("files") or _files_for_service(repo_data, name)),
            }
        )

    dependencies = []
    for dep in parsed.get("critical_dependencies") or []:
        if not isinstance(dep, dict):
            continue
        source = str(dep.get("from", "")).lower()
        target = str(dep.get("to", "")).lower()
        source_id = name_to_id.get(source) or dep.get("from")
        target_id = name_to_id.get(target) or dep.get("to")
        if source_id and target_id:
            dependencies.append(
                {
                    "from": source_id,
                    "to": target_id,
                    "type": dep.get("type", "imports"),
                    "description": dep.get("description", ""),
                }
            )

    parsed["core_services"] = services
    parsed["critical_dependencies"] = _dedupe_dependencies(dependencies)
    parsed["business_workflows"] = _build_unified_project_workflows(parsed, services, _clean_workflows(parsed.get("business_workflows", [])))
    parsed.setdefault("risk_areas", [])
    parsed.setdefault("tech_decisions", [])
    parsed.setdefault("onboarding_priority", _dedupe([file for service in services for file in service.get("files", [])])[:12])
    parsed["mermaid_diagram"] = _extract_mermaid(parsed) or _build_mermaid_diagram(parsed, repo_data)
    return parsed


def _add_directory_structure_services(parsed: dict, repo_data: dict, add_service, component_ids: dict) -> None:
    directory_structure = parsed.get("directory_structure") if isinstance(parsed.get("directory_structure"), dict) else {}
    backend = directory_structure.get("backend") if isinstance(directory_structure.get("backend"), dict) else {}
    frontend = directory_structure.get("frontend") if isinstance(directory_structure.get("frontend"), dict) else {}

    backend_modules = backend.get("modules") if isinstance(backend.get("modules"), dict) else {}
    api_module = backend_modules.get("api") if isinstance(backend_modules.get("api"), dict) else {}
    if api_module and "api_routes" not in component_ids:
        files = _module_files(api_module)
        component_ids["api_routes"] = add_service(
            "REST API Route Surface",
            "api",
            api_module.get("description", "REST API routes and endpoints."),
            files,
        )

    service_module = backend_modules.get("services") if isinstance(backend_modules.get("services"), dict) else {}
    for file_path, purpose in _module_described_files(service_module):
        service_key = _service_key_from_file(file_path)
        if service_key in component_ids:
            continue
        component_ids[service_key] = add_service(
            _humanize(service_key),
            _infer_type(service_key, purpose),
            purpose,
            [file_path],
        )

    utility_module = backend_modules.get("utils") if isinstance(backend_modules.get("utils"), dict) else {}
    for file_path, purpose in _module_described_files(utility_module):
        utility_key = _service_key_from_file(file_path)
        if utility_key in component_ids:
            continue
        component_ids[utility_key] = add_service(
            _humanize(utility_key),
            "utility",
            purpose,
            [file_path],
            critical=False,
        )

    frontend_modules = frontend.get("modules") if isinstance(frontend.get("modules"), dict) else {}
    lib_module = frontend_modules.get("lib") if isinstance(frontend_modules.get("lib"), dict) else {}
    for file_path, purpose in _module_described_files(lib_module):
        key = _service_key_from_file(file_path)
        if key in component_ids:
            continue
        component_ids[key] = add_service(
            _humanize(key),
            _infer_type(key, purpose),
            purpose,
            [file_path],
            critical=key in {"api", "crypto"},
        )

    config = directory_structure.get("config") if isinstance(directory_structure.get("config"), dict) else {}
    subdirectories = config.get("subdirectories") if isinstance(config.get("subdirectories"), dict) else {}
    snort_config = subdirectories.get("snort") if isinstance(subdirectories.get("snort"), dict) else {}
    if snort_config and "snort_config" not in component_ids:
        component_ids["snort_config"] = add_service(
            "Snort Configuration",
            "middleware",
            snort_config.get("description", "Snort IDS configuration and alert log files."),
            _module_files(snort_config),
            critical=False,
        )


def _add_integration_point_services(parsed: dict, repo_data: dict, add_service, component_ids: dict) -> None:
    integration_points = parsed.get("integration_points") if isinstance(parsed.get("integration_points"), dict) else {}
    for key, details in integration_points.items():
        if not isinstance(details, dict):
            continue
        service_key = key.lower()
        if service_key in component_ids:
            continue
        files = [details.get("interface"), details.get("config"), details.get("setup"), details.get("client"), details.get("server")]
        description = details.get("purpose") or details.get("description") or f"{_humanize(key)} integration point."
        component_ids[service_key] = add_service(
            _humanize(key),
            _infer_type(key, description),
            description,
            _dedupe([file for file in files if file] + _files_for_service(repo_data, key))[:6],
        )


def _add_repo_file_services(repo_data: dict, add_service, component_ids: dict) -> None:
    for file_info in repo_data.get("structure", {}).get("files", []):
        path = file_info.get("path", "")
        normalized = path.replace("\\", "/").lower()
        filename = normalized.split("/")[-1]
        if filename == "__init__.py":
            continue
        service_key = _service_key_from_file(path)

        if ("/services/" in normalized or filename.endswith("_service.py") or filename in {"rule_engine.py"}) and service_key not in component_ids:
            component_ids[service_key] = add_service(
                _humanize(service_key),
                _infer_type(service_key, service_key),
                f"Repository service module `{path}` detected from the scanned codebase.",
                [path],
            )

        if filename == "routes.py" and "api_routes" not in component_ids:
            component_ids["api_routes"] = add_service(
                "REST API Route Surface",
                "api",
                f"Repository API route module `{path}` detected from the scanned codebase.",
                [path],
            )

        if filename in {"networking.py", "utils.py", "helpers.py"} and service_key not in component_ids:
            component_ids[service_key] = add_service(
                _humanize(service_key),
                "utility",
                f"Repository utility module `{path}` detected from the scanned codebase.",
                [path],
                critical=False,
            )


def _module_described_files(module: dict) -> list[tuple[str, str]]:
    if not module:
        return []
    base_path = module.get("path", "")
    result = []
    for item in module.get("files", []) if isinstance(module.get("files"), list) else []:
        file_name, description = _split_file_entry(str(item))
        result.append((_join_module_file(base_path, file_name), description or module.get("description", "Repository module.")))
    return result


def _module_files(module: dict) -> list[str]:
    return [file_path for file_path, _ in _module_described_files(module)] or ([module["path"]] if module.get("path") else [])


def _split_file_entry(entry: str) -> tuple[str, str]:
    if " - " in entry:
        file_name, description = entry.split(" - ", 1)
        return file_name.strip(), description.strip()
    return entry.strip(), ""


def _join_module_file(base_path: str, file_name: str) -> str:
    if "/" in file_name or "\\" in file_name or not base_path:
        return file_name.replace("\\", "/")
    return f"{base_path.rstrip('/')}/{file_name}".replace("\\", "/")


def _service_key_from_file(file_path: str) -> str:
    filename = file_path.replace("\\", "/").split("/")[-1]
    return re.sub(r"\.[^.]+$", "", filename).lower()


def _service_id(name: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "_", name.lower()).strip("_")
    return value or "service"


def _humanize(value: str) -> str:
    return re.sub(r"[_-]+", " ", value).strip().title()


def _pretty_service_name(value: str) -> str:
    """Turn Bob/file-derived service identifiers into readable service names."""
    text = _humanize(str(value or "").strip())
    if not text:
        return "Service"

    replacements = {
        "Api": "API",
        "Rest": "REST",
        "Ids": "IDS",
        "Nmap": "Nmap",
        "Snort": "Snort",
        "Ui": "UI",
        "Uuid": "UUID",
        "Json": "JSON",
        "Crypto Service": "Crypto Service",
        "Defense Service": "Defense Service",
        "Nmap Service": "Nmap Service",
        "Snort Service": "Snort Service",
        "Simulation Service": "Simulation Service",
        "Storage Service": "Storage Service",
        "Rule Engine": "Rule Engine",
    }
    for old, new in replacements.items():
        text = re.sub(rf"\b{re.escape(old)}\b", new, text)
    text = re.sub(r"\b(Crypto|Defense|Nmap|Snort|Simulation|Storage|Auth|API)\s*service\b", r"\1 Service", text, flags=re.IGNORECASE)
    text = re.sub(r"\bRule\s*engine\b", "Rule Engine", text, flags=re.IGNORECASE)
    return text


def _infer_type(name: str, description: str) -> str:
    combined = f"{name} {description}".lower()
    if _has_any(combined, ("frontend", "react", "vite", "dashboard", "ui")):
        return "frontend"
    if _has_any(combined, ("database", "sqlite", "postgres", "mysql", "storage", "persist")):
        return "database"
    if _has_any(combined, ("api", "route", "endpoint", "flask", "fastapi")):
        return "api"
    if _has_any(combined, ("auth", "security", "crypto", "encryption", "key", "rsa", "aes")):
        return "auth"
    if _has_any(combined, ("notification", "alert")):
        return "notification"
    if _has_any(combined, ("middleware", "firewall", "defense", "nmap", "snort", "rule", "simulation", "scan", "scanner", "intrusion", "threat")):
        return "backend"
    return "utility"


def _files_for_service(repo_data: dict, name: str) -> list[str]:
    tokens = [token for token in re.split(r"[^a-zA-Z0-9]+", name.lower()) if len(token) >= 3]
    files = []
    for file_info in repo_data["structure"]["files"]:
        path = file_info["path"].lower()
        if any(token in path for token in tokens):
            files.append(file_info["path"])
    return files[:6]


def _files_matching(repo_data: dict, tokens: tuple[str, ...]) -> list[str]:
    return [file_info["path"] for file_info in repo_data["structure"]["files"] if _has_any(file_info["path"], tokens)]


def _endpoint_names(endpoints: list[dict]) -> list[str]:
    result = []
    for endpoint in endpoints:
        if isinstance(endpoint, dict):
            method = endpoint.get("method", "")
            path = endpoint.get("path", "")
            result.append(f"{method} {path}".strip())
    return [item for item in result if item]


def _security_description(security: dict) -> str:
    encryption = security.get("encryption", {}) if isinstance(security.get("encryption"), dict) else {}
    parts = []
    for key in ("asymmetric", "symmetric", "flow"):
        if encryption.get(key):
            parts.append(str(encryption[key]))
    if security.get("keyStorage"):
        parts.append(f"Key storage: {security['keyStorage']}")
    return " ".join(parts) or "Security, authentication, and cryptographic boundaries."


def _dep(source: str, target: str, dep_type: str, description: str) -> dict:
    return {"from": source, "to": target, "type": dep_type, "description": description}


def _normalize_workflows(parsed: dict, services: list[dict]) -> list[dict]:
    service_ids = [service["id"] for service in services[:6]]
    architecture = parsed.get("architecture", {}) if isinstance(parsed.get("architecture"), dict) else {}
    workflows = []

    data_flow = parsed.get("data_flow") if isinstance(parsed.get("data_flow"), dict) else {}
    flow_list = data_flow.get("flow") if isinstance(data_flow.get("flow"), list) else []
    if flow_list:
        workflows.append(
            {
                "name": data_flow.get("description", "System Data Flow").title(),
                "steps": [str(step) for step in flow_list],
                "services_involved": service_ids,
            }
        )
    for flow_name, flow_description in data_flow.items():
        if flow_name in {"flow", "description"}:
            continue
        steps = _split_flow_steps(str(flow_description))
        workflows.append(
            {
                "name": _humanize(flow_name),
                "steps": steps if len(steps) > 1 else [str(flow_description)],
                "services_involved": service_ids,
            }
        )

    closed_loop = parsed.get("closed_loop_architecture") if isinstance(parsed.get("closed_loop_architecture"), dict) else {}
    phases = closed_loop.get("phases") if isinstance(closed_loop.get("phases"), list) else []
    if phases:
        workflows.append(
            {
                "name": "Closed Loop Defense Workflow",
                "steps": [
                    f"{phase.get('phase')}: {_join_phase_items(phase.get('actions') or phase.get('sources') or [phase.get('component', '')])}"
                    for phase in phases
                    if isinstance(phase, dict)
                ],
                "services_involved": service_ids,
            }
        )

    security_model = parsed.get("security_model") if isinstance(parsed.get("security_model"), dict) else {}
    security_flow = security_model.get("data_flow") if isinstance(security_model.get("data_flow"), list) else []
    if security_flow:
        workflows.append(
            {
                "name": "Secure Communication Flow",
                "steps": [str(step) for step in security_flow],
                "services_involved": service_ids,
            }
        )

    raw_features = parsed.get("key_features")
    key_features = raw_features if isinstance(raw_features, dict) else {}
    if isinstance(raw_features, list) and raw_features:
        workflows.append(
            {
                "name": "Key Product Capabilities",
                "steps": [_stringify_item(feature) for feature in raw_features[:8]],
                "services_involved": service_ids,
            }
        )
    for feature_name, feature in list(key_features.items())[:4]:
        if not isinstance(feature, dict):
            workflows.append(
                {
                    "name": _humanize(feature_name),
                    "steps": [str(feature)],
                    "services_involved": service_ids,
                }
            )
            continue
        components = feature.get("components") if isinstance(feature.get("components"), list) else []
        if components:
            workflows.append(
                {
                    "name": _humanize(feature_name),
                    "steps": [feature.get("description", _humanize(feature_name)), *[str(component) for component in components]],
                    "services_involved": service_ids,
                }
            )

    pipeline = architecture.get("closedLoopPipeline")
    if isinstance(pipeline, list) and pipeline:
        workflows.append(
            {
                "name": "Closed-Loop Security Pipeline",
                "steps": [str(step).split(":", 1)[-1].strip() if ":" in str(step) else str(step) for step in pipeline],
                "services_involved": service_ids,
            }
        )

    if isinstance(parsed.get("apiEndpoints"), list) and parsed["apiEndpoints"]:
        workflows.append(
            {
                "name": "Secure API Request Flow",
                "steps": ["Frontend issues request", "Backend route validates input", "Service module processes action", "State or telemetry updates", "Dashboard renders result"],
                "services_involved": service_ids,
            }
        )

    if len(workflows) < 5:
        workflows.extend(_derive_workflows_from_services(services))

    if not workflows:
        workflows.append({"name": "Application Runtime Flow", "steps": ["Start runtime", "Handle request or UI event", "Invoke service logic", "Return response"], "services_involved": service_ids})

    return _build_unified_project_workflows(parsed, services, workflows)


def _normalize_risks(parsed: dict, services: list[dict]) -> list[dict]:
    risks = []
    security_architecture = parsed.get("security_architecture") if isinstance(parsed.get("security_architecture"), dict) else {}
    defense_layers = security_architecture.get("defense_layers") if isinstance(security_architecture.get("defense_layers"), list) else []
    if defense_layers:
        risks.append(
            {
                "name": "Security Defense Pipeline",
                "severity": "high",
                "description": "Defense layers such as network scanning, intrusion detection, encrypted channels, and rule evaluation are central to the system and need end-to-end tests.",
                "files": [],
            }
        )
    if isinstance(parsed.get("operationalModes"), dict):
        risks.append(
            {
                "name": "Operational Mode Safety",
                "severity": "high",
                "description": "Switching from dry-run to active mode can change system behavior and should be verified carefully.",
                "files": [],
            }
        )
    for service in services:
        if _has_any(service["name"] + service["description"], ("security", "crypto", "firewall", "defense", "storage", "database")):
            risks.append(
                {
                    "name": service["name"],
                    "severity": "high" if service["type"] in {"auth", "database"} else "medium",
                    "description": f"Changes to {service['name']} affect critical system behavior: {service['description']}",
                    "files": service.get("files", [])[:4],
                }
            )
    return risks or [
        {
            "name": "Shared Service Changes",
            "severity": "medium",
            "description": "Shared service modules can impact multiple user workflows and should be tested end to end.",
            "files": [],
        }
    ]


def _derive_workflows_from_services(services: list[dict]) -> list[dict]:
    service_names = {service["id"]: service["name"] for service in services}

    def find(*tokens: str) -> str | None:
        for service in services:
            combined = f"{service.get('id', '')} {service.get('name', '')} {service.get('description', '')}".lower()
            if any(token in combined for token in tokens):
                return service["id"]
        return None

    frontend = find("frontend", "react", "dashboard")
    api = find("api", "route")
    nmap = find("nmap", "scanner")
    snort = find("snort", "intrusion")
    rules = find("rule")
    simulation = find("simulation")
    defense = find("defense", "firewall")
    crypto = find("crypto", "encryption", "secure")
    storage = find("storage", "sqlite", "database")

    workflows = []
    if frontend and api and nmap:
        workflows.append(
            {
                "name": "Network Scan Workflow",
                "steps": [
                    f"{service_names[frontend]} requests scan",
                    f"{service_names[api]} accepts scan request",
                    f"{service_names[nmap]} runs network discovery",
                    f"{service_names.get(storage, 'Storage')} records scan result" if storage else "Scan results return to dashboard",
                    f"{service_names[frontend]} visualizes network activity",
                ],
                "services_involved": [item for item in [frontend, api, nmap, storage] if item],
            }
        )
    if frontend and api and snort:
        workflows.append(
            {
                "name": "Threat Detection Workflow",
                "steps": [
                    "Network traffic reaches IDS tooling",
                    f"{service_names[snort]} processes alerts",
                    f"{service_names.get(rules, 'Rule Engine')} scores threat severity" if rules else "Threat severity is evaluated",
                    f"{service_names[api]} sends alert state",
                    f"{service_names[frontend]} displays threat alerts",
                ],
                "services_involved": [item for item in [snort, rules, api, frontend] if item],
            }
        )
    if frontend and api and simulation and defense:
        workflows.append(
            {
                "name": "Defense Simulation Workflow",
                "steps": [
                    f"{service_names[frontend]} starts simulation",
                    f"{service_names[api]} invokes simulation service",
                    f"{service_names[simulation]} generates scenario",
                    f"{service_names[defense]} applies or records defense action",
                    f"{service_names[frontend]} shows mission outcome",
                ],
                "services_involved": [item for item in [frontend, api, simulation, defense] if item],
            }
        )
    if frontend and api and crypto:
        workflows.append(
            {
                "name": "Secure Channel Workflow",
                "steps": [
                    f"{service_names[frontend]} starts secure channel flow",
                    "Client crypto prepares encrypted payload",
                    f"{service_names[api]} receives encrypted request",
                    f"{service_names[crypto]} handles cryptographic operation",
                    "Encrypted response returns to the UI",
                ],
                "services_involved": [item for item in [frontend, api, crypto] if item],
            }
        )
    return workflows


def _build_unified_project_workflows(parsed: dict, services: list[dict], candidate_workflows) -> list[dict]:
    system_name = (
        parsed.get("system_name")
        or parsed.get("full_name")
        or (parsed.get("repository", {}) if isinstance(parsed.get("repository"), dict) else {}).get("name")
        or "Project"
    )
    cleaned_candidates = _clean_workflows(candidate_workflows)
    steps: list[str] = []
    involved: list[str] = []

    def find_service(*tokens: str, service_type: str | None = None, avoid_types: set[str] | None = None) -> dict | None:
        normalized_tokens = tuple(token.lower() for token in tokens if token)
        avoid_types = avoid_types or set()

        def matches(service: dict, include_files: bool) -> bool:
            if service_type and service.get("type") != service_type:
                return False
            if service.get("type") in avoid_types:
                return False
            parts = [
                str(service.get("id", "")),
                str(service.get("name", "")),
                str(service.get("description", "")),
            ]
            if include_files:
                parts.append(" ".join(_stringify_items(service.get("files"))))
            combined = " ".join(parts).lower()
            return not normalized_tokens or any(token in combined for token in normalized_tokens)

        for service in services:
            if matches(service, include_files=False):
                return service
        for service in services:
            if matches(service, include_files=True):
                return service
        return None

    def add_step(service: dict | None, action: str | None = None, fallback: str | None = None) -> None:
        if service:
            label = action.format(name=service.get("name", "Service")) if action else str(service.get("name", "Service"))
            service_id = service.get("id")
            if service_id and service_id not in involved:
                involved.append(service_id)
        else:
            label = fallback or ""
        label = _stringify_item(label).strip()
        if label and label not in steps:
            steps.append(label)

    frontend = find_service("frontend", "react", "dashboard", "ui", service_type="frontend") or find_service("frontend", "react", "dashboard", "ui")
    frontend_client = find_service("api.js", "client", "frontend api")
    api = find_service("route", "api", "endpoint", service_type="api") or find_service("route", "api", "endpoint")
    backend = find_service("backend", "runtime", "server", service_type="backend")
    crypto = find_service("crypto", "encryption", "secure", service_type="auth") or find_service("crypto", "encryption", "secure")
    scanner = find_service("nmap", "scan", "scanner", avoid_types={"frontend"})
    detection = find_service("snort", "ids", "intrusion", "threat", avoid_types={"frontend"})
    rules = find_service("rule", "policy", "decision", avoid_types={"frontend"})
    simulation = find_service("simulation", "scenario", avoid_types={"frontend"})
    defense = find_service("defense", "firewall", "response", avoid_types={"frontend"})
    storage = find_service("storage", "database", "persist", service_type="database") or find_service("storage", "database", "persist", avoid_types={"frontend"})
    notification = find_service("alert", "notification", service_type="notification") or find_service("alert", "notification", avoid_types={"frontend"})

    add_step(frontend, "{name} captures the user action and presents the project dashboard.", "User starts the primary project workflow.")
    if frontend_client and (not frontend or frontend_client.get("id") != frontend.get("id")):
        add_step(frontend_client, "{name} prepares the client request and calls the backend API.")
    add_step(api, "{name} receives, validates, and routes the request.", "API or routing layer receives and validates the request.")
    if backend and backend.get("id") not in involved:
        add_step(backend, "{name} coordinates backend execution.")
    add_step(crypto, "{name} establishes or verifies secure communication.")
    add_step(scanner, "{name} performs network discovery or scanning.")
    add_step(detection, "{name} processes threat or intrusion signals.")
    add_step(rules, "{name} evaluates rules, severity, and decision logic.")
    add_step(simulation, "{name} models attack or defense scenarios.")
    add_step(defense, "{name} applies or records the defense response.")
    add_step(notification, "{name} prepares alerts or user notifications.")
    add_step(storage, "{name} persists telemetry, results, and workflow state.")

    if len(steps) < 5:
        for workflow in cleaned_candidates:
            for step in workflow.get("steps", []):
                if len(steps) >= 12:
                    break
                add_step(None, fallback=step)
            for service_id in workflow.get("services_involved", []):
                if service_id not in involved:
                    involved.append(service_id)

    if frontend:
        final = f"{frontend.get('name', 'Frontend')} renders the unified result, alerts, and next actions for the user."
    else:
        final = "The system returns the final result and next actions to the user."
    if final not in steps:
        steps.append(final)

    if len(steps) < 2:
        steps = ["Start project workflow", "Execute core repository services", "Return result to user"]

    return [
        {
            "name": "Unified Project Workflow",
            "steps": steps[:14],
            "services_involved": involved or [service.get("id") for service in services[:8] if service.get("id")],
            "description": f"Single end-to-end workflow for {system_name} across client, API, services, tools, storage, and output.",
        }
    ]


def _join_phase_items(items) -> str:
    if not isinstance(items, list):
        items = [items]
    labels = []
    for item in items:
        labels.append(_stringify_item(item))
    return ", ".join(label for label in labels if label)


def _entry_points(repo_data: dict, backend: dict) -> list[str]:
    entries = [backend.get("entryPoint")] if backend.get("entryPoint") else []
    for file_info in repo_data["structure"]["files"]:
        path = file_info["path"]
        if path.endswith(("main.py", "app.py", "server.js", "main.jsx", "main.tsx", "App.jsx", "App.tsx")):
            entries.append(path)
    return _dedupe([entry for entry in entries if entry])


def _tech_decisions(parsed: dict, repo_data: dict) -> list[str]:
    decisions = []
    architecture = parsed.get("architecture", {}) if isinstance(parsed.get("architecture"), dict) else {}
    security = parsed.get("securityModel", {}) if isinstance(parsed.get("securityModel"), dict) else {}
    security_architecture = parsed.get("security_architecture") if isinstance(parsed.get("security_architecture"), dict) else {}
    tech = repo_data["technologies"]
    patterns = parsed.get("architecture_patterns") if isinstance(parsed.get("architecture_patterns"), list) else []
    for pattern in patterns[:5]:
        decisions.append(str(pattern))
    if architecture.get("pattern"):
        decisions.append(f"Architecture pattern: {architecture['pattern']}.")
    if parsed.get("deployment_model"):
        decisions.append(f"Deployment model: {parsed['deployment_model']}.")
    if tech.get("frameworks"):
        decisions.append(f"Framework stack: {', '.join(tech['frameworks'])}.")
    if security or security_architecture:
        decisions.append("Security model is an explicit architectural boundary and should be tested as a workflow.")
    if isinstance(parsed.get("operationalModes"), dict):
        decisions.append("Operational mode selection is configuration-driven and affects runtime safety.")
    return decisions


def _architecture_type(pattern: str) -> str:
    lower = str(pattern).lower()
    if "full-stack" in lower:
        return "Full-Stack Web Application"
    if "client-server" in lower:
        return "Client-Server Application"
    if "micro" in lower:
        return "Microservices"
    if "serverless" in lower:
        return "Serverless"
    if "event" in lower or "pipeline" in lower:
        return "Event-Driven"
    if "client" in lower or "modular" in lower:
        return "Modular Monolith"
    return "Monolith"


def _summary(parsed: dict, repo_name: str, pattern: str) -> str:
    repository = parsed.get("repository", {}) if isinstance(parsed.get("repository"), dict) else {}
    project = parsed.get("project", {}) if isinstance(parsed.get("project"), dict) else {}
    system_name = parsed.get("full_name") or parsed.get("system_name") or repository.get("fullName") or repository.get("name") or repo_name
    purpose = repository.get("purpose") or project.get("description") or parsed.get("threat_model")
    security_architecture = parsed.get("security_architecture") if isinstance(parsed.get("security_architecture"), dict) else {}
    if not purpose and security_architecture.get("threat_model"):
        purpose = security_architecture["threat_model"]
    features = parsed.get("key_features", []) if isinstance(parsed.get("key_features"), list) else []
    if not features:
        features = parsed.get("coreFeatures", []) if isinstance(parsed.get("coreFeatures"), list) else []
    feature_text = f" Key capabilities include {', '.join(_stringify_items(features[:5]))}." if features else ""
    return f"{system_name} is organized as a {pattern}. {purpose or 'It combines user-facing flows, backend services, and operational modules into a cohesive application.'}{feature_text}"


def _extract_mermaid(parsed: dict) -> str:
    candidates = [
        parsed.get("mermaid_diagram"),
        parsed.get("mermaid"),
        parsed.get("architecture_mermaid"),
        parsed.get("diagram"),
    ]
    diagrams = parsed.get("diagrams") if isinstance(parsed.get("diagrams"), dict) else {}
    candidates.extend([diagrams.get("architecture"), diagrams.get("mermaid")])

    for candidate in candidates:
        if not isinstance(candidate, str):
            continue
        cleaned = candidate.strip()
        cleaned = re.sub(r"^```(?:mermaid)?|```$", "", cleaned, flags=re.IGNORECASE | re.MULTILINE).strip()
        if cleaned.lower().startswith(("flowchart", "graph", "sequenceDiagram".lower(), "classDiagram".lower())):
            return cleaned
    return ""


def _finalize_architecture_output(analysis: dict, repo_data: dict) -> dict:
    """Enrich React repos from the codebase scan and rebuild architecture artifacts."""
    if not analysis.get("core_services") and not _is_react_stack(repo_data):
        return analysis
    project_name = _repo_project_name(repo_data, analysis)
    if _is_react_stack(repo_data):
        analysis = _enrich_react_architecture(analysis, repo_data)
        chart = _build_structured_react_mermaid(analysis, repo_data, project_name)
    else:
        chart = _build_mermaid_diagram(analysis, repo_data)
        chart = _sanitize_mermaid(chart, project_name)
    analysis["mermaid_diagram"] = _apply_mermaid_title(chart, project_name)
    return analysis


def _is_react_stack(repo_data: dict) -> bool:
    frameworks = repo_data.get("technologies", {}).get("frameworks", [])
    if any("react" in str(item).lower() for item in frameworks):
        return True
    for file_info in repo_data.get("structure", {}).get("files", []):
        path = str(file_info.get("path", "")).lower()
        if path.endswith(("app.jsx", "app.tsx", "main.jsx", "main.tsx")):
            return True
    return False


def _repo_project_name(repo_data: dict, analysis: dict) -> str:
    url = str(repo_data.get("github_url", "")).rstrip("/")
    if url:
        slug = url.split("/")[-1]
        if slug and slug not in {".git", "github.com"}:
            return _pretty_service_name(slug.replace("-", " ").replace("_", " "))
    for key in ("system_name", "full_name"):
        if analysis.get(key):
            return _pretty_service_name(str(analysis[key]))
    repository = analysis.get("repository") if isinstance(analysis.get("repository"), dict) else {}
    if repository.get("name"):
        return _pretty_service_name(str(repository["name"]))
    return "Project"


def _enrich_react_architecture(analysis: dict, repo_data: dict) -> dict:
    """Replace generic Bob labels with file-backed React + backend modules from the repo scan."""
    scanned_services, scanned_deps = _derive_react_services_and_deps(repo_data)
    if not scanned_services:
        return analysis

    analysis["core_services"] = scanned_services[:36]
    analysis["critical_dependencies"] = _dedupe_dependencies(scanned_deps)[:32]

    tech = repo_data.get("technologies", {})
    frameworks = tech.get("frameworks", [])
    languages = [lang.get("name") for lang in tech.get("languages", [])[:4] if isinstance(lang, dict)]
    npm_stack = _important_npm_stack(repo_data)
    pip_stack = _important_pip_stack(repo_data)

    stack_parts = []
    if frameworks:
        stack_parts.append(", ".join(frameworks[:5]))
    if npm_stack:
        stack_parts.append("npm: " + ", ".join(npm_stack[:8]))
    if pip_stack:
        stack_parts.append("pip: " + ", ".join(pip_stack[:6]))
    analysis["architecture_type"] = " · ".join(stack_parts[:3]) or "React Full-Stack Application"

    project_name = _repo_project_name(repo_data, analysis)
    page_names = [service["name"] for service in scanned_services if service.get("group") == "pages"]
    module_names = [service["name"] for service in scanned_services if service.get("group") == "backend_module"]
    analysis["summary"] = (
        f"{project_name} is a React client ({', '.join(page_names[:6]) or 'multi-page UI'}) "
        f"calling a FastAPI backend ({', '.join(module_names[:6]) or 'domain modules'}) "
        f"with IBM Bob for architecture, documentation, metrics, and Q&A intelligence."
    )

    decisions = [
        f"Frontend: React 18 + Vite + React Router + Zustand + Axios",
        f"UI libraries: {', '.join(_ui_libraries_from_npm(repo_data)) or 'component-driven UI'}",
        f"Backend: {', '.join(frameworks if 'FastAPI' in frameworks else ['FastAPI'] + frameworks[:2])}",
        f"Languages: {', '.join(languages) or 'TypeScript/JavaScript + Python'}",
        f"Databases: {', '.join(tech.get('databases', [])) or 'In-memory caches + optional external stores'}",
        f"APIs: {', '.join(tech.get('apis', [])) or 'REST'}",
        f"AI: IBM Bob Shell inference for analysis jobs",
        f"DevOps: {', '.join(tech.get('devops', [])) or 'local dev (Vite + Uvicorn)'}",
    ]
    analysis["tech_decisions"] = decisions[:12]
    if not analysis.get("risk_areas"):
        analysis["risk_areas"] = [
            {
                "name": "IBM Bob dependency",
                "severity": "medium",
                "description": "Architecture, docs, and assistant features require a valid Bob API key.",
                "files": ["backend/core/watsonx.py"],
            }
        ]
    return analysis


def _important_npm_stack(repo_data: dict) -> list[str]:
    priority = (
        "react",
        "react-dom",
        "react-router-dom",
        "vite",
        "zustand",
        "axios",
        "@xyflow/react",
        "mermaid",
        "recharts",
        "framer-motion",
        "tailwindcss",
    )
    npm_deps = [str(item).lower() for item in repo_data.get("dependencies", {}).get("npm", [])]
    found = [name for name in priority if any(name in dep for dep in npm_deps)]
    for dep in npm_deps:
        if dep not in found and dep.startswith(("react", "@")):
            found.append(dep)
    return found[:12]


def _important_pip_stack(repo_data: dict) -> list[str]:
    priority = ("fastapi", "uvicorn", "pydantic", "httpx", "gitpython", "ibm-watsonx-ai")
    pip_deps = [str(item).lower() for item in repo_data.get("dependencies", {}).get("pip", [])]
    return [name for name in priority if any(name in dep for dep in pip_deps)]


def _ui_libraries_from_npm(repo_data: dict) -> list[str]:
    labels = []
    mapping = {
        "@xyflow/react": "React Flow",
        "mermaid": "Mermaid",
        "recharts": "Recharts",
        "framer-motion": "Framer Motion",
        "lucide-react": "Lucide Icons",
        "react-markdown": "Markdown",
    }
    npm_deps = " ".join(repo_data.get("dependencies", {}).get("npm", [])).lower()
    for key, label in mapping.items():
        if key in npm_deps:
            labels.append(label)
    return labels


def _files_under(paths: list[str], prefix: str, extensions: tuple[str, ...] = ()) -> list[str]:
    prefix = prefix.lower().rstrip("/") + "/"
    result = []
    for path in paths:
        normalized = path.replace("\\", "/")
        if not normalized.lower().startswith(prefix) and f"/{prefix}" not in normalized.lower():
            continue
        if extensions and not normalized.lower().endswith(extensions):
            continue
        result.append(normalized)
    return result


def _group_by_child_folder(paths: list[str], root_marker: str) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    marker = root_marker.lower().rstrip("/") + "/"
    for path in paths:
        normalized = path.replace("\\", "/")
        lower = normalized.lower()
        idx = lower.find(marker)
        if idx < 0:
            continue
        remainder = normalized[idx + len(marker) :]
        parts = [part for part in remainder.split("/") if part]
        if not parts:
            continue
        bucket = parts[0].rsplit(".", 1)[0]
        groups.setdefault(bucket, []).append(normalized)
    return groups


def _derive_react_services_and_deps(repo_data: dict) -> tuple[list[dict], list[dict]]:
    paths = [str(file_info.get("path", "")).replace("\\", "/") for file_info in repo_data.get("structure", {}).get("files", [])]
    services: list[dict] = []
    service_ids: dict[str, str] = {}

    def add_service(
        service_id: str,
        name: str,
        service_type: str,
        description: str,
        files: list[str],
        *,
        group: str = "",
        critical: bool = True,
    ) -> str:
        if service_id in service_ids:
            return service_ids[service_id]
        services.append(
            {
                "id": service_id,
                "name": name,
                "type": service_type,
                "description": description,
                "critical": critical,
                "files": _clean_file_list(files)[:8],
                "group": group,
            }
        )
        service_ids[service_id] = service_id
        return service_id

    frontend_root = "frontend/src" if any(path.lower().startswith("frontend/src") for path in paths) else "src"
    entry_files = _files_under(paths, frontend_root, (".jsx", ".tsx"))
    entry_files = [path for path in entry_files if path.lower().endswith(("main.jsx", "main.tsx", "index.jsx", "index.tsx"))]
    app_files = [path for path in _files_under(paths, frontend_root, (".jsx", ".tsx")) if path.lower().endswith(("app.jsx", "app.tsx"))]
    if entry_files or app_files:
        add_service(
            "react_app_shell",
            "App Shell (Vite bootstrap)",
            "frontend",
            f"Mounts React, providers, and global styles via {', '.join(_sample_path_names(entry_files + app_files, 2))}.",
            (entry_files + app_files)[:6],
            group="client_core",
        )

    if _npm_dep_mentions(repo_data, "react-router"):
        add_service(
            "react_router",
            "React Router v6",
            "frontend",
            "Declarative routes for dashboard, architecture, workflow, assistant, docs, and impact views.",
            _files_under(paths, frontend_root, (".jsx", ".tsx"))[:4],
            group="client_core",
        )

    page_files = _files_under(paths, f"{frontend_root}/pages", (".jsx", ".tsx"))
    for page_name, files in sorted(_group_by_child_folder(page_files, f"{frontend_root}/pages").items()):
        label = _pretty_service_name(page_name.replace("Page", ""))
        add_service(
            f"page_{_service_id(page_name)}",
            f"Page: {label}",
            "frontend",
            f"Route screen backed by `{files[0]}` and related view logic.",
            files[:4],
            group="pages",
        )

    component_files = _files_under(paths, f"{frontend_root}/components", (".jsx", ".tsx"))
    for domain, files in sorted(_group_by_child_folder(component_files, f"{frontend_root}/components").items()):
        add_service(
            f"ui_{_service_id(domain)}",
            f"UI: {_pretty_service_name(domain)}",
            "frontend",
            f"{len(files)} components for {_pretty_service_name(domain)} workflows ({_sample_path_names(files)}).",
            files[:6],
            group="ui_domain",
        )

    api_files = [
        path
        for path in paths
        if re.search(rf"{re.escape(frontend_root)}/api/", path, re.IGNORECASE)
        or path.lower().endswith(("client.js", "client.ts"))
    ]
    if api_files or _npm_dep_mentions(repo_data, "axios"):
        add_service(
            "react_api_client",
            "Axios API Client",
            "api",
            "Typed HTTP client for `/api/*` endpoints (ingest, architecture jobs, metrics, docs, assistant).",
            api_files[:6] or _files_under(paths, frontend_root, (".js", ".ts"))[:3],
            group="client_core",
        )

    store_files = [path for path in paths if re.search(r"/store/", path, re.IGNORECASE)]
    if store_files or _npm_dep_mentions(repo_data, "zustand"):
        add_service(
            "react_state",
            "Zustand Stores",
            "utility",
            "Persistent repo + analysis state shared across pages (sessionStorage).",
            store_files[:6] or _files_under(paths, f"{frontend_root}/store", (".js",))[:3],
            group="client_core",
        )

    for util_name, util_files in (
        ("Hooks", _files_under(paths, f"{frontend_root}/hooks")),
        ("Utils", _files_under(paths, f"{frontend_root}/utils")),
    ):
        if util_files:
            add_service(
                f"react_{_service_id(util_name)}",
                util_name,
                "utility",
                f"Shared {util_name.lower()} used by multiple UI domains.",
                util_files[:6],
                group="client_core",
                critical=False,
            )

    backend_main = [path for path in paths if path.replace("\\", "/") in {"backend/main.py", "main.py"}]
    if backend_main or any(path.startswith("backend/") for path in paths):
        add_service(
            "fastapi_app",
            "FastAPI Application",
            "backend",
            "Uvicorn-hosted API with CORS, health checks, and modular routers.",
            backend_main + _files_under(paths, "backend", (".py",))[:4],
            group="backend_core",
        )

    module_roots: dict[str, list[str]] = {}
    for path in paths:
        normalized = path.replace("\\", "/")
        if not normalized.startswith("backend/modules/"):
            continue
        parts = normalized.split("/")
        if len(parts) < 3:
            continue
        module_roots.setdefault(parts[2], []).append(normalized)

    module_purposes = {
        "ingestion": "Clone, scan, and cache GitHub repositories.",
        "architecture": "IBM Bob architecture graphs, Mermaid, and workflow synthesis.",
        "metrics": "Repository complexity and health scoring jobs.",
        "documentation": "Onboarding guides, API reference, and ADR generation.",
        "assistant": "Repository Q&A powered by Bob context windows.",
        "impact": "Change-risk analysis for selected files.",
    }
    for module, files in sorted(module_roots.items()):
        add_service(
            f"module_{_service_id(module)}",
            f"Engine: {_pretty_service_name(module)}",
            "backend",
            module_purposes.get(module, f"Domain logic for {module}."),
            files[:8],
            group="backend_module",
        )

    if any(path.endswith("watsonx.py") for path in paths):
        add_service(
            "ibm_bob_client",
            "IBM Bob Client",
            "middleware",
            "Bob Shell / inference bridge used by analyzers, docs, and assistant.",
            [path for path in paths if path.endswith("watsonx.py")][:2],
            group="ai",
        )

    for router_path in sorted(path for path in paths if path.endswith("router.py") and "backend/modules" in path.replace("\\", "/")):
        module = router_path.replace("\\", "/").split("/")[1] if not router_path.startswith("backend/") else router_path.split("/")[2]
        add_service(
            f"router_{_service_id(module)}",
            f"Router: {_pretty_service_name(module)}",
            "api",
            f"REST surface for {module} (`{router_path}`).",
            [router_path],
            group="api_router",
        )

    dependencies: list[dict] = []
    ordered_chain = [
        ("react_app_shell", "react_router", "boot"),
        ("react_router", "page_", "route"),
        ("page_", "ui_", "render"),
        ("ui_", "react_api_client", "calls"),
        ("react_api_client", "router_", "HTTP"),
        ("router_", "module_", "dispatch"),
        ("module_", "ibm_bob_client", "AI"),
        ("module_", "fastapi_app", "hosted by"),
    ]

    def ids_starting(prefix: str) -> list[str]:
        return [sid for sid in service_ids if sid == prefix or sid.startswith(prefix)]

    for source_prefix, target_prefix, dep_type in ordered_chain:
        sources = ids_starting(source_prefix) if source_prefix.endswith("_") else ([source_prefix] if source_prefix in service_ids else [])
        targets = ids_starting(target_prefix) if target_prefix.endswith("_") else ([target_prefix] if target_prefix in service_ids else [])
        for source in sources:
            for target in targets:
                if source != target:
                    dependencies.append(_dep(source, target, dep_type, ""))

    if "react_state" in service_ids:
        for page_id in ids_starting("page_"):
            dependencies.append(_dep(page_id, "react_state", "reads", ""))

    return services, _dedupe_dependencies(dependencies)


def _npm_dep_mentions(repo_data: dict, *tokens: str) -> bool:
    npm_deps = repo_data.get("dependencies", {}).get("npm", [])
    blob = " ".join(str(item).lower() for item in npm_deps)
    return any(token.lower() in blob for token in tokens)


def _build_structured_react_mermaid(analysis: dict, repo_data: dict, project_name: str) -> str:
    """Layered left-to-right Mermaid diagram tuned for React + FastAPI repos."""
    services = analysis.get("core_services") or []
    dependencies = analysis.get("critical_dependencies") or []
    title = _mermaid_label(project_name) or "Project"

    layer_specs = [
        ("tech", "Tech Stack", None),
        ("pages", "Application Pages", "pages"),
        ("ui", "UI Domains", "ui_domain"),
        ("client", "Client Core", "client_core"),
        ("api", "API Routers", "api_router"),
        ("backend", "Domain Engines", "backend_module"),
        ("ai", "AI Runtime", "ai"),
        ("core", "Platform", "backend_core"),
    ]

    lines = ["flowchart LR", f'  user(["{_mermaid_label("User / Browser")}"])']

    grouped_by_key: dict[str, list[dict]] = {key: [] for key, _, _ in layer_specs}
    for service in services:
        group = service.get("group") or service.get("type", "utility")
        placed = False
        for key, _, group_name in layer_specs:
            if group_name and group == group_name:
                grouped_by_key[key].append(service)
                placed = True
                break
        if not placed and service.get("type") == "api":
            grouped_by_key["api"].append(service)
        elif not placed and service.get("type") == "backend":
            grouped_by_key["backend"].append(service)

    tech_nodes = _tech_stack_nodes(repo_data, analysis)
    if tech_nodes:
        lines.append(f'  subgraph sg_tech["Tech Stack"]')
        for node_id, label in tech_nodes:
            lines.append(f'    {node_id}["{label}"]')
        lines.append("  end")

    node_ids: set[str] = set()
    first_page_id = None
    for key, layer_title, _ in layer_specs:
        if key == "tech":
            continue
        bucket = grouped_by_key.get(key) or []
        if not bucket:
            continue
        sg_id = _mermaid_id(f"sg_{key}")
        lines.append(f'  subgraph {sg_id}["{layer_title}"]')
        for service in bucket:
            sid = _mermaid_id(service.get("id") or service.get("name", "service"))
            node_ids.add(sid)
            label = _mermaid_label(service.get("name") or sid)
            short = _mermaid_label(service.get("description", ""))[:48]
            text = label if not short else f"{label}\\n{short}"
            lines.append(f'    {sid}["{text}"]')
            if key == "pages" and first_page_id is None:
                first_page_id = sid
        lines.append("  end")

    if first_page_id:
        lines.append(f"  user --> {first_page_id}")
    elif tech_nodes:
        lines.append(f"  user --> {tech_nodes[0][0]}")

    for dependency in dependencies:
        source = _mermaid_id(dependency.get("from", ""))
        target = _mermaid_id(dependency.get("to", ""))
        if source in node_ids and target in node_ids:
            label = _mermaid_label(dependency.get("type") or "")
            if label:
                lines.append(f'  {source} -->|"{label}"| {target}')
            else:
                lines.append(f"  {source} --> {target}")

    if "react_api_client" in node_ids:
        api_targets = [_mermaid_id(service.get("id") or service.get("name", "")) for service in grouped_by_key.get("api", [])]
        for target in api_targets:
            if target in node_ids:
                lines.append(f"  react_api_client --> {target}")

    lines.extend(
        [
            "  classDef frontend fill:#0b3b66,stroke:#38bdf8,color:#e0f2fe",
            "  classDef backend fill:#312e81,stroke:#818cf8,color:#eef2ff",
            "  classDef api fill:#78350f,stroke:#f59e0b,color:#fffbeb",
            "  classDef utility fill:#334155,stroke:#94a3b8,color:#f8fafc",
            "  classDef middleware fill:#4c1d95,stroke:#c084fc,color:#f5f3ff",
        ]
    )
    for service in services:
        sid = _mermaid_id(service.get("id") or service.get("name", "service"))
        if sid not in node_ids:
            continue
        stype = service.get("type", "utility")
        class_name = stype if stype in {"frontend", "backend", "api", "utility", "middleware"} else "utility"
        lines.append(f"  class {sid} {class_name}")

    return _sanitize_mermaid("\n".join(lines), title)


def _sample_path_names(paths: list[str], limit: int = 3) -> str:
    names = []
    for path in paths[:limit]:
        filename = path.replace("\\", "/").split("/")[-1]
        names.append(filename.rsplit(".", 1)[0])
    return ", ".join(names) if names else "modules"


def _finalize_mermaid_diagram(analysis: dict, repo_data: dict, project_name: str) -> str:
    chart = _build_mermaid_diagram(analysis, repo_data)
    chart = _sanitize_mermaid(chart, project_name)
    return _apply_mermaid_title(chart, project_name)


def _apply_mermaid_title(chart: str, project_name: str) -> str:
    title = _mermaid_label(project_name) or "Project"
    body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", chart.strip(), flags=re.DOTALL)
    if re.search(r"^title\s*:", body, flags=re.IGNORECASE | re.MULTILINE):
        return body
    return f"---\ntitle: {title}\n---\n{body}"


def _sanitize_mermaid(chart: str, project_name: str) -> str:
    title = _mermaid_label(project_name) or "Project"
    chart = re.sub(r"\bsubgraph\s+unnamed\b", f'subgraph project_root["{title}"]', chart, flags=re.IGNORECASE)
    chart = re.sub(r'subgraph\s+(\w+)\[\s*""\s*\]', rf'subgraph \1["{title}"]', chart)
    chart = re.sub(r'subgraph\s+(\w+)\[\s*\]', rf'subgraph \1["{title}"]', chart)
    return chart


def _tech_stack_nodes(repo_data: dict, analysis: dict) -> list[tuple[str, str]]:
    tech = repo_data.get("technologies", {})
    nodes: list[tuple[str, str]] = []
    seen: set[str] = set()

    def push(label: str) -> None:
        clean = _mermaid_label(label)
        if not clean or clean.lower() in seen:
            return
        seen.add(clean.lower())
        nodes.append((_mermaid_id(f"tech_{len(nodes)}"), clean))

    for framework in tech.get("frameworks", [])[:6]:
        push(str(framework))
    for language in tech.get("languages", [])[:3]:
        if isinstance(language, dict):
            push(f"{language.get('name', 'Language')} ({language.get('percentage', 0)}%)")
        else:
            push(str(language))
    for database in tech.get("databases", [])[:3]:
        push(str(database))
    for api in tech.get("apis", [])[:2]:
        push(f"{api} API")
    for tool in tech.get("devops", [])[:3]:
        push(str(tool))

    if not nodes:
        for decision in (analysis.get("tech_decisions") or [])[:5]:
            push(str(decision))
    return nodes[:10]


def _build_mermaid_diagram(analysis: dict, repo_data: dict | None = None) -> str:
    repo_data = repo_data or {}
    services = analysis.get("core_services") or []
    dependencies = analysis.get("critical_dependencies") or []
    project_name = _repo_project_name(repo_data, analysis)
    if not services:
        return f'flowchart TD\n  repo["{_mermaid_label(project_name)}"]'

    lines = ["flowchart TD"]
    tech_nodes = _tech_stack_nodes(repo_data, analysis)
    if tech_nodes:
        lines.append(f'  subgraph tech_stack["Tech Stack"]')
        for node_id, label in tech_nodes:
            lines.append(f'    {node_id}["{label}"]')
        lines.append("  end")

    type_labels = {
        "frontend": "React Client / UI",
        "api": "API Layer",
        "backend": "Backend Services",
        "auth": "Security / Crypto",
        "database": "Storage",
        "middleware": "External Tools",
        "utility": "Shared Modules",
        "notification": "Alerts",
    }
    layer_order = ["frontend", "api", "backend", "auth", "database", "middleware", "utility", "notification"]
    grouped: dict[str, list] = {}
    for service in services:
        grouped.setdefault(service.get("type", "utility"), []).append(service)

    for service_type in layer_order:
        grouped_services = grouped.get(service_type)
        if not grouped_services:
            continue
        group_title = type_labels.get(service_type, service_type.title())
        lines.append(f'  subgraph {_mermaid_id("group_" + service_type)}["{group_title}"]')
        for service in grouped_services:
            service_id = _mermaid_id(service.get("id") or service.get("name", "service"))
            label = _mermaid_label(service.get("name") or service_id)
            desc = _mermaid_label(service.get("description", ""))[:60]
            node_label = f"{label}" if not desc else f"{label}\\n{desc}"
            lines.append(f'    {service_id}["{node_label}"]')
        lines.append("  end")

    for service_type, grouped_services in grouped.items():
        if service_type in layer_order:
            continue
        lines.append(f'  subgraph {_mermaid_id("group_" + service_type)}["{service_type.title()}"]')
        for service in grouped_services:
            service_id = _mermaid_id(service.get("id") or service.get("name", "service"))
            label = _mermaid_label(service.get("name") or service_id)
            lines.append(f'    {service_id}["{label}"]')
        lines.append("  end")

    known = {_mermaid_id(service.get("id") or service.get("name", "service")) for service in services}
    for dependency in dependencies:
        source = _mermaid_id(dependency.get("from", ""))
        target = _mermaid_id(dependency.get("to", ""))
        if source in known and target in known:
            label = _mermaid_label(dependency.get("type") or "depends on")
            lines.append(f'  {source} -->|"{label}"| {target}')

    if tech_nodes and grouped.get("frontend"):
        first_frontend = _mermaid_id(grouped["frontend"][0].get("id") or grouped["frontend"][0].get("name", "frontend"))
        if first_frontend in known:
            lines.append(f"  {tech_nodes[0][0]} --> {first_frontend}")

    lines.extend(
        [
            "  classDef frontend fill:#0b3b66,stroke:#38bdf8,color:#e0f2fe",
            "  classDef backend fill:#312e81,stroke:#818cf8,color:#eef2ff",
            "  classDef api fill:#78350f,stroke:#f59e0b,color:#fffbeb",
            "  classDef auth fill:#7f1d1d,stroke:#f87171,color:#fef2f2",
            "  classDef database fill:#064e3b,stroke:#34d399,color:#ecfdf5",
            "  classDef utility fill:#334155,stroke:#94a3b8,color:#f8fafc",
        ]
    )
    for service in services:
        service_id = _mermaid_id(service.get("id") or service.get("name", "service"))
        service_type = service.get("type", "utility")
        class_name = service_type if service_type in {"frontend", "backend", "api", "auth", "database", "utility"} else "utility"
        lines.append(f"  class {service_id} {class_name}")
    return "\n".join(lines)


def _mermaid_id(value: str) -> str:
    result = re.sub(r"[^a-zA-Z0-9_]", "_", str(value)).strip("_")
    if not result:
        result = "node"
    if result[0].isdigit():
        result = f"n_{result}"
    return result


def _mermaid_label(value) -> str:
    return _stringify_item(value).replace('"', "'")[:90]


def _stringify_items(items: list) -> list[str]:
    return [_stringify_item(item) for item in _ensure_list(items)]


def _stringify_item(item) -> str:
    if item is None:
        return ""
    if isinstance(item, dict):
        if item.get("feature"):
            components = item.get("components")
            if isinstance(components, list) and components:
                return f"{item['feature']}: {', '.join(str(component) for component in components[:4])}"
            return str(item["feature"])
        if item.get("component"):
            return str(item["component"])
        return str(item.get("path") or item.get("file") or item.get("name") or item.get("title") or item.get("location") or item.get("description") or json.dumps(item))
    return str(item)


def _ensure_list(items) -> list:
    if items is None:
        return []
    if isinstance(items, list):
        return items
    if isinstance(items, tuple) or isinstance(items, set):
        return list(items)
    return [items]


def _clean_file_list(items) -> list[str]:
    result = []
    for item in _ensure_list(items):
        value = _stringify_item(item)
        if value and value not in result:
            result.append(value)
    return result[:8]


def _clean_steps(value) -> list[str]:
    if isinstance(value, str):
        split_steps = _split_flow_steps(value)
        raw_steps = split_steps if len(split_steps) > 1 else [value]
    else:
        raw_steps = _ensure_list(value)
    return _dedupe([_stringify_item(step).strip() for step in raw_steps if _stringify_item(step).strip()])[:12]


def _clean_workflows(items) -> list[dict]:
    workflows = []
    for index, item in enumerate(_ensure_list(items)):
        if isinstance(item, dict):
            name = _stringify_item(item.get("name") or item.get("title") or item.get("workflow") or f"Workflow {index + 1}")
            steps = _clean_steps(item.get("steps") or item.get("flow") or item.get("sequence") or item.get("description"))
            services = _clean_file_list(item.get("services_involved") or item.get("services") or item.get("components"))
        else:
            name = f"Workflow {index + 1}"
            steps = _clean_steps(item)
            services = []
        if steps:
            workflows.append(
                {
                    "name": name,
                    "steps": steps,
                    "services_involved": services,
                }
            )
    return workflows[:8]


def _split_flow_steps(flow: str) -> list[str]:
    normalized = (
        flow.replace("â", "->")
        .replace("→", "->")
        .replace("↔", "<->")
        .replace("â", "<->")
    )
    parts = re.split(r"\s*(?:<->|->|=>)\s*", normalized)
    return [part.strip() for part in parts if part.strip()]


def _dedupe(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        normalized = _stringify_item(item)
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result


def _dedupe_dependencies(items: list[dict]) -> list[dict]:
    seen = set()
    result = []
    for item in items:
        key = (item.get("from"), item.get("to"), item.get("type"))
        if key not in seen and item.get("from") and item.get("to"):
            seen.add(key)
            result.append(item)
    return result


def _has_any(value: str, tokens: tuple[str, ...]) -> bool:
    lower = value.lower()
    return any(token in lower for token in tokens)

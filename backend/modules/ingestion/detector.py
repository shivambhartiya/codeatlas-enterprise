"""Detect frameworks, languages, databases, APIs, and DevOps tooling from repo files."""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path

from utils.file_utils import safe_read_text

FRAMEWORK_SIGNATURES = {
    "React": ["package.json->react", "src/App.jsx", "src/App.tsx"],
    "Next.js": ["next.config.js", "next.config.ts", "package.json->next"],
    "Vue": ["package.json->vue", "src/App.vue"],
    "Angular": ["angular.json", "package.json->@angular/core"],
    "FastAPI": ["main.py", "requirements.txt->fastapi", "pyproject.toml->fastapi"],
    "Django": ["manage.py", "requirements.txt->django", "settings.py"],
    "Flask": ["app.py", "requirements.txt->flask", "pyproject.toml->flask"],
    "Express": ["package.json->express", "server.js", "app.js"],
    "Spring Boot": ["pom.xml->spring-boot", "build.gradle->spring-boot", "src/main/java"],
    "Rails": ["Gemfile->rails", "config/routes.rb"],
    "Laravel": ["composer.json->laravel/framework"],
    "NestJS": ["package.json->@nestjs/core", "src/main.ts"],
}

DATABASE_SIGNATURES = {
    "PostgreSQL": ["requirements.txt->psycopg2", "package.json->pg", ".env.example->postgres"],
    "MongoDB": ["requirements.txt->pymongo", "package.json->mongoose", "package.json->mongodb"],
    "MySQL": ["requirements.txt->mysql", "package.json->mysql2", "composer.json->mysql"],
    "Redis": ["requirements.txt->redis", "package.json->ioredis", "package.json->redis"],
    "SQLite": ["requirements.txt->sqlite", "*.db", "*.sqlite", "*.sqlite3"],
    "Supabase": ["package.json->@supabase/supabase-js"],
    "Prisma": ["prisma/schema.prisma", "package.json->@prisma/client"],
}

LANGUAGE_EXTENSIONS = {
    "Python": [".py"],
    "JavaScript": [".js", ".jsx", ".mjs"],
    "TypeScript": [".ts", ".tsx"],
    "Java": [".java"],
    "Go": [".go"],
    "Ruby": [".rb"],
    "PHP": [".php"],
    "Rust": [".rs"],
    "C#": [".cs"],
    "C++": [".cpp", ".cc", ".cxx"],
    "C": [".c", ".h"],
    "Swift": [".swift"],
    "Kotlin": [".kt"],
    "Scala": [".scala"],
    "Vue": [".vue"],
    "Svelte": [".svelte"],
}

DEVOPS_SIGNATURES = {
    "Docker": ["Dockerfile", "docker-compose.yml", "docker-compose.yaml"],
    "Kubernetes": ["k8s/*", "kubernetes/*", "*.yaml->kind: deployment", "*.yml->kind: deployment"],
    "GitHub Actions": [".github/workflows/*"],
    "Terraform": ["*.tf"],
    "AWS CloudFormation": ["template.yaml->awstemplateformatversion", "serverless.yml"],
    "Vercel": ["vercel.json"],
    "Railway": ["railway.toml"],
}

API_SIGNATURES = {
    "REST": ["openapi.json", "swagger.json", "routes.py", "router.py", "package.json->express", "requirements.txt->fastapi"],
    "GraphQL": ["schema.graphql", "package.json->graphql", "requirements.txt->graphene"],
    "gRPC": ["*.proto", "package.json->@grpc/grpc-js", "requirements.txt->grpcio"],
}


def detect_technologies(repo_path: str, files: list[dict]) -> dict:
    file_paths = [file_info["path"] for file_info in files]
    key_file_contents = _read_key_files(repo_path, file_paths)

    detected = {"frameworks": [], "databases": [], "languages": [], "devops": [], "apis": []}

    detected["frameworks"] = _detect_signatures(FRAMEWORK_SIGNATURES, file_paths, key_file_contents)
    detected["databases"] = _detect_signatures(DATABASE_SIGNATURES, file_paths, key_file_contents)
    detected["devops"] = _detect_signatures(DEVOPS_SIGNATURES, file_paths, key_file_contents)
    detected["apis"] = _detect_signatures(API_SIGNATURES, file_paths, key_file_contents)

    ext_counts: dict[str, int] = {}
    for file_info in files:
        ext = file_info.get("extension", "")
        ext_counts[ext] = ext_counts.get(ext, 0) + 1

    for language, exts in LANGUAGE_EXTENSIONS.items():
        count = sum(ext_counts.get(ext, 0) for ext in exts)
        if count:
            detected["languages"].append({"name": language, "file_count": count})

    detected["languages"].sort(key=lambda item: item["file_count"], reverse=True)
    return detected


def _read_key_files(repo_path: str, file_paths: list[str]) -> dict[str, str]:
    key_file_contents = {}
    interesting_names = {
        "package.json",
        "requirements.txt",
        "Gemfile",
        "pom.xml",
        "composer.json",
        "go.mod",
        "Cargo.toml",
        "pyproject.toml",
        "serverless.yml",
        "template.yaml",
        ".env.example",
    }
    for path in file_paths:
        name = Path(path).name
        if name in interesting_names:
            key_file_contents[path] = safe_read_text(os.path.join(repo_path, path)).lower()
            key_file_contents[name] = key_file_contents[path]
    return key_file_contents


def _detect_signatures(signatures_by_tool: dict[str, list[str]], file_paths: list[str], key_file_contents: dict[str, str]) -> list[str]:
    detected = []
    for name, signatures in signatures_by_tool.items():
        if any(_signature_matches(signature, file_paths, key_file_contents) for signature in signatures):
            detected.append(name)
    return detected


def _signature_matches(signature: str, file_paths: list[str], key_file_contents: dict[str, str]) -> bool:
    if "->" in signature:
        file_pattern, token = signature.split("->", 1)
        token = token.lower()
        for path, content in key_file_contents.items():
            if (path == file_pattern or fnmatch.fnmatch(path, file_pattern)) and token in content:
                return True
        return False
    if "*" in signature:
        return any(fnmatch.fnmatch(path, signature) for path in file_paths)
    return any(path == signature or path.endswith(f"/{signature}") or signature in path for path in file_paths)

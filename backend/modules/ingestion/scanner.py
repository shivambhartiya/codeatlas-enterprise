"""
Repository Ingestion Engine: clones, scans, and extracts structure from GitHub repos.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from urllib.parse import urlparse

from git import Repo

from core.config import settings
from utils.file_utils import count_lines, is_text_file, safe_read_text

from .detector import detect_technologies
from .parser import parse_dependencies

IGNORE_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".next",
    "vendor",
    ".cache",
    ".pytest_cache",
    "coverage",
}


def clone_repo(github_url: str, repo_id: str) -> str:
    """Clone a GitHub repo to a temp directory with a stable per-ingest id."""
    parsed = urlparse(github_url)
    if parsed.scheme not in {"http", "https"} or "github.com" not in parsed.netloc.lower():
        raise ValueError("Only public HTTPS GitHub repository URLs are supported for ingestion.")

    root_dir = Path(settings.REPO_TEMP_DIR).expanduser().resolve()
    root_dir.mkdir(parents=True, exist_ok=True)
    clone_path = (root_dir / repo_id).resolve()

    if root_dir not in clone_path.parents and clone_path != root_dir:
        raise ValueError("Resolved repository path is outside the configured temp directory.")

    if clone_path.exists() and not (clone_path / ".git").exists():
        shutil.rmtree(clone_path)

    if not clone_path.exists():
        Repo.clone_from(github_url, str(clone_path), depth=1)

    return str(clone_path)


def scan_structure(repo_path: str) -> tuple[dict, dict]:
    """Recursively scan repo structure, extracting a normalized file tree and text samples."""
    structure = {"files": [], "directories": [], "total_files": 0, "total_lines": 0}
    file_contents: dict[str, str] = {}
    repo_root = Path(repo_path)

    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [dirname for dirname in dirs if dirname not in IGNORE_DIRS and not dirname.startswith(".mypy")]
        rel_root = Path(os.path.relpath(root, repo_path)).as_posix()

        if rel_root != ".":
            structure["directories"].append(rel_root)

        for file_name in files:
            filepath = Path(root) / file_name
            rel_path = filepath.relative_to(repo_root).as_posix()
            ext = filepath.suffix.lower()

            file_info = {"path": rel_path, "name": file_name, "extension": ext, "size": 0, "lines": 0}

            try:
                size = filepath.stat().st_size
                file_info["size"] = size
                if is_text_file(str(filepath), size):
                    content = safe_read_text(str(filepath))
                    lines = count_lines(content)
                    structure["total_lines"] += lines
                    file_info["lines"] = lines
                    file_contents[rel_path] = "\n".join(content.splitlines()[:220])
            except OSError:
                pass

            structure["files"].append(file_info)
            structure["total_files"] += 1

    structure["directories"].sort()
    structure["files"].sort(key=lambda item: item["path"])
    return structure, file_contents


def ingest_repository(github_url: str, repo_id: str) -> dict:
    """Full ingestion pipeline: clone, scan, detect, parse."""
    repo_path = clone_repo(github_url, repo_id)
    structure, file_contents = scan_structure(repo_path)
    technologies = detect_technologies(repo_path, structure["files"])
    dependencies = parse_dependencies(repo_path)

    return {
        "repo_id": repo_id,
        "repo_path": repo_path,
        "github_url": github_url,
        "structure": structure,
        "technologies": technologies,
        "dependencies": dependencies,
        "file_contents": file_contents,
        "status": "ingested",
    }

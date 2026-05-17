from typing import Any, Dict

from pydantic import BaseModel, Field, HttpUrl


class RepoRequest(BaseModel):
    github_url: HttpUrl


class LocalRepoRequest(BaseModel):
    local_path: str = Field(description="Absolute path to a local repository directory")


class RepoResponse(BaseModel):
    repo_id: str
    status: str
    technologies: Dict[str, Any]
    structure: Dict[str, Any]
    dependencies: Dict[str, Any]
    message: str

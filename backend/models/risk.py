from pydantic import BaseModel


class ImpactRequest(BaseModel):
    repo_id: str
    target_file: str

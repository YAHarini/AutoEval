from typing import Optional

from pydantic import BaseModel, Field

class TechStackCreate(BaseModel):
    name: str
    description: str
    allowed_file_types: str = Field(max_length=1000)


class TechStackUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    allowed_file_types: Optional[str] = Field(default=None, max_length=1000)


class TechStackResponse(BaseModel):
    id: int
    name: str
    description: str
    allowed_file_types: Optional[str] = None
    assignment_filenames: list[str] = []
    assignment_files: list[dict] = []

    class Config:
        from_attributes = True


class EvaluationCriterionCreate(BaseModel):
    agent_name: str = Field(max_length=80)
    name: str = Field(max_length=150)
    description: str
    weight: float = 1.0
    max_score: int = 10


class EvaluationCriterionUpdate(BaseModel):
    agent_name: Optional[str] = Field(default=None, max_length=80)
    name: Optional[str] = Field(default=None, max_length=150)
    description: Optional[str] = None
    weight: Optional[float] = None
    max_score: Optional[int] = None


class EvaluationCriterionResponse(BaseModel):
    id: int
    tech_stack_id: int
    agent_name: str
    name: str
    description: str
    weight: float
    max_score: int

    class Config:
        from_attributes = True

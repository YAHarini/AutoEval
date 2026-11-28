from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class SubmissionCreate(BaseModel):
    tech_stack_id: int
    title: Optional[str] = Field(default=None, max_length=150)
    github_link: Optional[str] = None
    sharepoint_link: Optional[str] = None


class SubmissionResponse(BaseModel):
    id: int
    tech_stack_id: int
    tech_stack_name: Optional[str] = None
    source_type: str
    title: Optional[str]
    github_link: Optional[str]
    sharepoint_link: Optional[str]
    original_filename: Optional[str]
    report_original_filename: Optional[str]
    project_filenames: list[str] = []
    report_filenames: list[str] = []
    status: str
    evaluation_status: Optional[str] = None
    evaluation_failure_reason: Optional[str] = None
    evaluation_final_feedback: Optional[str] = None
    evaluation_overall_score: Optional[float] = None
    evaluation_updated_at: Optional[datetime] = None
    evaluation_originality_flagged: bool = False
    evaluation_originality_summary: Optional[str] = None
    evaluation_originality_top_similarity: Optional[float] = None
    is_approved: bool = False
    approved_at: Optional[datetime] = None
    approved_by_name: Optional[str] = None
    student_name: Optional[str] = None
    student_email: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

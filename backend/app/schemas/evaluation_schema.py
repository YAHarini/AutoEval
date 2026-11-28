from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class AgentEvaluationResponse(BaseModel):
    agent_name: str
    score: Optional[float]
    confidence: Optional[str]
    summary: Optional[str]
    strengths: list[str]
    weaknesses: list[str]
    suggestions: list[str]
    rubric_breakdown: list[dict[str, Any]]
    evidence_used: list[dict[str, Any]]
    tool_usage: list[dict[str, Any]]
    skipped: bool = False
    skip_reason: Optional[str] = None


class EvaluationRunResponse(BaseModel):
    id: int
    submission_id: int
    status: str
    overall_score: Optional[float]
    overall_confidence: Optional[str]
    strengths: list[str]
    weaknesses: list[str]
    suggestions: list[str]
    rubric_breakdown: list[dict[str, Any]]
    final_feedback: Optional[str]
    feedback_highlights: list[str] = []
    failure_reason: Optional[str]
    created_at: datetime
    originality_flagged: bool = False
    originality_summary: Optional[str] = None
    originality_top_similarity: Optional[float] = None
    originality_matches: list[dict[str, Any]] = []
    agent_evaluations: list[AgentEvaluationResponse]

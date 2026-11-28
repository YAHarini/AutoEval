from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func
from app.database import Base


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id = Column(Integer, primary_key=True, index=True)
    submission_id = Column(Integer, ForeignKey("submissions.id"), unique=True)

    status = Column(String(50), nullable=False, default="not_started")
    code_score = Column(Float, nullable=True)
    documentation_score = Column(Float, nullable=True)
    total_score = Column(Float, nullable=True)
    overall_confidence = Column(String(20), nullable=True)

    strengths = Column(Text, nullable=True)
    weaknesses = Column(Text, nullable=True)
    suggestions = Column(Text, nullable=True)
    final_feedback = Column(Text, nullable=True)
    failure_reason = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

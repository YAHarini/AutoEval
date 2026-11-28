from sqlalchemy import Column, Float, ForeignKey, Integer, String, Text

from app.database import Base


class EvaluationCriterion(Base):
    __tablename__ = "evaluation_criteria"

    id = Column(Integer, primary_key=True, index=True)
    tech_stack_id = Column(Integer, ForeignKey("tech_stacks.id"), nullable=False, index=True)
    agent_name = Column(String(80), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    weight = Column(Float, default=1.0, nullable=False)
    max_score = Column(Integer, default=10, nullable=False)

from sqlalchemy.orm import Session

from app.models.evaluation_criterion import EvaluationCriterion


def get_criteria_for_tech_stack(db: Session, tech_stack_id: int) -> list[EvaluationCriterion]:
    return (
        db.query(EvaluationCriterion)
        .filter(EvaluationCriterion.tech_stack_id == tech_stack_id)
        .order_by(EvaluationCriterion.agent_name, EvaluationCriterion.id)
        .all()
    )

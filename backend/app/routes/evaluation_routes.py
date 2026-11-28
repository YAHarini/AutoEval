import asyncio

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models.agent_evaluation import AgentEvaluation
from app.models.evaluation_result import EvaluationResult
from app.models.evaluation_run import EvaluationRun
from app.models.submission import Submission
from app.models.tech_stack import TechStack
from app.models.user import User
from app.schemas.evaluation_schema import EvaluationRunResponse
from app.services.report_pdf_service import build_evaluation_report_pdf
from app.services.evaluation_service import (
    evaluate_submission,
    get_evaluation_history,
    serialize_evaluation_run,
    serialize_legacy_evaluation_result,
)
from app.utils.security import get_current_user

router = APIRouter(prefix="/evaluate", tags=["Evaluation"])


def _check_submission_access(db: Session, submission_id: int, current_user: User) -> Submission:
    submission = db.query(Submission).filter(Submission.id == submission_id).first()
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")
    if current_user.role != "admin" and submission.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You do not have access to this evaluation")
    return submission


async def _run_evaluation_in_background(submission_id: int, triggered_by_user_id: int) -> None:
    with SessionLocal() as db:
        try:
            await evaluate_submission(submission_id, triggered_by_user_id, db)
        except Exception:
            # The failure state is persisted inside evaluate_submission.
            pass


@router.post("/{submission_id}")
async def run_evaluation(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    submission = _check_submission_access(db, submission_id, current_user)
    if submission.is_approved:
        raise HTTPException(
            status_code=403,
            detail="This submission has been approved by the admin and cannot be evaluated again",
        )

    latest_result = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.submission_id == submission_id)
        .first()
    )
    latest_run = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.submission_id == submission_id)
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )
    if (latest_run and latest_run.status == "evaluating") or (
        latest_result and latest_result.status == "evaluating"
    ):
        raise HTTPException(status_code=409, detail="Evaluation is already in progress for this submission")

    if latest_result:
        latest_result.status = "evaluating"
        latest_result.failure_reason = None
        latest_result.code_score = None
        latest_result.documentation_score = None
        latest_result.total_score = None
        latest_result.overall_confidence = None
        latest_result.strengths = None
        latest_result.weaknesses = None
        latest_result.suggestions = None
        latest_result.final_feedback = None
    else:
        db.add(
            EvaluationResult(
                submission_id=submission.id,
                status="evaluating",
            )
        )
    db.commit()

    asyncio.create_task(_run_evaluation_in_background(submission.id, current_user.id))
    return {
        "message": "Evaluation started",
        "submission_id": submission.id,
        "status": "evaluating",
    }


@router.get("/submission/{submission_id}/history", response_model=list[EvaluationRunResponse])
def get_submission_history(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _check_submission_access(db, submission_id, current_user)
    return get_evaluation_history(submission_id, db)


@router.get("/submission/{submission_id}/latest", response_model=EvaluationRunResponse)
def get_latest_evaluation(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    submission = _check_submission_access(db, submission_id, current_user)
    run = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.submission_id == submission_id)
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )
    if not run:
        legacy_result = (
            db.query(EvaluationResult)
            .filter(EvaluationResult.submission_id == submission_id)
            .first()
        )
        if not legacy_result:
            raise HTTPException(status_code=404, detail="No evaluation history found")
        return serialize_legacy_evaluation_result(submission, legacy_result)

    history = get_evaluation_history(submission_id, db)
    return history[0]


@router.get("/submission/{submission_id}/report.pdf")
def download_evaluation_report_pdf(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    submission = _check_submission_access(db, submission_id, current_user)
    run = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.submission_id == submission_id)
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )
    if not run or run.status != "completed":
        raise HTTPException(status_code=409, detail="A completed evaluation report is not available yet")

    agent_evaluations = (
        db.query(AgentEvaluation)
        .filter(AgentEvaluation.evaluation_run_id == run.id)
        .order_by(AgentEvaluation.id.asc())
        .all()
    )
    tech_stack = db.query(TechStack).filter(TechStack.id == submission.tech_stack_id).first()
    student = db.query(User).filter(User.id == submission.user_id).first()
    evaluation = serialize_evaluation_run(run, agent_evaluations)
    pdf = build_evaluation_report_pdf(submission, tech_stack, student, evaluation)
    filename = f"autoeval-report-submission-{submission.id}.pdf"

    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

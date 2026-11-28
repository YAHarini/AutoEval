from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from sqlalchemy.sql import func

from app.database import get_db
from app.models.agent_evaluation import AgentEvaluation
from app.models.evaluation_result import EvaluationResult
from app.models.evaluation_run import EvaluationRun
from app.models.submission import Submission
from app.models.submission_file import SubmissionFile
from app.models.tech_stack import TechStack
from app.models.user import User
from app.schemas.submission_schema import SubmissionCreate, SubmissionResponse
from app.services.evaluation_service import extract_originality_alert
from app.services.submission_evidence_service import inspect_sharepoint_link, normalize_sharepoint_link
from app.services.storage_service import save_upload_files
from app.utils.security import get_current_user

router = APIRouter(prefix="/submission", tags=["Submission"])


def _ensure_student(user: User) -> None:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can submit")


def _get_submission_for_user(db: Session, submission_id: int, current_user: User) -> Submission:
    submission = db.query(Submission).filter(Submission.id == submission_id).first()
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")

    if current_user.role != "admin" and submission.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You do not have access to this submission")
    return submission


def _validate_tech_stack(db: Session, tech_stack_id: int) -> None:
    exists = db.query(TechStack).filter(TechStack.id == tech_stack_id).first()
    if not exists:
        raise HTTPException(status_code=404, detail="Tech stack not found")


def _get_tech_stack(db: Session, tech_stack_id: int) -> TechStack:
    tech_stack = db.query(TechStack).filter(TechStack.id == tech_stack_id).first()
    if not tech_stack:
        raise HTTPException(status_code=404, detail="Tech stack not found")
    return tech_stack


def _parse_allowed_file_types(value: str | None) -> set[str]:
    return {
        extension.strip().lower()
        for extension in (value or "").replace(";", ",").split(",")
        if extension.strip()
    }


def _validate_uploaded_project_file_types(uploads: list[UploadFile], tech_stack: TechStack) -> None:
    allowed_extensions = _parse_allowed_file_types(tech_stack.allowed_file_types)
    if not allowed_extensions:
        return

    rejected_files = []
    for upload in uploads:
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in allowed_extensions:
            rejected_files.append(upload.filename or "unnamed file")

    if rejected_files:
        allowed_display = ", ".join(sorted(allowed_extensions))
        rejected_display = ", ".join(rejected_files[:5])
        if len(rejected_files) > 5:
            rejected_display = f"{rejected_display}, and {len(rejected_files) - 5} more"
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid file type for {tech_stack.name}. "
                f"Allowed project file types: {allowed_display}. "
                f"Rejected: {rejected_display}."
            ),
        )


def _ensure_category_submission_available(db: Session, user_id: int, tech_stack_id: int) -> None:
    existing = (
        db.query(Submission)
        .filter(
            Submission.user_id == user_id,
            Submission.tech_stack_id == tech_stack_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail=(
                "You already submitted for this category. "
                "Delete the existing submission before submitting again."
            ),
        )


def _ensure_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")


def _delete_uploaded_file(file_path: str | None) -> None:
    if not file_path:
        return
    try:
        path = Path(file_path)
        if path.exists() and path.is_file():
            path.unlink()
    except OSError:
        pass


def _delete_uploaded_files(file_paths: list[str]) -> None:
    for file_path in file_paths:
        _delete_uploaded_file(file_path)


def _serialize_submission(submission: Submission, db: Session) -> dict:
    tech_stack = db.query(TechStack).filter(TechStack.id == submission.tech_stack_id).first()
    student = db.query(User).filter(User.id == submission.user_id).first()
    approved_by = (
        db.query(User).filter(User.id == submission.approved_by_user_id).first()
        if submission.approved_by_user_id
        else None
    )
    latest_evaluation = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.submission_id == submission.id)
        .first()
    )
    attached_files = (
        db.query(SubmissionFile)
        .filter(SubmissionFile.submission_id == submission.id)
        .order_by(SubmissionFile.id.asc())
        .all()
    )
    latest_run = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.submission_id == submission.id)
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )
    agent_evaluations = []
    if latest_run:
        agent_evaluations = (
            db.query(AgentEvaluation)
            .filter(AgentEvaluation.evaluation_run_id == latest_run.id)
            .order_by(AgentEvaluation.id.asc())
            .all()
        )
    originality_alert = extract_originality_alert(agent_evaluations)
    project_filenames = [
        item.relative_path or item.original_filename
        for item in attached_files
        if item.file_role == "project"
    ]
    report_filenames = [
        item.relative_path or item.original_filename
        for item in attached_files
        if item.file_role == "report"
    ]

    return {
        "id": submission.id,
        "tech_stack_id": submission.tech_stack_id,
        "tech_stack_name": tech_stack.name if tech_stack else None,
        "source_type": submission.source_type,
        "title": submission.title,
        "github_link": submission.github_link,
        "sharepoint_link": submission.sharepoint_link,
        "original_filename": project_filenames[0] if project_filenames else submission.original_filename,
        "report_original_filename": report_filenames[0] if report_filenames else submission.report_original_filename,
        "project_filenames": project_filenames,
        "report_filenames": report_filenames,
        "status": submission.status,
        "evaluation_status": latest_evaluation.status if latest_evaluation else "not_started",
        "evaluation_failure_reason": latest_evaluation.failure_reason if latest_evaluation else None,
        "evaluation_final_feedback": latest_evaluation.final_feedback if latest_evaluation else None,
        "evaluation_overall_score": latest_evaluation.total_score if latest_evaluation else None,
        "evaluation_updated_at": latest_evaluation.updated_at if latest_evaluation else None,
        "evaluation_originality_flagged": originality_alert["originality_flagged"],
        "evaluation_originality_summary": originality_alert["originality_summary"],
        "evaluation_originality_top_similarity": originality_alert["originality_top_similarity"],
        "is_approved": bool(submission.is_approved),
        "approved_at": submission.approved_at,
        "approved_by_name": approved_by.name if approved_by else None,
        "student_name": student.name if student else None,
        "student_email": student.email if student else None,
        "created_at": submission.created_at,
    }


def _create_submission(
    submission: Submission,
    db: Session,
) -> dict:
    db.add(submission)
    db.commit()
    db.refresh(submission)
    return _serialize_submission(submission, db)


@router.post("/", response_model=SubmissionResponse)
def create_link_submission(
    data: SubmissionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ensure_student(current_user)
    _validate_tech_stack(db, data.tech_stack_id)
    _ensure_category_submission_available(db, current_user.id, data.tech_stack_id)

    if not data.github_link and not data.sharepoint_link:
        raise HTTPException(status_code=400, detail="Provide a GitHub link or SharePoint link")

    sharepoint_link = data.sharepoint_link
    if sharepoint_link:
        sharepoint_details = inspect_sharepoint_link(sharepoint_link)
        if not sharepoint_details.get("valid"):
            raise HTTPException(status_code=400, detail=sharepoint_details.get("error"))
        sharepoint_link = normalize_sharepoint_link(sharepoint_link)

    source_type = "github" if data.github_link else "sharepoint"
    submission = Submission(
        user_id=current_user.id,
        tech_stack_id=data.tech_stack_id,
        source_type=source_type,
        status="submitted",
        title=data.title,
        github_link=data.github_link,
        sharepoint_link=sharepoint_link,
    )
    return _create_submission(submission, db)


@router.post("/upload", response_model=SubmissionResponse)
async def create_upload_submission(
    tech_stack_id: int = Form(...),
    title: str | None = Form(default=None),
    project_files: list[UploadFile] = File(...),
    project_relative_paths: list[str] | None = Form(default=None),
    report_files: list[UploadFile] | None = File(default=None),
    report_relative_paths: list[str] | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ensure_student(current_user)
    tech_stack = _get_tech_stack(db, tech_stack_id)
    _ensure_category_submission_available(db, current_user.id, tech_stack_id)

    if not project_files:
        raise HTTPException(status_code=400, detail="Upload at least one project file")
    _validate_uploaded_project_file_types(project_files, tech_stack)

    project_file_infos = await save_upload_files(
        project_files,
        f"user-{current_user.id}",
        project_relative_paths,
    )
    report_file_infos = await save_upload_files(
        report_files or [],
        f"user-{current_user.id}",
        report_relative_paths,
    )

    submission = Submission(
        user_id=current_user.id,
        tech_stack_id=tech_stack_id,
        source_type="file",
        status="submitted",
        title=title,
        file_path=project_file_infos[0]["file_path"],
        original_filename=project_file_infos[0]["original_filename"],
        report_file_path=report_file_infos[0]["file_path"] if report_file_infos else None,
        report_original_filename=report_file_infos[0]["original_filename"] if report_file_infos else None,
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)

    for file_info in project_file_infos:
        db.add(
            SubmissionFile(
                submission_id=submission.id,
                file_role="project",
                file_path=file_info["file_path"],
                original_filename=file_info["original_filename"],
                relative_path=file_info.get("relative_path"),
            )
        )
    for file_info in report_file_infos:
        db.add(
            SubmissionFile(
                submission_id=submission.id,
                file_role="report",
                file_path=file_info["file_path"],
                original_filename=file_info["original_filename"],
                relative_path=file_info.get("relative_path"),
            )
        )
    db.commit()
    return _serialize_submission(submission, db)


@router.get("/mine", response_model=list[SubmissionResponse])
def list_my_submissions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    submissions = (
        db.query(Submission)
        .filter(Submission.user_id == current_user.id)
        .order_by(Submission.created_at.desc())
        .all()
    )
    return [_serialize_submission(submission, db) for submission in submissions]


@router.get("/all", response_model=list[SubmissionResponse])
def list_all_submissions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    submissions = db.query(Submission).order_by(Submission.created_at.desc()).all()
    return [_serialize_submission(submission, db) for submission in submissions]


@router.get("/{submission_id}", response_model=SubmissionResponse)
def get_submission(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    submission = _get_submission_for_user(db, submission_id, current_user)
    return _serialize_submission(submission, db)


@router.patch("/{submission_id}/approve", response_model=SubmissionResponse)
def approve_submission(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ensure_admin(current_user)
    submission = _get_submission_for_user(db, submission_id, current_user)
    latest_evaluation = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.submission_id == submission.id)
        .first()
    )
    if not latest_evaluation or latest_evaluation.status != "completed":
        raise HTTPException(
            status_code=409,
            detail="Approve is available only after the evaluation report is completed",
        )

    submission.is_approved = True
    submission.approved_by_user_id = current_user.id
    submission.approved_at = func.now()
    db.commit()
    db.refresh(submission)
    return _serialize_submission(submission, db)


@router.delete("/{submission_id}")
def delete_submission(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    submission = _get_submission_for_user(db, submission_id, current_user)
    if current_user.role != "admin" and submission.is_approved:
        raise HTTPException(
            status_code=403,
            detail="This submission has been approved by the admin and cannot be deleted by the student",
        )
    attached_files = (
        db.query(SubmissionFile)
        .filter(SubmissionFile.submission_id == submission.id)
        .all()
    )

    evaluation_runs = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.submission_id == submission.id)
        .all()
    )
    evaluation_run_ids = [run.id for run in evaluation_runs]

    if evaluation_run_ids:
        (
            db.query(AgentEvaluation)
            .filter(AgentEvaluation.evaluation_run_id.in_(evaluation_run_ids))
            .delete(synchronize_session=False)
        )

    (
        db.query(SubmissionFile)
        .filter(SubmissionFile.submission_id == submission.id)
        .delete(synchronize_session=False)
    )
    (
        db.query(EvaluationRun)
        .filter(EvaluationRun.submission_id == submission.id)
        .delete(synchronize_session=False)
    )
    (
        db.query(EvaluationResult)
        .filter(EvaluationResult.submission_id == submission.id)
        .delete(synchronize_session=False)
    )

    _delete_uploaded_files([item.file_path for item in attached_files])
    _delete_uploaded_file(submission.file_path)
    _delete_uploaded_file(submission.report_file_path)

    db.delete(submission)
    db.commit()
    return {"message": "Submission deleted successfully"}

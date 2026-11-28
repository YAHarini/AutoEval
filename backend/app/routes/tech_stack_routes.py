from pathlib import Path
import mimetypes

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.category_assignment_file import CategoryAssignmentFile
from app.models.evaluation_criterion import EvaluationCriterion
from app.models.submission import Submission
from app.models.tech_stack import TechStack
from app.schemas.tech_stack_schema import (
    EvaluationCriterionCreate,
    EvaluationCriterionResponse,
    EvaluationCriterionUpdate,
    TechStackCreate,
    TechStackResponse,
    TechStackUpdate,
)
from app.services.storage_service import save_upload_files
from app.utils.security import get_current_user, require_admin

router = APIRouter(prefix="/tech-stack", tags=["Tech Stack"])


def _normalize_allowed_file_types(value: str | None) -> str:
    extensions = []
    seen = set()
    for item in (value or "").replace(";", ",").split(","):
        extension = item.strip().lower()
        if not extension:
            continue
        if not extension.startswith("."):
            extension = f".{extension}"
        if extension not in seen:
            extensions.append(extension)
            seen.add(extension)
    if not extensions:
        raise HTTPException(status_code=400, detail="Add at least one allowed file type, for example .py or .ipynb")
    return ",".join(extensions)


def _delete_uploaded_file(file_path: str | None) -> None:
    if not file_path:
        return
    try:
        path = Path(file_path)
        if path.exists() and path.is_file():
            path.unlink()
    except OSError:
        pass


def _serialize_tech_stack(stack: TechStack, db: Session) -> dict:
    assignment_files = (
        db.query(CategoryAssignmentFile)
        .filter(CategoryAssignmentFile.tech_stack_id == stack.id)
        .order_by(CategoryAssignmentFile.id.asc())
        .all()
    )
    return {
        "id": stack.id,
        "name": stack.name,
        "description": stack.description,
        "allowed_file_types": stack.allowed_file_types,
        "assignment_filenames": [
            item.relative_path or item.original_filename
            for item in assignment_files
        ],
        "assignment_files": [
            {
                "index": index,
                "filename": item.relative_path or item.original_filename,
                "original_filename": item.original_filename,
            }
            for index, item in enumerate(assignment_files)
        ],
    }


@router.post("/")
def create_tech_stack(
    data: TechStackCreate,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    existing = db.query(TechStack).filter(TechStack.name == data.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Category name already exists")

    new_stack = TechStack(
        name=data.name,
        description=data.description,
        allowed_file_types=_normalize_allowed_file_types(data.allowed_file_types),
    )

    db.add(new_stack)
    db.commit()
    db.refresh(new_stack)

    return {"message": "Tech stack created successfully", "tech_stack_id": new_stack.id}


@router.get("/", response_model=list[TechStackResponse])
def list_tech_stacks(db: Session = Depends(get_db)):
    stacks = db.query(TechStack).order_by(TechStack.name).all()
    return [_serialize_tech_stack(stack, db) for stack in stacks]


@router.patch("/{tech_stack_id}", response_model=TechStackResponse)
def update_tech_stack(
    tech_stack_id: int,
    data: TechStackUpdate,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    stack = db.query(TechStack).filter(TechStack.id == tech_stack_id).first()
    if not stack:
        raise HTTPException(status_code=404, detail="Tech stack not found")

    updates = data.model_dump(exclude_unset=True)
    if "allowed_file_types" in updates:
        updates["allowed_file_types"] = _normalize_allowed_file_types(updates["allowed_file_types"])
    next_name = updates.get("name")
    if next_name:
        duplicate = (
            db.query(TechStack)
            .filter(TechStack.name == next_name, TechStack.id != tech_stack_id)
            .first()
        )
        if duplicate:
            raise HTTPException(status_code=400, detail="Category name already exists")

    for field, value in updates.items():
        setattr(stack, field, value)

    db.commit()
    db.refresh(stack)
    return _serialize_tech_stack(stack, db)


@router.post("/{tech_stack_id}/assignment-files", response_model=TechStackResponse)
async def upload_assignment_files(
    tech_stack_id: int,
    assignment_files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    stack = db.query(TechStack).filter(TechStack.id == tech_stack_id).first()
    if not stack:
        raise HTTPException(status_code=404, detail="Tech stack not found")
    if not assignment_files:
        raise HTTPException(status_code=400, detail="Upload at least one assignment file")

    file_infos = await save_upload_files(assignment_files, f"category-{tech_stack_id}/assignment")
    for file_info in file_infos:
        db.add(
            CategoryAssignmentFile(
                tech_stack_id=tech_stack_id,
                file_path=file_info["file_path"],
                original_filename=file_info["original_filename"],
                relative_path=file_info.get("relative_path"),
            )
        )
    db.commit()
    db.refresh(stack)
    return _serialize_tech_stack(stack, db)


@router.delete("/{tech_stack_id}/assignment-files/{file_index}", response_model=TechStackResponse)
def delete_assignment_file(
    tech_stack_id: int,
    file_index: int,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    stack = db.query(TechStack).filter(TechStack.id == tech_stack_id).first()
    if not stack:
        raise HTTPException(status_code=404, detail="Tech stack not found")

    assignment_files = (
        db.query(CategoryAssignmentFile)
        .filter(CategoryAssignmentFile.tech_stack_id == tech_stack_id)
        .order_by(CategoryAssignmentFile.id.asc())
        .all()
    )
    if file_index < 0 or file_index >= len(assignment_files):
        raise HTTPException(status_code=404, detail="Assignment file not found")

    file_item = assignment_files[file_index]
    _delete_uploaded_file(file_item.file_path)
    db.delete(file_item)
    db.commit()
    db.refresh(stack)
    return _serialize_tech_stack(stack, db)


@router.get("/{tech_stack_id}/assignment-files/{file_index}/open")
def open_assignment_file(
    tech_stack_id: int,
    file_index: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    stack = db.query(TechStack).filter(TechStack.id == tech_stack_id).first()
    if not stack:
        raise HTTPException(status_code=404, detail="Tech stack not found")

    assignment_files = (
        db.query(CategoryAssignmentFile)
        .filter(CategoryAssignmentFile.tech_stack_id == tech_stack_id)
        .order_by(CategoryAssignmentFile.id.asc())
        .all()
    )
    if file_index < 0 or file_index >= len(assignment_files):
        raise HTTPException(status_code=404, detail="Assignment file not found")

    file_item = assignment_files[file_index]
    path = Path(file_item.file_path)
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Assignment file is missing from storage")

    media_type = mimetypes.guess_type(file_item.original_filename)[0] or "application/octet-stream"
    return FileResponse(
        path,
        media_type=media_type,
        filename=file_item.original_filename,
        content_disposition_type="inline",
    )


@router.delete("/{tech_stack_id}")
def delete_tech_stack(
    tech_stack_id: int,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    stack = db.query(TechStack).filter(TechStack.id == tech_stack_id).first()
    if not stack:
        raise HTTPException(status_code=404, detail="Tech stack not found")

    has_submissions = (
        db.query(Submission.id)
        .filter(Submission.tech_stack_id == tech_stack_id)
        .first()
    )
    if has_submissions:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete a category that already has submissions",
        )

    assignment_files = (
        db.query(CategoryAssignmentFile)
        .filter(CategoryAssignmentFile.tech_stack_id == tech_stack_id)
        .all()
    )
    for file_item in assignment_files:
        _delete_uploaded_file(file_item.file_path)
    db.query(CategoryAssignmentFile).filter(CategoryAssignmentFile.tech_stack_id == tech_stack_id).delete()
    db.query(EvaluationCriterion).filter(EvaluationCriterion.tech_stack_id == tech_stack_id).delete()
    db.delete(stack)
    db.commit()
    return {"message": "Category deleted successfully"}


@router.get("/{tech_stack_id}/criteria", response_model=list[EvaluationCriterionResponse])
def list_criteria(tech_stack_id: int, db: Session = Depends(get_db)):
    stack = db.query(TechStack).filter(TechStack.id == tech_stack_id).first()
    if not stack:
        raise HTTPException(status_code=404, detail="Tech stack not found")

    return (
        db.query(EvaluationCriterion)
        .filter(EvaluationCriterion.tech_stack_id == tech_stack_id)
        .order_by(EvaluationCriterion.agent_name, EvaluationCriterion.id)
        .all()
    )


@router.post("/{tech_stack_id}/criteria", response_model=EvaluationCriterionResponse)
def create_criterion(
    tech_stack_id: int,
    data: EvaluationCriterionCreate,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    stack = db.query(TechStack).filter(TechStack.id == tech_stack_id).first()
    if not stack:
        raise HTTPException(status_code=404, detail="Tech stack not found")

    criterion = EvaluationCriterion(tech_stack_id=tech_stack_id, **data.model_dump())
    db.add(criterion)
    db.commit()
    db.refresh(criterion)
    return criterion


@router.patch("/criteria/{criterion_id}", response_model=EvaluationCriterionResponse)
def update_criterion(
    criterion_id: int,
    data: EvaluationCriterionUpdate,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    criterion = (
        db.query(EvaluationCriterion)
        .filter(EvaluationCriterion.id == criterion_id)
        .first()
    )
    if not criterion:
        raise HTTPException(status_code=404, detail="Criterion not found")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(criterion, field, value)

    db.commit()
    db.refresh(criterion)
    return criterion


@router.delete("/criteria/{criterion_id}")
def delete_criterion(
    criterion_id: int,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    criterion = (
        db.query(EvaluationCriterion)
        .filter(EvaluationCriterion.id == criterion_id)
        .first()
    )
    if not criterion:
        raise HTTPException(status_code=404, detail="Criterion not found")

    db.delete(criterion)
    db.commit()
    return {"message": "Criterion deleted successfully"}

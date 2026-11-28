import hashlib
import re
from typing import Any

from sqlalchemy.orm import Session

from app.models.submission import Submission
from app.models.submission_file import SubmissionFile
from app.models.tech_stack import TechStack
from app.models.user import User
from app.services.submission_evidence_service import build_submission_evidence

VERY_HIGH_SIMILARITY_THRESHOLD = 0.9


def _normalize_text(text: str) -> str:
    lowered = text.lower()
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def _artifact_fingerprint(artifact: dict[str, Any]) -> str | None:
    text = _normalize_text(artifact.get("text", ""))
    if len(text) < 80:
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _build_profile(evidence_bundle: dict[str, Any]) -> dict[str, Any]:
    artifacts = [
        artifact
        for artifact in evidence_bundle.get("artifacts", [])
        if artifact.get("artifact_type") in {"code", "notebook", "documentation", "report"}
    ]
    normalized_fragments = []
    tokens: set[str] = set()
    fingerprints: set[str] = set()

    for artifact in artifacts:
        normalized_text = _normalize_text(artifact.get("text", ""))
        if len(normalized_text) < 40:
            continue
        normalized_fragments.append(normalized_text[:12000])
        tokens.update(token for token in normalized_text.split(" ") if len(token) >= 4)
        fingerprint = _artifact_fingerprint(artifact)
        if fingerprint:
            fingerprints.add(fingerprint)

    return {
        "artifact_count": len(artifacts),
        "tokens": tokens,
        "fingerprints": fingerprints,
        "text": "\n".join(normalized_fragments),
    }


def _similarity_score(current_profile: dict[str, Any], other_profile: dict[str, Any]) -> dict[str, Any]:
    current_tokens = current_profile["tokens"]
    other_tokens = other_profile["tokens"]
    token_similarity = 0.0
    shared_token_count = 0
    if current_tokens and other_tokens:
        shared_token_count = len(current_tokens.intersection(other_tokens))
        token_similarity = shared_token_count / len(current_tokens.union(other_tokens))

    current_fingerprints = current_profile["fingerprints"]
    other_fingerprints = other_profile["fingerprints"]
    exact_match_count = len(current_fingerprints.intersection(other_fingerprints))
    exact_match_ratio = 0.0
    if current_fingerprints and other_fingerprints:
        exact_match_ratio = exact_match_count / min(len(current_fingerprints), len(other_fingerprints))

    score = max(token_similarity, exact_match_ratio)
    exact_content_match = exact_match_count > 0
    flagged = exact_content_match or score >= VERY_HIGH_SIMILARITY_THRESHOLD

    return {
        "score": round(score, 4),
        "token_similarity": round(token_similarity, 4),
        "shared_token_count": shared_token_count,
        "exact_match_count": exact_match_count,
        "exact_match_ratio": round(exact_match_ratio, 4),
        "exact_content_match": exact_content_match,
        "flagged": flagged,
    }


def detect_plagiarism_matches(
    db: Session,
    current_submission: Submission,
    current_evidence_bundle: dict[str, Any],
    *,
    max_matches: int = 3,
) -> dict[str, Any]:
    current_profile = _build_profile(current_evidence_bundle)
    if not current_profile["tokens"] and not current_profile["fingerprints"]:
        return {
            "flagged": False,
            "compared_submission_count": 0,
            "matches": [],
        }

    earlier_submissions = (
        db.query(Submission)
        .filter(Submission.id != current_submission.id)
        .filter(Submission.user_id != current_submission.user_id)
        .order_by(Submission.created_at.desc())
        .all()
    )

    matches: list[dict[str, Any]] = []
    compared_submission_count = 0

    for other_submission in earlier_submissions:
        # Only compare against submissions that existed first. The earliest submitter
        # should not be penalized when later candidates submit the same work.
        if other_submission.created_at and current_submission.created_at:
            if other_submission.created_at > current_submission.created_at:
                continue
            if (
                other_submission.created_at == current_submission.created_at
                and other_submission.id > current_submission.id
            ):
                continue
        elif other_submission.id > current_submission.id:
            continue

        other_files = (
            db.query(SubmissionFile)
            .filter(SubmissionFile.submission_id == other_submission.id)
            .order_by(SubmissionFile.id.asc())
            .all()
        )
        other_tech_stack = (
            db.query(TechStack)
            .filter(TechStack.id == other_submission.tech_stack_id)
            .first()
        )
        other_user = (
            db.query(User)
            .filter(User.id == other_submission.user_id)
            .first()
        )

        try:
            other_evidence_bundle = build_submission_evidence(other_submission, other_tech_stack, other_files)
        except Exception:
            continue

        other_profile = _build_profile(other_evidence_bundle)
        if not other_profile["tokens"] and not other_profile["fingerprints"]:
            continue

        compared_submission_count += 1
        similarity = _similarity_score(current_profile, other_profile)
        if not similarity["flagged"]:
            continue

        matches.append(
            {
                "submission_id": other_submission.id,
                "student_name": other_user.name if other_user else None,
                "student_email": other_user.email if other_user else None,
                "title": other_submission.title,
                "created_at": other_submission.created_at.isoformat() if other_submission.created_at else None,
                "tech_stack_id": other_submission.tech_stack_id,
                "tech_stack_name": other_tech_stack.name if other_tech_stack else None,
                **similarity,
            }
        )

    matches.sort(
        key=lambda item: (
            item["score"],
            item["exact_match_count"],
            item["shared_token_count"],
        ),
        reverse=True,
    )
    top_matches = matches[:max_matches]

    return {
        "flagged": bool(top_matches),
        "compared_submission_count": compared_submission_count,
        "matches": top_matches,
    }

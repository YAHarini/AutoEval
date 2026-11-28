import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.agent_evaluation import AgentEvaluation
from app.models.category_assignment_file import CategoryAssignmentFile
from app.models.evaluation_criterion import EvaluationCriterion
from app.models.evaluation_result import EvaluationResult
from app.models.evaluation_run import EvaluationRun
from app.models.submission import Submission
from app.models.submission_file import SubmissionFile
from app.models.tech_stack import TechStack
from app.services.autogen_evaluation_service import run_autogen_evaluation
from app.services.criteria_service import get_criteria_for_tech_stack
from app.services.plagiarism_detection_service import detect_plagiarism_matches
from app.services.submission_evidence_service import build_submission_evidence


def _dump_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False)


def _load_json(data: str | None, default: Any) -> Any:
    if not data:
        return default
    try:
        return json.loads(data)
    except json.JSONDecodeError:
        return default


def _normalize_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [line.strip() for line in value.splitlines() if line.strip()]
    return [str(value)]


def normalize_evaluation_error(exc: Exception) -> str:
    message = str(exc).strip()
    lowered = message.lower()
    if "no evaluation criteria are configured" in lowered:
        return message
    if "sharepoint" in lowered or "onedrive" in lowered:
        if "access was denied" in lowered or "unauthorized" in lowered or "401" in lowered or "403" in lowered:
            return (
                "SharePoint access failed because this link requires your signed-in work account. "
                "Use a shared link that opens outside your Wipro session, or upload the files directly."
            )
    if "github fetch failed:" in lowered:
        return message
    if any(host in lowered for host in ["api.github.com", "github.com", "codeload.github.com", "raw.githubusercontent.com"]):
        if (
            "failed to establish a new connection" in lowered
            or "forbidden by its access permissions" in lowered
            or "max retries exceeded" in lowered
            or "name or service not known" in lowered
        ):
            return f"GitHub fetch failed on the server: {message}"
    if "without evidence_artifact_ids" in lowered or "returned no cited evidence" in lowered:
        return "Evaluation could not complete because the AI review did not return enough evidence for scoring. Please run the evaluation again."
    if "cited artifacts it did not read" in lowered or "used unread artifacts" in lowered or "used unassigned artifacts" in lowered:
        return "Evaluation could not complete because the AI review returned inconsistent evidence. Please run the evaluation again."
    if "no valid structured json payload found" in lowered or "invalid response format" in lowered:
        return "Evaluation failed because the AI model returned an invalid response format. Please run evaluation again. If the problem continues, try a smaller submission."
    if "rate_limit_exceeded" in lowered or "rate limit reached" in lowered or "tokens per minute" in lowered:
        return "Evaluation failed because the configured AI model hit a size or rate limit. Try a smaller submission or run the evaluation again in a moment."
    if "tool call validation failed" in lowered or "tool_use_failed" in lowered:
        return "Evaluation failed because the AI model returned an unsupported tool response. Please run evaluation again."
    if message:
        return message
    return f"{exc.__class__.__name__}: Unknown evaluation error"


def _get_or_create_evaluation_result(db: Session, submission_id: int) -> EvaluationResult:
    existing = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.submission_id == submission_id)
        .first()
    )
    if existing:
        return existing

    created = EvaluationResult(
        submission_id=submission_id,
        status="not_started",
    )
    db.add(created)
    db.flush()
    return created


def _purge_previous_evaluations(db: Session, submission_id: int) -> None:
    previous_run_ids = [
        run_id
        for (run_id,) in (
            db.query(EvaluationRun.id)
            .filter(EvaluationRun.submission_id == submission_id)
            .all()
        )
    ]
    if not previous_run_ids:
        return

    (
        db.query(AgentEvaluation)
        .filter(AgentEvaluation.evaluation_run_id.in_(previous_run_ids))
        .delete(synchronize_session=False)
    )
    (
        db.query(EvaluationRun)
        .filter(EvaluationRun.id.in_(previous_run_ids))
        .delete(synchronize_session=False)
    )


def _average_confidence(agent_outputs: list[dict[str, Any]]) -> str:
    mapping = {"low": 1, "medium": 2, "high": 3}
    reverse = {1: "low", 2: "medium", 3: "high"}
    values = [mapping.get(str(item.get("confidence", "")).lower(), 1) for item in agent_outputs]
    if not values:
        return "low"
    average = round(sum(values) / len(values))
    return reverse.get(average, "low")


def _group_criteria(criteria: list[EvaluationCriterion]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for criterion in criteria:
        grouped.setdefault(criterion.agent_name, []).append(
            {
                "id": criterion.id,
                "agent_name": criterion.agent_name,
                "name": criterion.name,
                "description": criterion.description,
                "weight": criterion.weight,
                "max_score": criterion.max_score,
            }
        )
    return grouped


def _calculate_breakdown(
    specialist_outputs: list[dict[str, Any]],
    criteria_by_agent: dict[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], float]:
    criterion_lookup = {
        criterion["id"]: criterion
        for criteria in criteria_by_agent.values()
        for criterion in criteria
    }
    criterion_name_lookup = {
        criterion["name"].strip().lower(): criterion
        for criteria in criteria_by_agent.values()
        for criterion in criteria
    }

    breakdown: list[dict[str, Any]] = []
    weighted_score_sum = 0.0
    weight_sum = 0.0

    for output in specialist_outputs:
        agent_name = output.get("agent")
        for criterion_score in output.get("criteria_scores", []) or []:
            criterion_id = criterion_score.get("criterion_id")
            criterion = criterion_lookup.get(criterion_id)
            if not criterion:
                criterion_name = str(criterion_score.get("criterion_name", "")).strip().lower()
                criterion = criterion_name_lookup.get(criterion_name)
            if not criterion:
                continue
            score = criterion_score.get("score")
            max_score = criterion_score.get("max_score") or criterion["max_score"]
            if score is None or max_score in (0, None):
                continue

            normalized = max(min(float(score), float(max_score)), 0.0) / float(max_score)
            weight = float(criterion["weight"])
            weighted_score_sum += normalized * weight
            weight_sum += weight
            breakdown.append(
                {
                    "criterion_id": criterion_id,
                    "criterion_name": criterion["name"],
                    "agent_name": agent_name,
                    "score": float(score),
                    "max_score": float(max_score),
                    "weight": weight,
                    "reason": criterion_score.get("reason", ""),
                }
            )

    overall_score = round((weighted_score_sum / weight_sum) * 100, 2) if weight_sum else 0.0
    return breakdown, overall_score


def _persist_agent_outputs(
    db: Session,
    evaluation_run_id: int,
    specialist_outputs: list[dict[str, Any]],
) -> list[AgentEvaluation]:
    saved_outputs: list[AgentEvaluation] = []
    for output in specialist_outputs:
        agent_evaluation = AgentEvaluation(
            evaluation_run_id=evaluation_run_id,
            agent_name=output.get("agent"),
            score=output.get("score"),
            confidence=output.get("confidence"),
            summary=output.get("summary"),
            strengths="\n".join(_normalize_list(output.get("strengths"))),
            weaknesses="\n".join(_normalize_list(output.get("weaknesses"))),
            suggestions="\n".join(_normalize_list(output.get("suggestions"))),
            rubric_breakdown=_dump_json(
                {
                    "criteria_scores": output.get("criteria_scores", []),
                    "skipped": bool(output.get("skipped", False)),
                    "skip_reason": output.get("skip_reason"),
                }
            ),
            evidence_used=_dump_json(output.get("evidence_used", [])),
            tool_usage=_dump_json(output.get("tool_usage", [])),
        )
        db.add(agent_evaluation)
        saved_outputs.append(agent_evaluation)
    db.flush()
    return saved_outputs


async def evaluate_submission(
    submission_id: int,
    triggered_by_user_id: int,
    db: Session,
):
    submission = db.query(Submission).filter(Submission.id == submission_id).first()
    if not submission:
        return None

    tech_stack = (
        db.query(TechStack)
        .filter(TechStack.id == submission.tech_stack_id)
        .first()
    )
    submission_files = (
        db.query(SubmissionFile)
        .filter(SubmissionFile.submission_id == submission_id)
        .order_by(SubmissionFile.id.asc())
        .all()
    )
    assignment_files = (
        db.query(CategoryAssignmentFile)
        .filter(CategoryAssignmentFile.tech_stack_id == submission.tech_stack_id)
        .order_by(CategoryAssignmentFile.id.asc())
        .all()
    )

    _purge_previous_evaluations(db, submission_id)

    evaluation_run = EvaluationRun(
        submission_id=submission_id,
        triggered_by_user_id=triggered_by_user_id,
        status="evaluating",
    )
    db.add(evaluation_run)
    db.flush()

    latest_result = _get_or_create_evaluation_result(db, submission_id)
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
    submission.status = "submitted"
    db.commit()

    try:
        criteria = get_criteria_for_tech_stack(db, submission.tech_stack_id)
        if not criteria:
            category_name = tech_stack.name if tech_stack else f"category #{submission.tech_stack_id}"
            raise ValueError(
                f"No evaluation criteria are configured for {category_name}. "
                "Ask an admin to add category-specific rubric criteria before running evaluation."
            )
        criteria_by_agent = _group_criteria(criteria)
        evidence_bundle = build_submission_evidence(submission, tech_stack, submission_files, assignment_files)
        if not evidence_bundle.get("artifacts"):
            github_error = (
                evidence_bundle.get("source_details", {})
                .get("github", {})
                .get("error")
            )
            sharepoint_error = (
                evidence_bundle.get("source_details", {})
                .get("sharepoint", {})
                .get("error")
            )
            if github_error:
                raise ValueError(github_error)
            if sharepoint_error:
                raise ValueError(sharepoint_error)
            raise ValueError("No readable project artifacts were extracted from the submission.")
        plagiarism_context = detect_plagiarism_matches(db, submission, evidence_bundle)
        autogen_result = await run_autogen_evaluation(
            evidence_bundle,
            criteria_by_agent,
            plagiarism_context=plagiarism_context,
        )

        specialist_outputs = autogen_result["specialist_outputs"]
        feedback_result = autogen_result["feedback_result"]
        effective_criteria_by_agent = autogen_result.get("criteria_by_agent", criteria_by_agent)
        breakdown, overall_score = _calculate_breakdown(specialist_outputs, effective_criteria_by_agent)

        evaluation_run.status = "completed"
        evaluation_run.overall_score = overall_score
        evaluation_run.overall_confidence = feedback_result.get("overall_confidence") or _average_confidence(specialist_outputs)
        evaluation_run.rubric_breakdown = _dump_json(breakdown)
        evaluation_run.final_feedback = feedback_result.get("final_feedback", "")
        evaluation_run.strengths = "\n".join(_normalize_list(feedback_result.get("strengths")))
        evaluation_run.weaknesses = "\n".join(_normalize_list(feedback_result.get("weaknesses")))
        evaluation_run.suggestions = "\n".join(_normalize_list(feedback_result.get("suggestions")))
        evaluation_run.failure_reason = None
        evaluation_run.raw_agent_messages = _dump_json(autogen_result["raw_messages"])

        saved_agent_outputs = _persist_agent_outputs(db, evaluation_run.id, specialist_outputs)

        latest_result.status = "completed"
        latest_result.code_score = next(
            (item.get("score") for item in specialist_outputs if item.get("agent") == "code_review_agent"),
            None,
        )
        latest_result.documentation_score = next(
            (item.get("score") for item in specialist_outputs if item.get("agent") == "documentation_agent"),
            None,
        )
        latest_result.total_score = overall_score
        latest_result.overall_confidence = evaluation_run.overall_confidence
        latest_result.strengths = evaluation_run.strengths
        latest_result.weaknesses = evaluation_run.weaknesses
        latest_result.suggestions = evaluation_run.suggestions
        latest_result.final_feedback = evaluation_run.final_feedback
        latest_result.failure_reason = None

        db.commit()
        db.refresh(evaluation_run)

        return {
            "evaluation_run": evaluation_run,
            "agent_evaluations": saved_agent_outputs,
            "raw_messages": autogen_result["raw_messages"],
        }
    except Exception as exc:
        failure_reason = normalize_evaluation_error(exc)
        evaluation_run.status = "failed"
        evaluation_run.failure_reason = failure_reason
        evaluation_run.raw_agent_messages = _dump_json(
            [{
                "source": "system",
                "content": {
                    "error": failure_reason,
                    "exception_type": exc.__class__.__name__,
                },
            }]
        )
        latest_result.status = "failed"
        latest_result.failure_reason = failure_reason
        latest_result.total_score = None
        latest_result.overall_confidence = None
        latest_result.strengths = None
        latest_result.weaknesses = None
        latest_result.suggestions = None
        latest_result.final_feedback = None
        submission.status = "submitted"
        db.commit()
        raise


def _serialize_agent_evaluation(agent_evaluation: AgentEvaluation) -> dict[str, Any]:
    rubric_payload = _load_json(agent_evaluation.rubric_breakdown, [])
    if isinstance(rubric_payload, dict):
        criteria_scores = rubric_payload.get("criteria_scores", [])
        skipped = bool(rubric_payload.get("skipped", False))
        skip_reason = rubric_payload.get("skip_reason")
    else:
        criteria_scores = rubric_payload
        skipped = False
        skip_reason = None

    return {
        "agent_name": agent_evaluation.agent_name,
        "score": agent_evaluation.score,
        "confidence": agent_evaluation.confidence,
        "summary": agent_evaluation.summary,
        "strengths": _normalize_list(agent_evaluation.strengths),
        "weaknesses": _normalize_list(agent_evaluation.weaknesses),
        "suggestions": _normalize_list(agent_evaluation.suggestions),
        "rubric_breakdown": criteria_scores,
        "evidence_used": _load_json(agent_evaluation.evidence_used, []),
        "tool_usage": _load_json(agent_evaluation.tool_usage, []),
        "skipped": skipped,
        "skip_reason": skip_reason,
    }


def _originality_summary_from_match(top_match: dict[str, Any] | None, summary: str | None) -> str | None:
    if summary:
        return summary
    if not top_match:
        return None
    score = top_match.get("score")
    try:
        similarity = f"{round(float(score) * 100, 1)}%"
    except (TypeError, ValueError):
        similarity = "highly"
    title = top_match.get("title") or f"submission #{top_match.get('submission_id')}"
    return f"Originality flagged: strongest earlier match is {similarity} similar to {title}."


def extract_originality_alert(agent_evaluations: list[AgentEvaluation]) -> dict[str, Any]:
    for agent_evaluation in agent_evaluations:
        if agent_evaluation.agent_name != "plagiarism_agent":
            continue

        tool_usage = _load_json(agent_evaluation.tool_usage, [])
        if not isinstance(tool_usage, list):
            tool_usage = []

        for usage in tool_usage:
            if not isinstance(usage, dict):
                continue
            if usage.get("action") != "cross_submission_similarity_check":
                continue

            matches = usage.get("matches") or []
            top_match = usage.get("top_match") or (matches[0] if matches else None)
            flagged = bool(usage.get("flagged")) or bool(matches)
            top_similarity = usage.get("top_similarity")
            if top_similarity is None and top_match:
                top_similarity = top_match.get("score")

            if flagged:
                return {
                    "originality_flagged": True,
                    "originality_summary": _originality_summary_from_match(top_match, agent_evaluation.summary),
                    "originality_top_similarity": top_similarity,
                    "originality_matches": matches,
                }

    return {
        "originality_flagged": False,
        "originality_summary": None,
        "originality_top_similarity": None,
        "originality_matches": [],
    }


def extract_feedback_highlights(evaluation_run: EvaluationRun) -> list[str]:
    raw_messages = _load_json(evaluation_run.raw_agent_messages, [])
    if not isinstance(raw_messages, list):
        return []

    for message in raw_messages:
        if not isinstance(message, dict) or message.get("source") != "feedback_generator_agent":
            continue
        content = message.get("content")
        if not isinstance(content, dict):
            continue
        return _normalize_list(content.get("feedback_highlights"))

    return []


def serialize_evaluation_run(evaluation_run: EvaluationRun, agent_evaluations: list[AgentEvaluation]) -> dict[str, Any]:
    originality_alert = extract_originality_alert(agent_evaluations)
    return {
        "id": evaluation_run.id,
        "submission_id": evaluation_run.submission_id,
        "status": evaluation_run.status,
        "overall_score": evaluation_run.overall_score,
        "overall_confidence": evaluation_run.overall_confidence,
        "strengths": _normalize_list(evaluation_run.strengths),
        "weaknesses": _normalize_list(evaluation_run.weaknesses),
        "suggestions": _normalize_list(evaluation_run.suggestions),
        "rubric_breakdown": _load_json(evaluation_run.rubric_breakdown, []),
        "final_feedback": evaluation_run.final_feedback,
        "feedback_highlights": extract_feedback_highlights(evaluation_run),
        "failure_reason": evaluation_run.failure_reason,
        "created_at": evaluation_run.created_at,
        **originality_alert,
        "agent_evaluations": [
            _serialize_agent_evaluation(agent_evaluation)
            for agent_evaluation in agent_evaluations
        ],
    }


def serialize_legacy_evaluation_result(
    submission: Submission,
    evaluation_result: EvaluationResult,
) -> dict[str, Any]:
    return {
        "id": evaluation_result.id,
        "submission_id": evaluation_result.submission_id,
        "status": evaluation_result.status or "completed",
        "overall_score": evaluation_result.total_score,
        "overall_confidence": evaluation_result.overall_confidence,
        "strengths": _normalize_list(evaluation_result.strengths),
        "weaknesses": _normalize_list(evaluation_result.weaknesses),
        "suggestions": _normalize_list(evaluation_result.suggestions),
        "rubric_breakdown": [],
        "final_feedback": evaluation_result.final_feedback,
        "feedback_highlights": [],
        "failure_reason": evaluation_result.failure_reason,
        "created_at": submission.updated_at or submission.created_at,
        "originality_flagged": False,
        "originality_summary": None,
        "originality_top_similarity": None,
        "originality_matches": [],
        "agent_evaluations": [],
    }


def get_evaluation_history(submission_id: int, db: Session) -> list[dict[str, Any]]:
    latest_run = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.submission_id == submission_id)
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )
    if latest_run:
        agent_evaluations = (
            db.query(AgentEvaluation)
            .filter(AgentEvaluation.evaluation_run_id == latest_run.id)
            .order_by(AgentEvaluation.id.asc())
            .all()
        )
        return [serialize_evaluation_run(latest_run, agent_evaluations)]

    submission = db.query(Submission).filter(Submission.id == submission_id).first()
    legacy_result = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.submission_id == submission_id)
        .first()
    )
    if submission and legacy_result:
        return [serialize_legacy_evaluation_result(submission, legacy_result)]

    return []

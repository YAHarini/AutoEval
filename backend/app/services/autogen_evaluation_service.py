import ast
import json
import re
from typing import Any

from autogen_agentchat.messages import TextMessage

from app.agents.autogen_team import build_agents


AGENT_ROLE_MAP = {
    "code": "code_review_agent",
    "documentation": "documentation_agent",
    "plagiarism": "plagiarism_agent",
    "ml": "ml_evaluation_agent",
}

SPECIALIST_AGENT_ORDER = [
    "code_review_agent",
    "documentation_agent",
    "plagiarism_agent",
    "ml_evaluation_agent",
]

ASSIGNMENT_MATCH_CRITERION_ID = -9001


def _parse_structured_payload(candidate: str) -> dict[str, Any] | None:
    candidate = candidate.strip()
    if not candidate:
        return None

    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    try:
        parsed = ast.literal_eval(candidate)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    return None


def extract_json_block(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    fenced_match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL | re.IGNORECASE)

    candidates = [
        cleaned,
        cleaned.replace("```json", "").replace("```", "").strip(),
    ]
    if fenced_match:
        candidates.append(fenced_match.group(1).strip())

    object_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if object_match:
        candidates.append(object_match.group(0).strip())

    for candidate in candidates:
        parsed = _parse_structured_payload(candidate)
        if parsed is not None:
            return parsed

    raise ValueError(f"No valid structured JSON payload found in agent output: {cleaned[:300]}")


def _stringify_agent_content(content: Any) -> str:
    if isinstance(content, list):
        return " ".join(str(item) for item in content)
    return str(content)


async def run_single_agent(agent: Any, prompt: str, *, max_attempts: int = 2) -> dict[str, Any]:
    current_prompt = prompt
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        response = await agent.on_messages(
            [TextMessage(content=current_prompt, source="user")],
            cancellation_token=None,
        )

        content = _stringify_agent_content(response.chat_message.content)
        try:
            return extract_json_block(content)
        except ValueError as exc:
            last_error = exc
            if attempt >= max_attempts:
                break
            current_prompt = (
                f"{prompt}\n\n"
                "Your previous reply was invalid for the evaluator.\n"
                "Reply again using only one valid JSON object.\n"
                "Do not include explanations, markdown fences, or analysis."
            )

    if last_error is not None:
        raise last_error
    raise ValueError("The AI model did not return a usable response")


def _criteria_payload(criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": item["id"],
            "name": item["name"],
            "description": item["description"],
            "weight": item["weight"],
            "max_score": item["max_score"],
        }
        for item in criteria
    ]


def _assignment_artifact_ids(evidence_bundle: dict[str, Any]) -> list[str]:
    return [
        artifact["id"]
        for artifact in evidence_bundle.get("artifacts", [])
        if artifact.get("artifact_type") == "assignment" or "assignment" in artifact.get("tags", [])
    ]


def _has_assignment_artifacts(evidence_bundle: dict[str, Any]) -> bool:
    return bool(_assignment_artifact_ids(evidence_bundle))


def _augment_criteria_for_assignment_requirements(
    criteria_by_agent: dict[str, list[dict[str, Any]]],
    evidence_bundle: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    if not _has_assignment_artifacts(evidence_bundle):
        return criteria_by_agent

    augmented = {
        agent_name: [dict(criterion) for criterion in criteria]
        for agent_name, criteria in criteria_by_agent.items()
    }
    code_criteria = augmented.setdefault("code_review_agent", [])
    if any(criterion.get("id") == ASSIGNMENT_MATCH_CRITERION_ID for criterion in code_criteria):
        return augmented

    existing_weight_sum = sum(float(criterion.get("weight", 1.0)) for criterion in code_criteria) or 1.0
    augmented["code_review_agent"] = [
        {
            "id": ASSIGNMENT_MATCH_CRITERION_ID,
            "agent_name": "code_review_agent",
            "name": "Assignment requirement match",
            "description": (
                "Evaluate whether the student submission directly answers or implements the admin-provided "
                "reference/task/question files. Give a very low score if the submission solves a different assignment, "
                "even when the code itself is readable."
            ),
            "weight": existing_weight_sum,
            "max_score": 10,
        },
        *code_criteria,
    ]
    return augmented


def _plagiarism_score_for_similarity(max_score: float, similarity: float, flagged: bool) -> float:
    if not flagged:
        return float(max_score)
    if similarity >= 0.9:
        return round(max_score * 0.1, 2)
    if similarity >= 0.8:
        return round(max_score * 0.25, 2)
    if similarity >= 0.7:
        return round(max_score * 0.4, 2)
    return round(max_score * 0.6, 2)


def _build_plagiarism_output(
    criteria: list[dict[str, Any]],
    assigned_ids: list[str],
    plagiarism_context: dict[str, Any],
) -> dict[str, Any]:
    matches = plagiarism_context.get("matches", [])
    flagged = bool(plagiarism_context.get("flagged")) and bool(matches)
    compared_count = plagiarism_context.get("compared_submission_count", 0)
    top_match = matches[0] if matches else None
    top_similarity = float(top_match.get("score", 0.0)) if top_match else 0.0
    exact_content_match = bool(top_match.get("exact_content_match")) if top_match else False
    cited_ids = assigned_ids[: min(3, len(assigned_ids))]

    if flagged and top_match:
        if exact_content_match:
            summary = (
                f"This submission was flagged because it matches content from an earlier candidate submission. "
                f"The strongest earlier match was {round(top_similarity * 100, 1)}% similar."
            )
        else:
            summary = (
                f"This submission was flagged because it closely matches an earlier candidate submission. "
                f"The strongest earlier match was {round(top_similarity * 100, 1)}% similar."
            )
        strengths = []
        weaknesses = [
            "The work appears to overlap with content submitted earlier by another candidate.",
            "This submission should be reviewed as a likely duplicate or near-duplicate of earlier work.",
        ]
        suggestions = [
            "Review the matched sections against the earlier submission before final approval.",
            "Ask the candidate to justify authorship and explain the implementation in detail.",
        ]
        confidence = "high"
    else:
        summary = (
            f"No strong matches were found against earlier candidate submissions."
        )
        strengths = ["No high-confidence plagiarism match was found against earlier candidate submissions."]
        weaknesses = []
        suggestions = ["Continue using citation and attribution where external ideas or references informed the work."]
        confidence = "medium"

    criteria_scores = []
    for criterion in criteria:
        score = _plagiarism_score_for_similarity(criterion["max_score"], top_similarity, flagged)
        if flagged:
            if exact_content_match:
                reason = f"Flagged because the content matches an earlier submission. Top match: {round(top_similarity * 100, 1)}%."
            else:
                reason = f"Flagged because the submission closely matches an earlier submission. Top match: {round(top_similarity * 100, 1)}%."
        else:
            reason = "No strong similarity match was detected against earlier candidate submissions."
        criteria_scores.append(
            {
                "criterion_id": criterion["id"],
                "criterion_name": criterion["name"],
                "score": score,
                "max_score": criterion["max_score"],
                "reason": reason,
                "evidence_artifact_ids": cited_ids,
            }
        )

    overall_score = None
    if criteria_scores:
        overall_score = round(
            sum(float(item["score"]) / float(item["max_score"]) for item in criteria_scores) / len(criteria_scores) * 100,
            2,
        )

    return {
        "agent": "plagiarism_agent",
        "summary": summary,
        "score": overall_score,
        "confidence": confidence,
        "criteria_scores": criteria_scores,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "suggestions": suggestions,
        "evidence_used": [
            {
                "artifact_id": artifact_id,
                "reason": "Used as evidence for cross-submission similarity comparison.",
            }
            for artifact_id in cited_ids
        ],
        "tool_usage": [
            {
                "action": "cross_submission_similarity_check",
                "flagged": flagged,
                "compared_submission_count": compared_count,
                "top_similarity": round(top_similarity, 4),
                "top_match": top_match,
                "matches": matches,
            }
        ],
        "originality_flagged": flagged,
        "originality_top_similarity": round(top_similarity, 4),
        "originality_top_match": top_match,
    }


def _default_assignments(
    evidence_bundle: dict[str, Any],
    configured_agents: list[str] | None = None,
) -> dict[str, list[str]]:
    artifacts = evidence_bundle.get("artifacts", [])
    assignment_ids = _assignment_artifact_ids(evidence_bundle)
    code_ids = [artifact["id"] for artifact in artifacts if artifact["artifact_type"] in {"code", "notebook"}]
    doc_ids = [artifact["id"] for artifact in artifacts if artifact["artifact_type"] in {"documentation", "report"}]
    all_ids = [artifact["id"] for artifact in artifacts]
    ml_ids = [
        artifact["id"]
        for artifact in artifacts
        if any(tag in artifact.get("tags", []) for tag in ["code", "notebook", "report", "documentation"])
    ]
    assignments = {
        "code_review_agent": [*assignment_ids, *(code_ids or all_ids[:6])],
        "documentation_agent": [*assignment_ids, *(doc_ids or all_ids[:6])],
        "plagiarism_agent": [*assignment_ids, *all_ids[:8]],
        "ml_evaluation_agent": [*assignment_ids, *ml_ids[:8]],
    }
    if configured_agents is None:
        return assignments
    return {
        agent_name: assignments.get(agent_name, [])
        for agent_name in configured_agents
    }


def _serialize_artifact_excerpt(
    artifact: dict[str, Any],
    *,
    excerpt_chars: int,
) -> dict[str, Any]:
    return {
        "id": artifact["id"],
        "name": artifact["name"],
        "path": artifact["path"],
        "artifact_type": artifact["artifact_type"],
        "tags": artifact.get("tags", []),
        "text_excerpt": artifact.get("text", "")[:excerpt_chars],
    }


def _build_assigned_evidence_packets(
    evidence_bundle: dict[str, Any],
    assigned_artifacts: dict[str, list[str]],
) -> dict[str, list[dict[str, Any]]]:
    artifact_index = {
        artifact["id"]: artifact
        for artifact in evidence_bundle.get("artifacts", [])
    }
    limits = {
        "code_review_agent": (7, 1200),
        "documentation_agent": (6, 1000),
        "plagiarism_agent": (8, 700),
        "ml_evaluation_agent": (7, 1000),
    }

    packets: dict[str, list[dict[str, Any]]] = {}
    for agent_name, artifact_ids in assigned_artifacts.items():
        max_items, excerpt_chars = limits.get(agent_name, (4, 800))
        ordered_ids = sorted(
            dict.fromkeys(artifact_ids),
            key=lambda artifact_id: 0
            if artifact_id in artifact_index
            and (
                artifact_index[artifact_id].get("artifact_type") == "assignment"
                or "assignment" in artifact_index[artifact_id].get("tags", [])
            )
            else 1,
        )
        packets[agent_name] = [
            _serialize_artifact_excerpt(artifact_index[artifact_id], excerpt_chars=excerpt_chars)
            for artifact_id in ordered_ids[:max_items]
            if artifact_id in artifact_index
        ]
    return packets


def _get_assigned_type_set(
    evidence_bundle: dict[str, Any],
    assigned_artifacts: dict[str, list[str]],
    agent_name: str,
) -> set[str]:
    artifact_index = {
        artifact["id"]: artifact
        for artifact in evidence_bundle.get("artifacts", [])
    }
    return {
        artifact_index[artifact_id]["artifact_type"]
        for artifact_id in assigned_artifacts.get(agent_name, [])
        if artifact_id in artifact_index
    }


def _should_run_agent(
    agent_name: str,
    evidence_bundle: dict[str, Any],
    assigned_artifacts: dict[str, list[str]],
) -> tuple[bool, str | None]:
    assigned_ids = assigned_artifacts.get(agent_name, [])
    if not assigned_ids:
        return False, "No relevant artifacts were assigned."

    assigned_types = _get_assigned_type_set(evidence_bundle, assigned_artifacts, agent_name)

    if agent_name == "code_review_agent":
        if not assigned_types.intersection({"code", "notebook"}):
            return False, "No code or notebook artifacts were extracted for code review."
        return True, None

    if agent_name == "documentation_agent":
        if not assigned_types.intersection({"documentation", "report"}):
            return False, "No documentation or report artifacts were extracted."
        return True, None

    if agent_name == "ml_evaluation_agent":
        ml_signals = evidence_bundle.get("summary", {}).get("ml_signals", []) or []
        if not ml_signals:
            return False, "ML evaluation was skipped because the submission does not appear to be ML-related."
        if not assigned_types.intersection({"code", "notebook", "documentation", "report"}):
            return False, "No ML-relevant artifacts were extracted."
        return True, None

    if agent_name == "plagiarism_agent":
        if not assigned_types:
            return False, "No readable artifacts were extracted for originality review."
        return True, None

    return True, None


def _build_skipped_output(agent_name: str, reason: str) -> dict[str, Any]:
    return {
        "agent": agent_name,
        "summary": reason,
        "score": None,
        "confidence": "low",
        "criteria_scores": [],
        "strengths": [],
        "weaknesses": [],
        "suggestions": [],
        "evidence_used": [],
        "tool_usage": [],
        "validated_read_artifact_ids": [],
        "validated_assigned_artifact_ids": [],
        "skipped": True,
        "skip_reason": reason,
    }


def _validate_required_assignments(
    evidence_bundle: dict[str, Any],
    assigned_artifacts: dict[str, list[str]],
    configured_agents: list[str],
) -> None:
    if "code_review_agent" in configured_agents:
        code_types = _get_assigned_type_set(evidence_bundle, assigned_artifacts, "code_review_agent")
        if not code_types.intersection({"code", "notebook"}):
            raise ValueError("Code review evaluation requires at least one extracted code or notebook artifact.")
    if "plagiarism_agent" in configured_agents:
        plagiarism_types = _get_assigned_type_set(evidence_bundle, assigned_artifacts, "plagiarism_agent")
        if not plagiarism_types:
            raise ValueError("Originality evaluation requires at least one extracted project artifact.")


def _resolve_assignments(
    repository_result: dict[str, Any],
    evidence_bundle: dict[str, Any],
    configured_agents: list[str],
) -> dict[str, list[str]]:
    valid_ids = {artifact["id"] for artifact in evidence_bundle.get("artifacts", [])}
    defaults = _default_assignments(evidence_bundle, configured_agents)
    artifact_focus = repository_result.get("artifact_focus", {}) or {}
    assignment_ids = _assignment_artifact_ids(evidence_bundle)

    resolved: dict[str, list[str]] = {}
    for agent_name in configured_agents:
        fallback_ids = defaults.get(agent_name, [])
        requested = artifact_focus.get(agent_name, []) or []
        filtered = [artifact_id for artifact_id in requested if artifact_id in valid_ids]
        resolved[agent_name] = list(dict.fromkeys([*assignment_ids, *(filtered or fallback_ids)]))
    return resolved


def _resolve_effective_criteria(
    repository_result: dict[str, Any],
    admin_criteria_by_agent: dict[str, list[dict[str, Any]]],
) -> dict[str, list[dict[str, Any]]]:
    artifact_focus = repository_result.get("artifact_focus", {}) or {}
    analyzer_selected_agents = [
        agent_name
        for agent_name in SPECIALIST_AGENT_ORDER
        if artifact_focus.get(agent_name)
    ]
    selected_agents = analyzer_selected_agents or [
        agent_name
        for agent_name in SPECIALIST_AGENT_ORDER
        if admin_criteria_by_agent.get(agent_name)
    ]

    resolved: dict[str, list[dict[str, Any]]] = {}
    for agent_name in selected_agents:
        if admin_criteria_by_agent.get(agent_name):
            resolved[agent_name] = admin_criteria_by_agent[agent_name]

    return {
        agent_name: criteria
        for agent_name, criteria in resolved.items()
        if criteria
    }


def _build_artifact_inventory(evidence_bundle: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": artifact["id"],
            "name": artifact["name"],
            "path": artifact["path"],
            "artifact_type": artifact["artifact_type"],
            "tags": artifact.get("tags", []),
            "text_excerpt": artifact.get("text", "")[:900],
        }
        for artifact in evidence_bundle.get("artifacts", [])
    ]


def _build_analyzer_prompt(
    evidence_bundle: dict[str, Any],
    criteria_by_agent: dict[str, list[dict[str, Any]]],
) -> str:
    rubric_payload = {
        agent_name: _criteria_payload(criteria_by_agent.get(agent_name, []))
        for agent_name in SPECIALIST_AGENT_ORDER
        if criteria_by_agent.get(agent_name)
    }
    return f"""
Analyze this submission before specialist evaluation.

Use the category, admin rubric if present, and extracted file contents to decide:
- which specialist agents are relevant
- what each selected specialist should evaluate
- which artifact IDs each selected specialist should review

Admin rubric is the required scoring source. Use it to decide which specialist agents are relevant.
If assignment/reference/task/question artifacts are present, they are the expected requirements. Assign them to relevant specialists and make requirement-match a major part of evaluation.
Only assign artifact IDs that exist in the artifact inventory.
Do not include a specialist agent whose role does not fit the category and submitted files.
Only include ml_evaluation_agent when the project is clearly ML/data-science related, not just because words like "model" appear in generic application code.
Use the artifact inventory and extracted content excerpts below before answering.

Submission and category:
{json.dumps({
    "submission": evidence_bundle.get("submission", {}),
    "tech_stack": evidence_bundle.get("tech_stack", {}),
    "summary": evidence_bundle.get("summary", {}),
}, indent=2)}

Admin rubric by agent, if configured:
{json.dumps(rubric_payload, indent=2)}

Artifact inventory with extracted content excerpts:
{json.dumps(_build_artifact_inventory(evidence_bundle), indent=2)}

Return only valid JSON:
{{
  "agent": "repository_analyzer_agent",
  "submission_overview": "",
  "available_sources": [],
  "artifact_focus": {{
    "code_review_agent": [],
    "documentation_agent": [],
    "plagiarism_agent": [],
    "ml_evaluation_agent": []
  }},
  "gaps": []
}}
""".strip()


def _build_assignment_match_prompt(evidence_bundle: dict[str, Any]) -> str:
    artifacts = evidence_bundle.get("artifacts", [])
    assignment_ids = set(_assignment_artifact_ids(evidence_bundle))
    assignment_artifacts = [
        _serialize_artifact_excerpt(artifact, excerpt_chars=1600)
        for artifact in artifacts
        if artifact["id"] in assignment_ids
    ]
    submission_artifacts = [
        _serialize_artifact_excerpt(artifact, excerpt_chars=1600)
        for artifact in artifacts
        if artifact["id"] not in assignment_ids
    ][:8]

    return f"""
Before normal evaluation, compare the admin reference/task/question files with the student's submitted files.

Decision rule:
- matches_assignment must be true only when the student submission clearly attempts the same task/questions/project statement.
- matches_assignment must be false when the student submitted files for a different assignment/category/task, even if the code is otherwise valid.
- If matches_assignment is false, normal evaluation will stop and the student will be told to submit the right files.

Category and submission:
{json.dumps({
    "submission": evidence_bundle.get("submission", {}),
    "tech_stack": evidence_bundle.get("tech_stack", {}),
}, indent=2)}

Admin reference/task/question files:
{json.dumps(assignment_artifacts, indent=2)}

Student submitted files:
{json.dumps(submission_artifacts, indent=2)}

Return only valid JSON:
{{
  "matches_assignment": true,
  "confidence": "medium",
  "required_task_summary": "",
  "submitted_work_summary": "",
  "reason": "",
  "evidence_artifact_ids": []
}}
""".strip()


async def _run_assignment_match_gate(
    analyzer_agent: Any,
    evidence_bundle: dict[str, Any],
) -> dict[str, Any]:
    if not _has_assignment_artifacts(evidence_bundle):
        return {"matches_assignment": True, "confidence": "high", "reason": "No admin reference files were provided."}
    result = await run_single_agent(analyzer_agent, _build_assignment_match_prompt(evidence_bundle))
    return {
        "matches_assignment": bool(result.get("matches_assignment", False)),
        "confidence": result.get("confidence") or "medium",
        "required_task_summary": result.get("required_task_summary") or "",
        "submitted_work_summary": result.get("submitted_work_summary") or "",
        "reason": result.get("reason") or "The submitted files do not match the admin-provided task.",
        "evidence_artifact_ids": result.get("evidence_artifact_ids") or [],
    }


def _build_assignment_mismatch_result(
    evidence_bundle: dict[str, Any],
    criteria_by_agent: dict[str, list[dict[str, Any]]],
    match_result: dict[str, Any],
) -> dict[str, Any]:
    assignment_ids = _assignment_artifact_ids(evidence_bundle)
    submission_ids = [
        artifact["id"]
        for artifact in evidence_bundle.get("artifacts", [])
        if artifact["id"] not in set(assignment_ids)
    ][:3]
    evidence_ids = list(dict.fromkeys([*assignment_ids, *submission_ids]))
    criteria = criteria_by_agent.get("code_review_agent", [])
    assignment_criterion = next(
        (criterion for criterion in criteria if criterion.get("id") == ASSIGNMENT_MATCH_CRITERION_ID),
        {
            "id": ASSIGNMENT_MATCH_CRITERION_ID,
            "name": "Assignment requirement match",
            "max_score": 10,
        },
    )
    reason = (
        f"{match_result.get('reason') or 'The submitted files do not match the admin-provided task.'} "
        "Submit the right files for this category and run evaluation again."
    )
    code_output = {
        "agent": "code_review_agent",
        "summary": "Evaluation stopped because the submitted files do not match the admin-provided task for this category.",
        "score": 0,
        "confidence": match_result.get("confidence") or "medium",
        "criteria_scores": [
            {
                "criterion_id": assignment_criterion["id"],
                "criterion_name": assignment_criterion["name"],
                "score": 0,
                "max_score": assignment_criterion.get("max_score", 10),
                "reason": reason,
                "evidence_artifact_ids": evidence_ids,
            }
        ],
        "strengths": [],
        "weaknesses": [
            "The submitted files do not match the task or questions provided by the admin for this category.",
        ],
        "suggestions": [
            "Submit the correct files for this category, then run evaluation again.",
        ],
        "evidence_used": [
            {
                "artifact_id": artifact_id,
                "reason": "Used to compare the admin task with the student submission.",
            }
            for artifact_id in evidence_ids
        ],
        "tool_usage": [],
        "validated_read_artifact_ids": [],
        "validated_assigned_artifact_ids": evidence_ids,
    }
    feedback_result = {
        "overall_confidence": match_result.get("confidence") or "medium",
        "strengths": [],
        "weaknesses": [
            "The uploaded answer does not match the assignment/task given for this category.",
        ],
        "suggestions": [
            "Submit the right files for this particular category and run evaluation again.",
        ],
        "final_feedback": (
            "Evaluation was stopped because the submitted files do not match the assignment or task provided by the admin "
            "for this category. Please submit the right files for this particular category and run evaluation again."
        ),
        "feedback_highlights": [
            "Evaluation was stopped because the submitted files do not match the assignment or task provided by the admin for this category."
        ],
    }
    repository_result = {
        "agent": "repository_analyzer_agent",
        "submission_overview": "Assignment-match gate stopped normal evaluation.",
        "available_sources": sorted({artifact.get("source", "unknown") for artifact in evidence_bundle.get("artifacts", [])}),
        "artifact_focus": {"code_review_agent": evidence_ids},
        "gaps": [reason],
        "assignment_match": match_result,
    }
    return {
        "repository_result": repository_result,
        "criteria_by_agent": {"code_review_agent": criteria},
        "specialist_outputs": [code_output],
        "feedback_result": feedback_result,
        "raw_messages": [
            {"source": "repository_analyzer_agent", "content": repository_result},
            {"source": "code_review_agent", "content": code_output},
            {"source": "feedback_generator_agent", "content": feedback_result},
        ],
    }


async def _run_repository_analyzer(
    analyzer_agent: Any,
    evidence_bundle: dict[str, Any],
    criteria_by_agent: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    prompt = _build_analyzer_prompt(evidence_bundle, criteria_by_agent)
    try:
        result = await run_single_agent(analyzer_agent, prompt)
        if not isinstance(result.get("artifact_focus"), dict):
            raise ValueError("Analyzer response did not include artifact_focus.")
        result["agent"] = "repository_analyzer_agent"
        result["artifact_focus"] = result.get("artifact_focus", {})
        return result
    except Exception as exc:
        configured_agents = [
            agent_name
            for agent_name in SPECIALIST_AGENT_ORDER
            if criteria_by_agent.get(agent_name)
        ]
        return {
            "agent": "repository_analyzer_agent",
            "submission_overview": "Analyzer fallback assignments were generated from the configured category rubric.",
            "available_sources": sorted({artifact.get("source", "unknown") for artifact in evidence_bundle.get("artifacts", [])}),
            "artifact_focus": _default_assignments(evidence_bundle, configured_agents),
            "gaps": [f"Analyzer fallback used because assignment analysis failed: {exc}"],
        }


def _validate_specialist_output(
    agent_name: str,
    output: dict[str, Any],
    assigned_ids: list[str],
    access_log: dict[str, list[dict[str, Any]]],
    criteria_by_agent: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    logs = access_log.get(agent_name, [])
    read_ids = {
        entry.get("artifact_id")
        for entry in logs
        if entry.get("action") == "read_artifact" and entry.get("artifact_id")
    }

    invalid_reads = read_ids.difference(assigned_ids)
    if invalid_reads:
        raise ValueError(f"{agent_name} attempted to read artifacts outside its assignment: {sorted(invalid_reads)}")

    evidence_used = output.get("evidence_used", []) or []
    normalized_evidence_used = []
    cited_ids = set()
    for item in evidence_used:
        artifact_id = item.get("artifact_id")
        if artifact_id in assigned_ids:
            normalized_evidence_used.append(item)
            cited_ids.add(artifact_id)
    output["evidence_used"] = normalized_evidence_used

    if not cited_ids:
        raise ValueError(f"{agent_name} returned no cited evidence")

    if read_ids and not cited_ids.issubset(read_ids):
        raise ValueError(f"{agent_name} cited artifacts it did not read")

    valid_criteria_ids = {
        criterion["id"]
        for criterion in criteria_by_agent.get(agent_name, [])
    }
    for criterion_score in output.get("criteria_scores", []) or []:
        criterion_id = criterion_score.get("criterion_id")
        if criterion_id not in valid_criteria_ids:
            raise ValueError(f"{agent_name} scored an unassigned criterion: {criterion_id}")

        criterion_evidence = set(criterion_score.get("evidence_artifact_ids", []) or [])
        if not criterion_evidence and cited_ids:
            criterion_evidence = set(cited_ids)
        criterion_evidence = criterion_evidence.intersection(assigned_ids)
        criterion_score["evidence_artifact_ids"] = sorted(criterion_evidence)
        if not criterion_evidence:
            raise ValueError(f"{agent_name} scored criterion {criterion_id} without evidence_artifact_ids")
        if read_ids and not criterion_evidence.issubset(read_ids):
            raise ValueError(f"{agent_name} used unread artifacts for criterion {criterion_id}")

    output["validated_read_artifact_ids"] = sorted(read_ids)
    output["validated_assigned_artifact_ids"] = list(assigned_ids)
    existing_tool_usage = output.get("tool_usage", []) or []
    output["tool_usage"] = [*existing_tool_usage, *logs]
    return output


async def run_autogen_evaluation(
    evidence_bundle: dict[str, Any],
    criteria_by_agent: dict[str, list[dict[str, Any]]],
    plagiarism_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    criteria_by_agent = _augment_criteria_for_assignment_requirements(criteria_by_agent, evidence_bundle)
    analyzer_agents = build_agents(evidence_bundle, criteria_by_agent, access_log={})
    summary_payload = {
        "submission": evidence_bundle.get("submission", {}),
        "tech_stack": evidence_bundle.get("tech_stack", {}),
        "summary": evidence_bundle.get("summary", {}),
    }
    assignment_match = await _run_assignment_match_gate(
        analyzer_agents["repository_analyzer"],
        evidence_bundle,
    )
    if assignment_match.get("matches_assignment") is False:
        return _build_assignment_mismatch_result(
            evidence_bundle,
            criteria_by_agent,
            assignment_match,
        )

    repository_result = await _run_repository_analyzer(
        analyzer_agents["repository_analyzer"],
        evidence_bundle,
        criteria_by_agent,
    )
    effective_criteria_by_agent = _resolve_effective_criteria(
        repository_result,
        criteria_by_agent,
    )
    configured_agents = [
        agent_name
        for agent_name in SPECIALIST_AGENT_ORDER
        if effective_criteria_by_agent.get(agent_name)
    ]
    if not configured_agents:
        raise ValueError("The analyzer could not define an evaluation plan for this submission.")

    assigned_artifacts = _resolve_assignments(repository_result, evidence_bundle, configured_agents)
    repository_result["artifact_focus"] = assigned_artifacts
    _validate_required_assignments(evidence_bundle, assigned_artifacts, configured_agents)
    specialist_agents = build_agents(
        evidence_bundle,
        effective_criteria_by_agent,
        assigned_artifacts=assigned_artifacts,
        access_log={},
    )
    evidence_packets = _build_assigned_evidence_packets(evidence_bundle, assigned_artifacts)
    agent_status = {
        agent_name: _should_run_agent(agent_name, evidence_bundle, assigned_artifacts)
        for agent_name in configured_agents
    }

    specialist_prompts = {
        "code": f"""
Evaluate the submission as the code review specialist.
If assigned evidence includes admin reference/task/question files, first compare the student's code against those requirements. Clearly penalize unrelated or wrong-assignment answers in the Assignment requirement match criterion.

Submission snapshot:
{json.dumps(summary_payload, indent=2)}

Assigned evidence excerpts:
{json.dumps(evidence_packets.get('code_review_agent', []), indent=2)}

Assigned rubric:
{json.dumps(_criteria_payload(effective_criteria_by_agent.get('code_review_agent', [])), indent=2)}
""".strip(),
        "documentation": f"""
Evaluate the submission as the documentation specialist.
If assigned evidence includes admin reference/task/question files, check whether student documentation/report content corresponds to those requirements.

Submission snapshot:
{json.dumps(summary_payload, indent=2)}

Assigned evidence excerpts:
{json.dumps(evidence_packets.get('documentation_agent', []), indent=2)}

Assigned rubric:
{json.dumps(_criteria_payload(effective_criteria_by_agent.get('documentation_agent', [])), indent=2)}
""".strip(),
        "plagiarism": f"""
Evaluate the submission as the originality and plagiarism-risk specialist.

Submission snapshot:
{json.dumps(summary_payload, indent=2)}

Assigned evidence excerpts:
{json.dumps(evidence_packets.get('plagiarism_agent', []), indent=2)}

Assigned rubric:
{json.dumps(_criteria_payload(effective_criteria_by_agent.get('plagiarism_agent', [])), indent=2)}
""".strip(),
        "ml": f"""
Evaluate the submission as the ML specialist only if the evidence shows the project is ML-related.

Submission snapshot:
{json.dumps(summary_payload, indent=2)}

Assigned evidence excerpts:
{json.dumps(evidence_packets.get('ml_evaluation_agent', []), indent=2)}

Assigned rubric:
{json.dumps(_criteria_payload(effective_criteria_by_agent.get('ml_evaluation_agent', [])), indent=2)}
""".strip(),
    }

    code_output = None
    if "code_review_agent" in configured_agents and agent_status["code_review_agent"][0]:
        code_result = await run_single_agent(specialist_agents["code"], specialist_prompts["code"])
        code_output = _validate_specialist_output(
            "code_review_agent",
            code_result,
            assigned_artifacts["code_review_agent"],
            specialist_agents["access_log"],
            effective_criteria_by_agent,
        )
    elif "code_review_agent" in configured_agents:
        code_output = _build_skipped_output("code_review_agent", agent_status["code_review_agent"][1] or "Skipped.")

    documentation_output = None
    if "documentation_agent" in configured_agents and agent_status["documentation_agent"][0]:
        documentation_result = await run_single_agent(specialist_agents["documentation"], specialist_prompts["documentation"])
        documentation_output = _validate_specialist_output(
            "documentation_agent",
            documentation_result,
            assigned_artifacts["documentation_agent"],
            specialist_agents["access_log"],
            effective_criteria_by_agent,
        )
    elif "documentation_agent" in configured_agents:
        documentation_output = _build_skipped_output("documentation_agent", agent_status["documentation_agent"][1] or "Skipped.")

    plagiarism_output = None
    if "plagiarism_agent" in configured_agents and agent_status["plagiarism_agent"][0]:
        if plagiarism_context is not None:
            plagiarism_result = _build_plagiarism_output(
                effective_criteria_by_agent.get("plagiarism_agent", []),
                assigned_artifacts["plagiarism_agent"],
                plagiarism_context,
            )
            plagiarism_output = _validate_specialist_output(
                "plagiarism_agent",
                plagiarism_result,
                assigned_artifacts["plagiarism_agent"],
                specialist_agents["access_log"],
                effective_criteria_by_agent,
            )
        else:
            plagiarism_result = await run_single_agent(specialist_agents["plagiarism"], specialist_prompts["plagiarism"])
            plagiarism_output = _validate_specialist_output(
                "plagiarism_agent",
                plagiarism_result,
                assigned_artifacts["plagiarism_agent"],
                specialist_agents["access_log"],
                effective_criteria_by_agent,
            )
    elif "plagiarism_agent" in configured_agents:
        plagiarism_output = _build_skipped_output("plagiarism_agent", agent_status["plagiarism_agent"][1] or "Skipped.")

    ml_output = None
    if "ml_evaluation_agent" in configured_agents and agent_status["ml_evaluation_agent"][0]:
        ml_result = await run_single_agent(specialist_agents["ml"], specialist_prompts["ml"])
        ml_output = _validate_specialist_output(
            "ml_evaluation_agent",
            ml_result,
            assigned_artifacts["ml_evaluation_agent"],
            specialist_agents["access_log"],
            effective_criteria_by_agent,
        )
    elif "ml_evaluation_agent" in configured_agents:
        ml_output = _build_skipped_output("ml_evaluation_agent", agent_status["ml_evaluation_agent"][1] or "Skipped.")

    specialist_outputs = [
        output
        for output in [code_output, documentation_output, plagiarism_output, ml_output]
        if output is not None
    ]

    feedback_sections = []
    labels_by_agent = {
        "code_review_agent": "Code review output",
        "documentation_agent": "Documentation output",
        "plagiarism_agent": "Plagiarism/originality output",
        "ml_evaluation_agent": "ML evaluation output",
    }
    for output in specialist_outputs:
        agent_name = output.get("agent")
        feedback_sections.append(
            f"{labels_by_agent.get(agent_name, agent_name)}:\n{json.dumps(output, indent=2)}"
        )

    feedback_prompt = f"""
Create the final feedback report for the student.
The final report must be student-facing and should not mention internal agents, tool calls, or backend evaluation steps.
If admin reference/task/question files were used and the submission does not answer them, state that clearly in the final feedback, weaknesses, and suggestions.
If plagiarism/originality output says the submission was flagged or is a risk, state that reason clearly in the final feedback.
Return feedback_highlights as an array of exact text spans from final_feedback that the UI should highlight in red. Use it only for critical concerns such as originality/plagiarism flags, assignment mismatch, or evaluation-blocking issues. Do not include generic improvement advice.
Do not use markdown formatting such as **bold** in final_feedback. Use plain text only.
Align the report with this structure:
- overall score summary
- strengths
- weaknesses
- suggestions for improvement
- concise final feedback paragraph

Submission snapshot:
{json.dumps(summary_payload, indent=2)}

Configured specialist outputs:
{chr(10).join(feedback_sections)}
""".strip()
    feedback_result = await run_single_agent(specialist_agents["feedback"], feedback_prompt)

    raw_messages = [
        {
            "source": "repository_analyzer_agent",
            "content": repository_result,
            "tool_usage": analyzer_agents["access_log"].get("repository_analyzer_agent", []),
        },
    ]
    for output in specialist_outputs:
        agent_name = output.get("agent")
        raw_messages.append(
            {
                "source": agent_name,
                "content": output,
                "tool_usage": specialist_agents["access_log"].get(agent_name, []),
            }
        )
    raw_messages.append({"source": "feedback_generator_agent", "content": feedback_result})

    return {
        "repository_result": repository_result,
        "criteria_by_agent": effective_criteria_by_agent,
        "specialist_outputs": specialist_outputs,
        "feedback_result": feedback_result,
        "raw_messages": raw_messages,
    }

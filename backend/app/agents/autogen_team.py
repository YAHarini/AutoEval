from collections.abc import Callable
from typing import Any

from autogen_agentchat.agents import AssistantAgent

from app.agents.autogen_client import get_model_client, model_supports_function_calling


AGENT_KEY_TO_NAME = {
    "repository_analyzer": "repository_analyzer_agent",
    "code": "code_review_agent",
    "documentation": "documentation_agent",
    "plagiarism": "plagiarism_agent",
    "ml": "ml_evaluation_agent",
    "feedback": "feedback_generator_agent",
}

ARTIFACT_PREVIEW_CHARS = 240


def build_agents(
    evidence_bundle: dict[str, Any],
    rubric_by_agent: dict[str, list[dict[str, Any]]],
    assigned_artifacts: dict[str, list[str]] | None = None,
    access_log: dict[str, list[dict[str, Any]]] | None = None,
):
    model_client = get_model_client()
    tools_enabled = model_supports_function_calling()
    artifacts = evidence_bundle.get("artifacts", [])
    artifact_index = {artifact["id"]: artifact for artifact in artifacts}
    access_log = access_log if access_log is not None else {}

    def make_tools(agent_name: str) -> list[Callable[..., Any]]:
        allowed_ids = set(assigned_artifacts.get(agent_name, artifact_index.keys())) if assigned_artifacts else set(artifact_index.keys())

        def _log(action: str, payload: dict[str, Any]) -> None:
            access_log.setdefault(agent_name, []).append({"action": action, **payload})

        def get_submission_summary() -> dict[str, Any]:
            _log("get_submission_summary", {})
            return {
                "submission": evidence_bundle.get("submission", {}),
                "tech_stack": evidence_bundle.get("tech_stack", {}),
                "summary": evidence_bundle.get("summary", {}),
                "source_details": evidence_bundle.get("source_details", {}),
            }

        def get_assigned_artifacts(limit: int = 20) -> list[dict[str, Any]]:
            _log("get_assigned_artifacts", {"limit": limit})
            return [
                {
                    "id": artifact["id"],
                    "name": artifact["name"],
                    "path": artifact["path"],
                    "artifact_type": artifact["artifact_type"],
                    "tags": artifact.get("tags", []),
                    "preview": artifact.get("text", "")[:ARTIFACT_PREVIEW_CHARS],
                }
                for artifact_id, artifact in list(artifact_index.items())[:limit]
                if artifact_id in allowed_ids
            ]

        def list_artifacts(
            artifact_type: str | None = None,
            tag: str | None = None,
            limit: int = 12,
        ) -> list[dict[str, Any]]:
            filtered = [artifact for artifact in artifacts if artifact["id"] in allowed_ids]
            if artifact_type:
                filtered = [artifact for artifact in filtered if artifact["artifact_type"] == artifact_type]
            if tag:
                filtered = [artifact for artifact in filtered if tag in artifact.get("tags", [])]
            _log("list_artifacts", {"artifact_type": artifact_type, "tag": tag, "limit": limit})
            return [
                {
                    "id": artifact["id"],
                    "name": artifact["name"],
                    "path": artifact["path"],
                    "artifact_type": artifact["artifact_type"],
                    "tags": artifact.get("tags", []),
                    "preview": artifact.get("text", "")[:ARTIFACT_PREVIEW_CHARS],
                }
                for artifact in filtered[:limit]
            ]

        def read_artifact(artifact_id: str) -> dict[str, Any]:
            if artifact_id not in allowed_ids:
                _log("read_artifact_denied", {"artifact_id": artifact_id})
                return {"error": "Artifact not assigned to this agent"}

            artifact = artifact_index.get(artifact_id)
            if not artifact:
                _log("read_artifact_missing", {"artifact_id": artifact_id})
                return {"error": "Artifact not found"}

            _log(
                "read_artifact",
                {
                    "artifact_id": artifact_id,
                    "path": artifact.get("path"),
                    "artifact_type": artifact.get("artifact_type"),
                },
            )
            return dict(artifact)

        def search_artifacts(query: str, limit: int = 5) -> list[dict[str, Any]]:
            query_lower = query.lower().strip()
            _log("search_artifacts", {"query": query, "limit": limit})
            if not query_lower:
                return []

            matches = []
            for artifact in artifacts:
                if artifact["id"] not in allowed_ids:
                    continue
                haystack = " ".join(
                    [
                        artifact.get("name", ""),
                        artifact.get("path", ""),
                        artifact.get("artifact_type", ""),
                        artifact.get("text", ""),
                    ]
                ).lower()
                if query_lower in haystack:
                    matches.append(
                        {
                            "id": artifact["id"],
                            "name": artifact["name"],
                            "path": artifact["path"],
                            "artifact_type": artifact["artifact_type"],
                            "preview": artifact.get("text", "")[:ARTIFACT_PREVIEW_CHARS],
                        }
                    )
                if len(matches) >= limit:
                    break
            return matches

        def get_agent_rubric() -> list[dict[str, Any]]:
            _log("get_agent_rubric", {})
            return rubric_by_agent.get(agent_name, [])

        return [
            get_submission_summary,
            get_assigned_artifacts,
            list_artifacts,
            read_artifact,
            search_artifacts,
            get_agent_rubric,
        ]

    def agent_kwargs(agent_name: str) -> dict[str, Any]:
        return {"tools": make_tools(agent_name)} if tools_enabled else {}

    def get_allowed_artifacts(agent_name: str) -> list[dict[str, Any]]:
        allowed_ids = set(assigned_artifacts.get(agent_name, artifact_index.keys())) if assigned_artifacts else set(artifact_index.keys())
        access_log.setdefault(agent_name, []).append(
            {
                "action": "provided_artifacts_in_prompt",
                "artifact_ids": sorted(allowed_ids),
            }
        )
        return [
            artifact
            for artifact_id, artifact in artifact_index.items()
            if artifact_id in allowed_ids
        ]

    repository_analyzer_agent = AssistantAgent(
        name="repository_analyzer_agent",
        model_client=model_client,
        **agent_kwargs("repository_analyzer_agent"),
        system_message="""
You are the Repository Analyzer Agent.

You must inspect the submission evidence provided in the prompt and prepare file assignments for specialist agents.
If tools are available, use them only when they help you inspect the submission more accurately.

Rules:
- Read the provided artifact excerpts/content, not just names.
- If assignment/task/question artifacts are present, assign them to every relevant specialist so submissions are judged against the admin-provided requirements.
- Tool use is optional, not mandatory.
- Assign concrete artifact IDs to each specialist.
- Do not score the project.
- Return only valid JSON.

Return this shape:
{
  "agent": "repository_analyzer_agent",
  "submission_overview": "",
  "available_sources": [],
  "artifact_focus": {
    "code_review_agent": [],
    "documentation_agent": [],
    "plagiarism_agent": [],
    "ml_evaluation_agent": []
  },
  "gaps": []
}
""".strip(),
    )

    specialist_template = """
You are the {agent_label}.

Evaluate only the assigned evidence provided in the prompt.
If tools are available, use them only when they help verify assigned evidence.
Do not score based only on file names or a high-level summary.
If assignment/task/question artifacts are assigned, treat them as the expected requirements and evaluate whether the student submission answers or implements them, alongside the rubric.
Every scored criterion must be supported by cited evidence from the assigned artifact IDs shown in the prompt.
Return strictly one JSON object and nothing else.

Return only valid JSON:
{{
  "agent": "{agent_name}",
  "summary": "",
  "score": 0,
  "confidence": "low",
  "criteria_scores": [
    {{
      "criterion_id": 0,
      "criterion_name": "",
      "score": 0,
      "max_score": 10,
      "reason": "",
      "evidence_artifact_ids": []
    }}
  ],
  "strengths": [],
  "weaknesses": [],
  "suggestions": [],
  "evidence_used": [
    {{
      "artifact_id": "",
      "reason": ""
    }}
  ]
}}
""".strip()

    code_agent = AssistantAgent(
        name="code_review_agent",
        model_client=model_client,
        **agent_kwargs("code_review_agent"),
        system_message=specialist_template.format(
            agent_label="Code Review Agent",
            agent_name="code_review_agent",
        ),
    )

    documentation_agent = AssistantAgent(
        name="documentation_agent",
        model_client=model_client,
        **agent_kwargs("documentation_agent"),
        system_message=specialist_template.format(
            agent_label="Documentation Agent",
            agent_name="documentation_agent",
        ),
    )

    plagiarism_agent = AssistantAgent(
        name="plagiarism_agent",
        model_client=model_client,
        **agent_kwargs("plagiarism_agent"),
        system_message=specialist_template.format(
            agent_label="Plagiarism Detection Agent",
            agent_name="plagiarism_agent",
        )
        + "\nNever state plagiarism as a confirmed fact without explicit evidence. Phrase conclusions as originality risk when evidence is limited.",
    )

    ml_agent = AssistantAgent(
        name="ml_evaluation_agent",
        model_client=model_client,
        **agent_kwargs("ml_evaluation_agent"),
        system_message=specialist_template.format(
            agent_label="ML Evaluation Agent",
            agent_name="ml_evaluation_agent",
        )
        + "\nIf the project is not clearly ML-related, explain that the rubric had limited applicability.",
    )

    feedback_agent = AssistantAgent(
        name="feedback_generator_agent",
        model_client=model_client,
        system_message="""
You are the Feedback Generator Agent.

Your job is to synthesize the validated specialist outputs into one final student-facing report.
Do not invent evidence. Use only the specialist outputs and analyzer summary provided.
Write only what the student or reviewer needs to see in the final report.
Do not mention internal agents, tool calls, orchestration, backend processing, or evaluation pipeline mechanics.
Focus on:
- overall performance summary
- clear strengths
- clear weaknesses or gaps
- practical suggestions for improvement
- concise student-facing language grounded in the extracted evidence
If some evaluation areas were skipped because they were not applicable, simply omit them from the narrative unless the omission materially affects the result.
If the submission is flagged for originality, plagiarism risk, assignment mismatch, or another critical concern, include the exact student-facing reason in feedback_highlights. The highlighted text must also appear verbatim inside final_feedback so the UI can emphasize it.
Do not use markdown formatting such as **bold** in final_feedback. Use plain text, and use feedback_highlights for UI emphasis.

Return only valid JSON:
{
  "overall_confidence": "medium",
  "strengths": [],
  "weaknesses": [],
  "suggestions": [],
  "feedback_highlights": [],
  "final_feedback": ""
}
""".strip(),
    )

    return {
        "repository_analyzer": repository_analyzer_agent,
        "code": code_agent,
        "documentation": documentation_agent,
        "plagiarism": plagiarism_agent,
        "ml": ml_agent,
        "feedback": feedback_agent,
        "access_log": access_log,
        "get_allowed_artifacts": get_allowed_artifacts,
        "tools_enabled": tools_enabled,
    }

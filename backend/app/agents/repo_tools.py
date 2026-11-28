from typing import Any, Dict, List

from app.services.github_service import analyze_github_repo
from app.services.repo_evidence_service import build_repo_evidence


def fetch_repository_bundle(github_url: str) -> Dict[str, Any]:
    """
    Tool: Fetch GitHub repo and build structured evidence.
    This is NOT evaluation logic. It only gathers and organizes evidence.
    """
    github_result = analyze_github_repo(github_url)
    if not github_result.get("success"):
        return {
            "success": False,
            "error": github_result.get("error", "Failed to analyze GitHub repository."),
        }

    repo_evidence = build_repo_evidence(github_result)
    return repo_evidence


def route_files_for_agents(repo_bundle: Dict[str, Any]) -> Dict[str, Any]:
    """
    Tool: Route evidence to the appropriate evaluation agents.
    No scoring here — only distribution.
    """
    if not repo_bundle.get("success"):
        return {
            "success": False,
            "error": repo_bundle.get("error", "Repository bundle not available."),
        }

    important_files = repo_bundle.get("important_files", {})
    code_files = repo_bundle.get("code_files", [])
    documentation_files = repo_bundle.get("documentation_files", [])
    ml_indicators = repo_bundle.get("ml_indicators", [])

    # Choose likely code-review files
    code_review_files = {}
    for path, content in important_files.items():
        lower = path.lower()
        if lower.endswith((".py", ".ipynb", ".js", ".ts", ".java", ".cpp", ".c", ".cs", ".go", ".rs")):
            code_review_files[path] = content

    # Choose likely documentation files
    documentation_inputs = {
        "readme": repo_bundle.get("readme"),
        "documentation_files": documentation_files,
    }

    # Choose likely ML-specific files
    ml_review_files = {}
    for path, content in important_files.items():
        lower = path.lower()
        if any(term in lower for term in ["model", "train", "dataset", "predict", "inference", "requirements", "pyproject"]):
            ml_review_files[path] = content

    # Plagiarism agent gets limited content + metadata
    plagiarism_inputs = {
        "repo_name": repo_bundle.get("repo_name"),
        "full_name": repo_bundle.get("full_name"),
        "readme": repo_bundle.get("readme"),
        "sample_files": {k: v for i, (k, v) in enumerate(code_review_files.items()) if i < 3},
    }

    return {
        "success": True,
        "repository_summary": {
            "repo_name": repo_bundle.get("repo_name"),
            "full_name": repo_bundle.get("full_name"),
            "description": repo_bundle.get("description"),
            "primary_language": repo_bundle.get("primary_language"),
            "file_count": repo_bundle.get("file_count"),
            "code_file_count": repo_bundle.get("code_file_count"),
            "documentation_file_count": repo_bundle.get("documentation_file_count"),
            "ml_indicators": ml_indicators,
        },
        "code_agent_input": {
            "code_files": code_files[:30],
            "important_code_files": code_review_files,
        },
        "documentation_agent_input": documentation_inputs,
        "ml_agent_input": {
            "ml_indicators": ml_indicators,
            "ml_files": ml_review_files,
            "readme": repo_bundle.get("readme"),
        },
        "plagiarism_agent_input": plagiarism_inputs,
    }
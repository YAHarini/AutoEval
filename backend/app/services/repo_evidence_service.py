from typing import Any, Dict, List


def get_file_extension(path: str) -> str:
    if "." not in path:
        return ""
    return path.lower().rsplit(".", 1)[-1]


def detect_code_files(file_list: List[str]) -> List[str]:
    code_extensions = {"py", "ipynb", "js", "ts", "java", "cpp", "c", "cs", "go", "rs"}
    return [path for path in file_list if get_file_extension(path) in code_extensions]


def detect_documentation_files(file_list: List[str]) -> List[str]:
    doc_names = {"readme.md", "readme.rst", "readme.txt", "contributing.md", "license", "license.txt"}
    docs = []

    for path in file_list:
        filename = path.split("/")[-1].lower()
        if filename in doc_names:
            docs.append(path)

    return docs


def detect_ml_indicators(file_list: List[str], important_files: Dict[str, str], readme: str | None) -> List[str]:
    indicators = []

    ml_keywords = [
        "sklearn", "tensorflow", "keras", "torch", "pytorch",
        "xgboost", "lightgbm", "dataset", "model", "training",
        "accuracy", "precision", "recall", "f1-score", "confusion matrix"
    ]

    search_text = ""

    if readme:
        search_text += readme.lower() + "\n"

    for _, content in important_files.items():
        search_text += content.lower() + "\n"

    for keyword in ml_keywords:
        if keyword in search_text:
            indicators.append(keyword)

    ml_paths = [
        path for path in file_list
        if any(term in path.lower() for term in ["model", "train", "dataset", "ml", "deep_learning", "machine_learning"])
    ]

    indicators.extend(ml_paths[:10])

    # remove duplicates while preserving order
    seen = set()
    unique_indicators = []
    for item in indicators:
        if item not in seen:
            seen.add(item)
            unique_indicators.append(item)

    return unique_indicators


def build_repo_evidence(github_analysis: Dict[str, Any]) -> Dict[str, Any]:
    if not github_analysis or not github_analysis.get("success"):
        return {
            "success": False,
            "error": github_analysis.get("error", "GitHub analysis not available") if github_analysis else "GitHub analysis not available",
        }

    repo_info = github_analysis.get("repo_info", {})
    file_list = github_analysis.get("file_list", [])
    readme = github_analysis.get("readme")
    important_files = github_analysis.get("important_files", {})

    code_files = detect_code_files(file_list)
    documentation_files = detect_documentation_files(file_list)
    ml_indicators = detect_ml_indicators(file_list, important_files, readme)

    evidence = {
        "success": True,
        "repo_name": repo_info.get("name"),
        "full_name": repo_info.get("full_name"),
        "description": repo_info.get("description"),
        "default_branch": repo_info.get("default_branch"),
        "primary_language": repo_info.get("language"),
        "repo_url": repo_info.get("html_url"),
        "file_count": len(file_list),
        "code_file_count": len(code_files),
        "documentation_file_count": len(documentation_files),
        "code_files": code_files[:50],
        "documentation_files": documentation_files[:20],
        "readme": readme[:5000] if readme else None,
        "important_files": important_files,
        "ml_indicators": ml_indicators[:20],
    }

    return evidence
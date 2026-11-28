import base64
import io
import os
import re
import zipfile
from typing import Any, Dict, List, Optional
from urllib.parse import quote, unquote, urlparse

import requests
from dotenv import load_dotenv

load_dotenv()

GITHUB_API_BASE = "https://api.github.com"
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_ARCHIVE_BASE = "https://github.com"
GITHUB_CODELOAD_BASE = "https://codeload.github.com"
MAX_SELECTED_FILES = 8
MAX_FILE_CONTENT_CHARS = 1500
MAX_CODE_FILES = 10
MAX_DOC_FILES = 4
MAX_CONFIG_FILES = 4

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".cpp", ".cs", ".go", ".rs",
    ".md", ".txt", ".rst", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env",
    ".html", ".css", ".scss", ".sql", ".ipynb", ".sh",
}
PRIORITY_FILENAMES = {
    "readme.md": 120,
    "readme.rst": 120,
    "readme.txt": 120,
    "requirements.txt": 110,
    "package.json": 110,
    "pyproject.toml": 110,
    "poetry.lock": 90,
    "setup.py": 90,
    "dockerfile": 80,
    "docker-compose.yml": 80,
    ".env.example": 75,
    "main.py": 95,
    "app.py": 95,
    "index.js": 90,
    "index.ts": 90,
    "train.py": 95,
    "model.py": 90,
}
HIGH_SIGNAL_DIRS = {
    "src": 30,
    "app": 28,
    "api": 24,
    "backend": 20,
    "frontend": 20,
    "server": 20,
    "client": 20,
    "models": 18,
    "services": 18,
    "routes": 18,
    "components": 18,
    "docs": 18,
    "notebooks": 18,
}
IGNORE_DIR_PARTS = {
    ".git", "node_modules", "dist", "build", ".next", "coverage", "__pycache__",
    "venv", ".venv", "vendor", "target", ".idea", ".vscode",
}


def get_github_headers() -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json"
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def get_github_web_headers() -> Dict[str, str]:
    headers = {
        "Accept": "text/html,application/xhtml+xml",
        "User-Agent": "AutoEval/1.0",
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def parse_github_url(github_url: str) -> Optional[Dict[str, str]]:
    """
    Extract owner and repo from a GitHub URL.
    Example:
    https://github.com/user/repo -> {"owner": "user", "repo": "repo"}
    """
    parsed = urlparse(github_url.strip())
    if parsed.netloc.lower() != "github.com":
        return None

    parts = [unquote(part) for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        return None

    owner = parts[0]
    repo = parts[1].replace(".git", "").strip("/")
    result = {"owner": owner, "repo": repo}

    if len(parts) >= 4 and parts[2] in {"tree", "blob"}:
        result["ref_type"] = parts[2]
        result["ref_spec"] = "/".join(parts[3:])

    return result


def get_repo_info(owner: str, repo: str) -> Dict[str, Any]:
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}"
    response = requests.get(url, headers=get_github_headers(), timeout=20)
    response.raise_for_status()
    data = response.json()

    return {
        "name": data.get("name"),
        "full_name": data.get("full_name"),
        "description": data.get("description"),
        "default_branch": data.get("default_branch"),
        "language": data.get("language"),
        "html_url": data.get("html_url"),
    }


def branch_exists(owner: str, repo: str, branch: str) -> bool:
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/branches/{quote(branch, safe='')}"
    response = requests.get(url, headers=get_github_headers(), timeout=20)
    return response.status_code == 200


def resolve_github_ref(
    owner: str,
    repo: str,
    default_branch: str,
    ref_spec: str | None,
) -> tuple[str, str]:
    if not ref_spec:
        return default_branch, ""

    parts = [part for part in ref_spec.split("/") if part]
    for split_index in range(len(parts), 0, -1):
        branch_candidate = "/".join(parts[:split_index])
        subpath_candidate = "/".join(parts[split_index:])
        if branch_exists(owner, repo, branch_candidate):
            return branch_candidate, subpath_candidate

    return default_branch, "/".join(parts)


def get_repo_tree(owner: str, repo: str, branch: str) -> List[str]:
    """
    Get recursive file tree for the repo.
    """
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"
    response = requests.get(url, headers=get_github_headers(), timeout=20)
    response.raise_for_status()
    data = response.json()

    tree = data.get("tree", [])
    return [item["path"] for item in tree if item.get("type") == "blob"]


def _is_candidate_text_file(path: str) -> bool:
    filename = path.split("/")[-1].lower()
    suffix = os.path.splitext(filename)[1].lower()
    return suffix in TEXT_EXTENSIONS or filename in PRIORITY_FILENAMES


def _should_ignore_path(path: str) -> bool:
    parts = [part.lower() for part in path.split("/")[:-1]]
    return any(part in IGNORE_DIR_PARTS for part in parts)


def _score_file_path(path: str) -> int:
    lowered = path.lower()
    filename = lowered.split("/")[-1]
    parts = lowered.split("/")
    suffix = os.path.splitext(filename)[1]

    score = PRIORITY_FILENAMES.get(filename, 0)

    if filename.startswith("readme"):
        score += 110
    if suffix in {".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".c", ".cpp", ".cs"}:
        score += 55
    elif suffix in {".md", ".txt", ".rst"}:
        score += 45
    elif suffix in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"}:
        score += 30
    elif suffix == ".ipynb":
        score += 40

    for part in parts[:-1]:
        score += HIGH_SIGNAL_DIRS.get(part, 0)

    depth = len(parts)
    score -= max(depth - 4, 0) * 4
    score -= len(filename) // 25

    if "test" in lowered or "spec" in lowered:
        score += 20
    if "example" in lowered or "sample" in lowered:
        score += 10
    if "generated" in lowered or "min." in lowered:
        score -= 25

    return score


def get_file_content(owner: str, repo: str, path: str, ref: str | None = None) -> Optional[str]:
    """
    Fetch a single file's content from GitHub.
    Returns decoded text if possible.
    """
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}"
    params = {"ref": ref} if ref else None
    response = requests.get(url, headers=get_github_headers(), params=params, timeout=20)

    if response.status_code != 200:
        return None

    data = response.json()

    if isinstance(data, list):
        return None

    content = data.get("content")
    encoding = data.get("encoding")

    if not content or encoding != "base64":
        return None

    try:
        decoded = base64.b64decode(content).decode("utf-8", errors="ignore")
        return decoded
    except Exception:
        return None


def _decode_archive_text(raw: bytes) -> str | None:
    try:
        return raw.decode("utf-8", errors="ignore")
    except Exception:
        return None


def _normalize_archive_member(member_name: str) -> str:
    parts = [part for part in member_name.split("/") if part]
    if len(parts) <= 1:
        return ""
    return "/".join(parts[1:])


def _ref_candidates_from_spec(ref_spec: str | None) -> list[str]:
    if not ref_spec:
        return []
    parts = [part for part in ref_spec.split("/") if part]
    candidates: list[str] = []
    for split_index in range(len(parts), 0, -1):
        branch_candidate = "/".join(parts[:split_index])
        if branch_candidate not in candidates:
            candidates.append(branch_candidate)
    return candidates


def _discover_branch_candidates_from_html(owner: str, repo: str) -> list[str]:
    repo_url = f"{GITHUB_ARCHIVE_BASE}/{owner}/{repo}"
    try:
        response = requests.get(repo_url, headers=get_github_web_headers(), timeout=20)
        response.raise_for_status()
    except Exception:
        return []

    html = response.text
    candidates: list[str] = []
    patterns = [
        r'/archive/refs/heads/([^"/?#]+)\.zip',
        r'"defaultBranch":"([^"]+)"',
        r'data-default-branch="([^"]+)"',
    ]
    for pattern in patterns:
        for match in re.findall(pattern, html, flags=re.IGNORECASE):
            branch = str(match).strip()
            if branch and branch not in candidates:
                candidates.append(branch)
    return candidates


def _download_archive_bytes(owner: str, repo: str, branch: str) -> bytes:
    archive_urls = [
        f"{GITHUB_ARCHIVE_BASE}/{owner}/{repo}/archive/refs/heads/{quote(branch, safe='')}.zip",
        f"{GITHUB_CODELOAD_BASE}/{owner}/{repo}/zip/refs/heads/{quote(branch, safe='')}",
    ]
    last_error: Exception | None = None
    for url in archive_urls:
        try:
            response = requests.get(url, headers=get_github_web_headers(), timeout=30, allow_redirects=True)
            response.raise_for_status()
            if response.content[:2] == b"PK":
                return response.content
            last_error = ValueError(f"Unexpected archive response from {url}")
        except Exception as exc:
            last_error = exc
    if last_error is not None:
        raise last_error
    raise ValueError("GitHub archive download failed")


def _analyze_github_archive(
    owner: str,
    repo: str,
    *,
    branch_candidates: list[str],
    normalized_subpath: str,
    api_error: str | None = None,
) -> dict[str, Any]:
    attempted_branches: list[str] = []
    last_error: str | None = None

    for branch in branch_candidates:
        if not branch or branch in attempted_branches:
            continue
        attempted_branches.append(branch)
        try:
            archive_bytes = _download_archive_bytes(owner, repo, branch)
            with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
                archive_name_by_path: dict[str, str] = {}
                for member in archive.infolist():
                    if member.is_dir():
                        continue
                    relative_path = _normalize_archive_member(member.filename)
                    if not relative_path:
                        continue
                    archive_name_by_path[relative_path] = member.filename

                file_list = list(archive_name_by_path.keys())
                if normalized_subpath:
                    file_list = [
                        path for path in file_list
                        if path == normalized_subpath or path.startswith(f"{normalized_subpath}/")
                    ]

                if not file_list:
                    continue

                readme_content = None
                readme_candidates = []
                if normalized_subpath:
                    readme_candidates.extend(
                        [f"{normalized_subpath}/{name}" for name in ["README.md", "Readme.md", "readme.md"]]
                    )
                readme_candidates.extend(["README.md", "Readme.md", "readme.md"])
                for readme_name in readme_candidates:
                    member_name = archive_name_by_path.get(readme_name)
                    if not member_name:
                        continue
                    raw = archive.read(member_name)
                    decoded = _decode_archive_text(raw)
                    if decoded:
                        readme_content = decoded
                        break

                important_files = find_important_files(file_list)
                important_file_contents: dict[str, str] = {}
                for path in important_files:
                    member_name = archive_name_by_path.get(path)
                    if not member_name:
                        continue
                    raw = archive.read(member_name)
                    decoded = _decode_archive_text(raw)
                    if decoded:
                        important_file_contents[path] = decoded[:MAX_FILE_CONTENT_CHARS]

                return {
                    "success": True,
                    "repo_info": {
                        "name": repo,
                        "full_name": f"{owner}/{repo}",
                        "description": None,
                        "default_branch": branch,
                        "language": None,
                        "html_url": f"{GITHUB_ARCHIVE_BASE}/{owner}/{repo}",
                    },
                    "resolved_branch": branch,
                    "resolved_subpath": normalized_subpath or None,
                    "file_count": len(file_list),
                    "file_list": file_list[:200],
                    "readme": readme_content,
                    "important_files": important_file_contents,
                    "selected_file_paths": important_files,
                    "source_method": "archive_fallback",
                    "api_warning": api_error,
                }
        except Exception as exc:
            last_error = str(exc)

    details = []
    if api_error:
        details.append(f"api={api_error}")
    if last_error:
        details.append(f"archive={last_error}")
    detail_text = " | ".join(details) if details else "GitHub repository fetch failed."
    return {
        "success": False,
        "error": f"GitHub fetch failed: {detail_text}",
        "attempted_branches": attempted_branches,
        "source_method": "archive_fallback",
    }


def find_important_files(file_list: List[str]) -> List[str]:
    """
    Rank repository files while preserving a balanced mix of code, docs, and config.
    """
    candidates: List[tuple[int, str]] = []
    seen = set()

    for path in file_list:
        lowered = path.lower()
        if lowered in seen:
            continue
        seen.add(lowered)

        if _should_ignore_path(path):
            continue
        if not _is_candidate_text_file(path):
            continue

        score = _score_file_path(path)
        if score <= 0:
            continue
        candidates.append((score, path))

    candidates.sort(key=lambda item: (-item[0], item[1]))
    selected: List[str] = []
    code_count = 0
    doc_count = 0
    config_count = 0

    for _, path in candidates:
        suffix = os.path.splitext(path.lower())[1]
        filename = path.lower().split("/")[-1]

        is_doc = filename.startswith("readme") or suffix in {".md", ".txt", ".rst"}
        is_code = suffix in {".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".c", ".cpp", ".cs", ".sql", ".ipynb", ".sh"}
        is_config = suffix in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"} or filename in {"requirements.txt", "dockerfile", "package.json", "pyproject.toml"}

        if is_doc and doc_count >= MAX_DOC_FILES:
            continue
        if is_code and code_count >= MAX_CODE_FILES:
            continue
        if is_config and config_count >= MAX_CONFIG_FILES:
            continue

        selected.append(path)
        if is_doc:
            doc_count += 1
        elif is_code:
            code_count += 1
        elif is_config:
            config_count += 1

        if len(selected) >= MAX_SELECTED_FILES:
            break

    return selected


def analyze_github_repo(github_url: str) -> Dict[str, Any]:
    """
    Main service function.
    Returns repo context for AutoEval agents.
    """
    parsed = parse_github_url(github_url)
    if not parsed:
        return {
            "success": False,
            "error": "Invalid GitHub URL",
        }

    owner = parsed["owner"]
    repo = parsed["repo"]

    api_error: str | None = None

    try:
        repo_info = get_repo_info(owner, repo)
        branch, subpath = resolve_github_ref(
            owner,
            repo,
            repo_info["default_branch"],
            parsed.get("ref_spec"),
        )

        file_list = get_repo_tree(owner, repo, branch)
        normalized_subpath = subpath.strip("/")
        if normalized_subpath:
            file_list = [
                path for path in file_list
                if path == normalized_subpath or path.startswith(f"{normalized_subpath}/")
            ]

        if not file_list:
            return {
                "success": False,
                "error": "No readable files were found at the requested GitHub repository path.",
            }

        readme_content = None
        readme_candidates = []
        if normalized_subpath:
            readme_candidates.extend(
                [f"{normalized_subpath}/{name}" for name in ["README.md", "Readme.md", "readme.md"]]
            )
        readme_candidates.extend(["README.md", "Readme.md", "readme.md"])

        for readme_name in readme_candidates:
            readme_content = get_file_content(owner, repo, readme_name, branch)
            if readme_content:
                break

        important_files = find_important_files(file_list)

        important_file_contents = {}
        for path in important_files:
            if path.lower().split("/")[-1] in {"readme.md", "readme.rst", "readme.txt"}:
                continue
            content = get_file_content(owner, repo, path, branch)
            if content:
                important_file_contents[path] = content[:MAX_FILE_CONTENT_CHARS]

        return {
            "success": True,
            "repo_info": repo_info,
            "resolved_branch": branch,
            "resolved_subpath": normalized_subpath or None,
            "file_count": len(file_list),
            "file_list": file_list[:200],  # limit returned list
            "readme": readme_content,
            "important_files": important_file_contents,
            "selected_file_paths": important_files,
        }

    except requests.HTTPError as e:
        api_error = f"GitHub API error: {str(e)}"
    except Exception as e:
        api_error = f"GitHub API request failed: {str(e)}"

    return {
        "success": False,
        "error": (
            "GitHub fetch failed on the server: "
            f"{api_error}. AutoEval could not complete repository analysis through the GitHub API."
        ),
        "source_method": "api_only",
    }

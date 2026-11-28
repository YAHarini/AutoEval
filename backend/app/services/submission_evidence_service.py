import json
import os
import re
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlparse, urlunparse

import requests

from app.services.github_service import analyze_github_repo
from app.models.category_assignment_file import CategoryAssignmentFile
from app.models.submission_file import SubmissionFile


MAX_ARTIFACT_CHARS = 4000
MAX_ARCHIVE_FILES = 40
MAX_DIRECTORY_FILES = 80
MAX_SHAREPOINT_CRAWL_PAGES = 6
MAX_SHAREPOINT_CRAWL_ARTIFACTS = 24
MAX_SHAREPOINT_CRAWL_DEPTH = 2
TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".cpp", ".cs", ".go", ".rs",
    ".md", ".txt", ".rst", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".csv",
    ".html", ".css", ".sql", ".ipynb",
}
CODE_EXTENSIONS = {".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".cpp", ".cs", ".go", ".rs", ".sql"}
DOC_EXTENSIONS = {".md", ".txt", ".rst", ".docx", ".pdf"}
SHAREPOINT_AUTH_BOUND_SEGMENTS = (
    "/:w:/r/",
    "/:x:/r/",
    "/:p:/r/",
    "/:f:/r/",
    "/:b:/r/",
    "/personal/",
)
SHAREPOINT_SHARED_SEGMENTS = (
    "/:w:/s/",
    "/:x:/s/",
    "/:p:/s/",
    "/:f:/s/",
    "/:b:/s/",
    "/:u:/g/",
    "/guestaccess.aspx",
)


class _AnchorCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        attr_map = dict(attrs)
        href = attr_map.get("href")
        if href:
            self.links.append(href)


def normalize_sharepoint_link(sharepoint_link: str) -> str:
    return sharepoint_link.strip()


def inspect_sharepoint_link(sharepoint_link: str) -> dict[str, Any]:
    normalized = normalize_sharepoint_link(sharepoint_link)
    if not normalized:
        return {"valid": False, "normalized_url": normalized, "error": "Provide a SharePoint link."}

    parsed = urlparse(normalized)
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    query = parsed.query.lower()

    if parsed.scheme not in {"http", "https"}:
        return {
            "valid": False,
            "normalized_url": normalized,
            "error": "Use a full SharePoint or OneDrive web link starting with http:// or https://.",
        }

    if "sharepoint.com" not in host and "1drv.ms" not in host and "onedrive.live.com" not in host:
        return {
            "valid": False,
            "normalized_url": normalized,
            "error": "Use a SharePoint or OneDrive web link.",
        }

    if any(segment in path for segment in SHAREPOINT_AUTH_BOUND_SEGMENTS):
        return {
            "valid": False,
            "normalized_url": normalized,
            "error": (
                "This SharePoint link looks like a signed-in work-session URL and cannot be opened by the evaluator. "
                "Use SharePoint 'Copy link' to create a shared browser link, or upload the files directly."
            ),
        }

    looks_shared = (
        "1drv.ms" in host
        or "onedrive.live.com" in host
        or any(segment in path for segment in SHAREPOINT_SHARED_SEGMENTS)
        or "share=" in query
        or "e=" in query
    )

    warning = None
    if not looks_shared:
        warning = (
            "This link may still require your company login. If evaluation fails, create a shared SharePoint link "
            "that opens outside your signed-in Wipro session, or upload the files directly."
        )

    return {
        "valid": True,
        "normalized_url": normalized,
        "warning": warning,
    }


def _guess_artifact_type(filename: str, preferred_type: str | None = None) -> str:
    if preferred_type:
        return preferred_type

    suffix = Path(filename).suffix.lower()
    lower_name = Path(filename).name.lower()
    if lower_name.startswith("readme") or suffix in DOC_EXTENSIONS:
        return "documentation"
    if suffix in CODE_EXTENSIONS:
        return "code"
    if lower_name.endswith(".ipynb"):
        return "notebook"
    return "supporting"


def _trim_text(text: str | None) -> str:
    if not text:
        return ""
    return text[:MAX_ARTIFACT_CHARS]


def _artifact(
    artifact_id: str,
    name: str,
    artifact_type: str,
    text: str,
    source: str,
    path: str | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": artifact_id,
        "name": name,
        "path": path or name,
        "artifact_type": artifact_type,
        "source": source,
        "text": _trim_text(text),
        "tags": tags or [artifact_type],
    }


def _read_docx_text(file_path: str) -> str:
    with zipfile.ZipFile(file_path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8", errors="ignore")
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    return xml.strip()


def _read_plain_text(file_path: str) -> str:
    suffix = Path(file_path).suffix.lower()
    if suffix == ".docx":
        return _read_docx_text(file_path)
    if suffix == ".pdf":
        return "PDF file detected. Text extraction is not supported yet for PDF content."
    with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
        return file.read()


def _load_notebook_as_text(content: str) -> str:
    try:
        notebook = json.loads(content)
    except json.JSONDecodeError:
        return content

    cells = []
    for cell in notebook.get("cells", [])[:20]:
        cell_type = cell.get("cell_type", "unknown")
        source = "".join(cell.get("source", []))
        cells.append(f"[{cell_type}]\n{source}")
    return "\n\n".join(cells)


def _guess_filename_from_response(sharepoint_link: str, response: requests.Response) -> str:
    content_disposition = response.headers.get("content-disposition", "")
    match = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^\";]+)"?', content_disposition, re.IGNORECASE)
    if match:
        return unquote(match.group(1)).strip()

    parsed = urlparse(sharepoint_link)
    name = Path(parsed.path).name
    if name:
        return unquote(name)

    content_type = (response.headers.get("content-type", "") or "").lower()
    if "zip" in content_type:
        return "sharepoint_download.zip"
    if "word" in content_type or "docx" in content_type:
        return "sharepoint_document.docx"
    if "pdf" in content_type:
        return "sharepoint_document.pdf"
    if "json" in content_type:
        return "sharepoint_resource.json"
    if "html" in content_type:
        return "sharepoint_page.html"
    return "sharepoint_resource.txt"


def _normalize_url_for_tracking(url: str) -> str:
    parsed = urlparse(url)
    cleaned = parsed._replace(fragment="")
    return urlunparse(cleaned)


def _is_sharepoint_html_listing(response: requests.Response, filename: str) -> bool:
    content_type = (response.headers.get("content-type", "") or "").lower()
    if "html" not in content_type:
        return False
    suffix = Path(filename).suffix.lower()
    return suffix not in TEXT_EXTENSIONS and suffix not in {".docx", ".zip", ".pdf"}


def _extract_same_site_links(base_url: str, html: str) -> list[str]:
    collector = _AnchorCollector()
    try:
        collector.feed(html)
    except Exception:
        return []

    base_host = urlparse(base_url).netloc.lower()
    links: list[str] = []
    seen = set()
    for href in collector.links:
        absolute = urljoin(base_url, href)
        normalized = _normalize_url_for_tracking(absolute)
        parsed = urlparse(normalized)
        if parsed.scheme not in {"http", "https"}:
            continue
        if parsed.netloc.lower() != base_host:
            continue
        if normalized in seen:
            continue
        seen.add(normalized)
        links.append(normalized)
    return links


def _looks_like_sharepoint_artifact_url(url: str) -> bool:
    lowered = url.lower()
    path = urlparse(lowered).path
    suffix = Path(path).suffix.lower()
    if suffix in TEXT_EXTENSIONS or suffix in {".docx", ".pdf", ".zip"}:
        return True
    return any(marker in lowered for marker in ["/shared documents/", "/forms/", "/_layouts/15/download.aspx", "sourcedoc="])


def _crawl_sharepoint_listing(
    root_url: str,
    root_response: requests.Response,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    visited_pages = {_normalize_url_for_tracking(root_url)}
    queue: list[tuple[str, int, requests.Response]] = [(root_url, 0, root_response)]
    artifact_urls: list[str] = []
    seen_artifact_urls = set()

    while queue and len(visited_pages) <= MAX_SHAREPOINT_CRAWL_PAGES and len(artifact_urls) < MAX_SHAREPOINT_CRAWL_ARTIFACTS:
        current_url, depth, response = queue.pop(0)
        for link in _extract_same_site_links(current_url, response.text):
            if _looks_like_sharepoint_artifact_url(link):
                if link not in seen_artifact_urls:
                    seen_artifact_urls.add(link)
                    artifact_urls.append(link)
                continue

            if depth >= MAX_SHAREPOINT_CRAWL_DEPTH:
                continue
            parsed = urlparse(link)
            if any(part in parsed.path.lower() for part in ["/_layouts/", "/forms/", "/lists/"]):
                if link in visited_pages:
                    continue
                try:
                    next_response = requests.get(link, timeout=20, allow_redirects=True)
                    next_response.raise_for_status()
                except Exception:
                    continue
                if "html" not in (next_response.headers.get("content-type", "") or "").lower():
                    continue
                visited_pages.add(link)
                queue.append((link, depth + 1, next_response))
                if len(visited_pages) >= MAX_SHAREPOINT_CRAWL_PAGES:
                    break

    artifacts: list[dict[str, Any]] = []
    for index, artifact_url in enumerate(artifact_urls[:MAX_SHAREPOINT_CRAWL_ARTIFACTS]):
        try:
            artifact_response = requests.get(artifact_url, timeout=20, allow_redirects=True)
            artifact_response.raise_for_status()
        except Exception:
            continue
        for artifact in _artifacts_from_downloaded_response(artifact_url, artifact_response):
            artifact["id"] = f"sharepoint-{index}-{artifact['id'].split('-')[-1]}"
            artifacts.append(artifact)

    metadata = {
        "success": bool(artifacts),
        "status_code": root_response.status_code,
        "content_type": root_response.headers.get("content-type", ""),
        "url": root_url,
        "resolved_url": root_response.url,
        "crawled_pages": len(visited_pages),
        "discovered_artifact_urls": len(artifact_urls),
    }
    if not artifacts:
        metadata["error"] = "SharePoint listing page was reachable, but no readable files were extracted from linked items."
    return metadata, artifacts


def _artifacts_from_downloaded_response(
    sharepoint_link: str,
    response: requests.Response,
) -> list[dict[str, Any]]:
    filename = _guess_filename_from_response(sharepoint_link, response)
    suffix = Path(filename).suffix.lower()
    content_type = (response.headers.get("content-type", "") or "").lower()

    if "text" in content_type or "json" in content_type or "html" in content_type:
        return [
            _artifact(
                artifact_id="sharepoint-0",
                name=filename,
                path=sharepoint_link,
                artifact_type=_guess_artifact_type(filename),
                text=response.text,
                source="sharepoint",
                tags=["sharepoint", _guess_artifact_type(filename)],
            )
        ]

    if suffix in TEXT_EXTENSIONS or suffix in {".docx", ".zip"}:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            temp_file.write(response.content)
            temp_path = temp_file.name

        try:
            artifacts = _artifacts_from_uploaded_file(
                temp_path,
                filename,
                prefix="sharepoint",
            )
            for artifact in artifacts:
                artifact["source"] = "sharepoint"
                artifact["tags"] = list(dict.fromkeys(["sharepoint", *artifact.get("tags", [])]))
            return artifacts
        finally:
            try:
                os.remove(temp_path)
            except OSError:
                pass

    return [
        _artifact(
            artifact_id="sharepoint-0",
            name=filename,
            path=sharepoint_link,
            artifact_type=_guess_artifact_type(filename),
            text="SharePoint file was downloaded, but text extraction is not supported for this format yet.",
            source="sharepoint",
            tags=["sharepoint", "binary"],
        )
    ]


def _artifacts_from_uploaded_file(
    file_path: str,
    original_filename: str | None,
    preferred_type: str | None = None,
    prefix: str = "upload",
    preferred_path: str | None = None,
    source: str = "upload",
    extra_tags: list[str] | None = None,
) -> list[dict[str, Any]]:
    path = Path(file_path)
    display_name = original_filename or path.name
    if path.is_dir():
        artifacts: list[dict[str, Any]] = []
        for index, nested_path in enumerate(sorted(item for item in path.rglob("*") if item.is_file())):
            if index >= MAX_DIRECTORY_FILES:
                break
            relative_name = nested_path.relative_to(path).as_posix()
            nested_suffix = nested_path.suffix.lower()
            if nested_suffix not in TEXT_EXTENSIONS and nested_suffix != ".docx":
                continue
            try:
                content = _read_plain_text(os.fspath(nested_path))
            except Exception:
                continue
            if nested_suffix == ".ipynb":
                content = _load_notebook_as_text(content)
            artifact_type = _guess_artifact_type(relative_name, preferred_type)
            artifacts.append(
                _artifact(
                    artifact_id=f"{prefix}-{index}",
                    name=Path(relative_name).name,
                    path=f"{preferred_path.rstrip('/')}/{relative_name}" if preferred_path else relative_name,
                    artifact_type=artifact_type,
                    text=content,
                    source=source,
                    tags=list(dict.fromkeys([artifact_type, "directory", *(extra_tags or [])])),
                )
            )
        return artifacts

    suffix = path.suffix.lower()

    if suffix == ".zip":
        artifacts: list[dict[str, Any]] = []
        with zipfile.ZipFile(file_path) as archive:
            for index, member in enumerate(archive.infolist()):
                if member.is_dir() or index >= MAX_ARCHIVE_FILES:
                    continue
                member_name = member.filename
                member_suffix = Path(member_name).suffix.lower()
                if member_suffix not in TEXT_EXTENSIONS and member_name.lower() != "readme":
                    continue
                try:
                    raw = archive.read(member).decode("utf-8", errors="ignore")
                except Exception:
                    continue
                if member_suffix == ".ipynb":
                    raw = _load_notebook_as_text(raw)
                artifact_type = _guess_artifact_type(member_name, preferred_type)
                artifacts.append(
                    _artifact(
                        artifact_id=f"{prefix}-{index}",
                        name=Path(member_name).name,
                        path=member_name,
                        artifact_type=artifact_type,
                        text=raw,
                        source=source,
                        tags=list(dict.fromkeys([artifact_type, "archive", *(extra_tags or [])])),
                    )
                )
        return artifacts

    if suffix in TEXT_EXTENSIONS or suffix == ".docx":
        content = _read_plain_text(file_path)
        if suffix == ".ipynb":
            content = _load_notebook_as_text(content)
        artifact_type = _guess_artifact_type(display_name, preferred_type)
        return [
            _artifact(
                artifact_id=f"{prefix}-0",
                name=display_name,
                path=preferred_path or os.fspath(path),
                artifact_type=artifact_type,
                text=content,
                source=source,
                tags=list(dict.fromkeys([artifact_type, *(extra_tags or [])])),
            )
        ]

    return [
            _artifact(
                artifact_id=f"{prefix}-0",
                name=display_name,
                path=preferred_path or os.fspath(path),
                artifact_type=preferred_type or "supporting",
                text="Binary file uploaded. Text extraction is not supported for this format yet.",
                source=source,
                tags=list(dict.fromkeys([preferred_type or "supporting", "binary", *(extra_tags or [])])),
            )
    ]


def _artifacts_from_github(github_url: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    analysis = analyze_github_repo(github_url)
    if not analysis.get("success"):
        return analysis, []

    artifacts: list[dict[str, Any]] = []
    readme = analysis.get("readme")
    if readme:
        artifacts.append(
            _artifact(
                artifact_id="github-readme",
                name="README.md",
                path="README.md",
                artifact_type="documentation",
                text=readme,
                source="github",
                tags=["documentation", "readme"],
            )
        )

    for index, (path, content) in enumerate(analysis.get("important_files", {}).items()):
        artifacts.append(
            _artifact(
                artifact_id=f"github-file-{index}",
                name=Path(path).name,
                path=path,
                artifact_type=_guess_artifact_type(path),
                text=content,
                source="github",
            )
        )

    return analysis, artifacts


def _artifacts_from_sharepoint(sharepoint_link: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    try:
        link_details = inspect_sharepoint_link(sharepoint_link)
        if not link_details.get("valid"):
            return {
                "success": False,
                "error": link_details.get("error"),
                "url": link_details.get("normalized_url") or sharepoint_link,
            }, []

        normalized_url = link_details["normalized_url"]
        response = requests.get(normalized_url, timeout=20, allow_redirects=True)
        content_type = response.headers.get("content-type", "")
        if response.status_code in {401, 403}:
            return {
                "success": False,
                "error": (
                    "SharePoint access was denied for this link. Use a shared link that can be opened without your "
                    "signed-in work account, or upload the files directly."
                ),
                "url": normalized_url,
                "status_code": response.status_code,
            }, []
        response.raise_for_status()
        filename = _guess_filename_from_response(normalized_url, response)
        if _is_sharepoint_html_listing(response, filename):
            listing_metadata, listing_artifacts = _crawl_sharepoint_listing(normalized_url, response)
            if listing_artifacts:
                return listing_metadata, listing_artifacts

        metadata = {
            "success": True,
            "status_code": response.status_code,
            "content_type": content_type,
            "url": normalized_url,
            "resolved_url": response.url,
            "filename": filename,
        }
        if link_details.get("warning"):
            metadata["warning"] = link_details["warning"]
        artifacts = _artifacts_from_downloaded_response(normalized_url, response)
        return metadata, artifacts
    except Exception as exc:
        return {"success": False, "error": str(exc), "url": sharepoint_link}, []


def build_submission_evidence(
    submission: Any,
    tech_stack: Any,
    submission_files: list[SubmissionFile] | None = None,
    assignment_files: list[CategoryAssignmentFile] | None = None,
) -> dict[str, Any]:
    source_details: dict[str, Any] = {"source_type": submission.source_type}
    artifacts: list[dict[str, Any]] = []
    submission_files = submission_files or []
    assignment_files = assignment_files or []

    if submission.github_link:
        github_details, github_artifacts = _artifacts_from_github(submission.github_link)
        source_details["github"] = github_details
        artifacts.extend(github_artifacts)

    project_files = [item for item in submission_files if item.file_role == "project"]
    report_files = [item for item in submission_files if item.file_role == "report"]

    for index, file_item in enumerate(assignment_files):
        artifacts.extend(
            _artifacts_from_uploaded_file(
                file_item.file_path,
                file_item.original_filename,
                preferred_type="assignment",
                prefix=f"assignment-{index}",
                preferred_path=file_item.relative_path or file_item.original_filename,
                source="assignment",
                extra_tags=["assignment", "task_statement"],
            )
        )

    if project_files:
        for index, file_item in enumerate(project_files):
            artifacts.extend(
                _artifacts_from_uploaded_file(
                    file_item.file_path,
                    file_item.original_filename,
                    prefix=f"project-{index}",
                    preferred_path=file_item.relative_path or file_item.original_filename,
                )
            )
    elif submission.file_path:
        artifacts.extend(
            _artifacts_from_uploaded_file(
                submission.file_path,
                submission.original_filename,
                prefix="project",
            )
        )

    if report_files:
        for index, file_item in enumerate(report_files):
            artifacts.extend(
                _artifacts_from_uploaded_file(
                    file_item.file_path,
                    file_item.original_filename,
                    preferred_type="report",
                    prefix=f"report-{index}",
                    preferred_path=file_item.relative_path or file_item.original_filename,
                )
            )
    elif submission.report_file_path:
        artifacts.extend(
            _artifacts_from_uploaded_file(
                submission.report_file_path,
                submission.report_original_filename,
                preferred_type="report",
                prefix="report",
            )
        )

    if submission.sharepoint_link:
        sharepoint_details, sharepoint_artifacts = _artifacts_from_sharepoint(submission.sharepoint_link)
        source_details["sharepoint"] = sharepoint_details
        artifacts.extend(sharepoint_artifacts)

    # De-duplicate identical paths that can show up from mixed upload/link inputs.
    deduped_artifacts: list[dict[str, Any]] = []
    seen_keys = set()
    for artifact in artifacts:
        key = (artifact.get("source"), artifact.get("path"))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped_artifacts.append(artifact)
    artifacts = deduped_artifacts

    code_count = len([artifact for artifact in artifacts if artifact["artifact_type"] == "code"])
    documentation_count = len(
        [artifact for artifact in artifacts if artifact["artifact_type"] in {"documentation", "report", "assignment"}]
    )
    assignment_count = len([artifact for artifact in artifacts if artifact["artifact_type"] == "assignment"])
    ml_signal_text = "\n".join(artifact["text"].lower() for artifact in artifacts[:20])
    ml_signals = [
        keyword
        for keyword in ["dataset", "accuracy", "precision", "recall", "f1", "model", "training", "sklearn", "tensorflow", "torch"]
        if keyword in ml_signal_text
    ]

    return {
        "submission": {
            "id": submission.id,
            "title": submission.title,
            "source_type": submission.source_type,
            "github_link": submission.github_link,
            "sharepoint_link": submission.sharepoint_link,
            "original_filename": submission.original_filename,
            "report_original_filename": submission.report_original_filename,
            "project_filenames": [item.original_filename for item in project_files],
            "report_filenames": [item.original_filename for item in report_files],
            "status": submission.status,
        },
        "tech_stack": {
            "id": tech_stack.id if tech_stack else None,
            "name": tech_stack.name if tech_stack else None,
            "description": tech_stack.description if tech_stack else None,
            "assignment_filenames": [
                item.relative_path or item.original_filename
                for item in assignment_files
            ],
        },
        "source_details": source_details,
        "summary": {
            "artifact_count": len(artifacts),
            "code_artifact_count": code_count,
            "documentation_artifact_count": documentation_count,
            "assignment_artifact_count": assignment_count,
            "ml_signals": ml_signals,
        },
        "artifacts": artifacts,
    }

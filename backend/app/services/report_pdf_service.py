from datetime import datetime
from io import BytesIO
from textwrap import wrap
from typing import Any

from app.models.submission import Submission
from app.models.tech_stack import TechStack
from app.models.user import User


PAGE_WIDTH = 612
PAGE_HEIGHT = 792
MARGIN = 48
CONTENT_WIDTH = PAGE_WIDTH - (MARGIN * 2)
BOTTOM_MARGIN = 54


def _clean_text(value: Any) -> str:
    if value is None:
        return "-"
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    return text.encode("latin-1", "replace").decode("latin-1")


def _escape_pdf_text(value: Any) -> str:
    return _clean_text(value).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _format_date(value: Any) -> str:
    if not value:
        return "-"
    if isinstance(value, datetime):
        return value.strftime("%d %b %Y, %I:%M %p")
    return str(value)


def _format_score(value: Any) -> str:
    if value is None:
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(number)) if number.is_integer() else f"{number:.2f}"


def _numeric_score(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _title_case(value: str | None) -> str:
    if not value:
        return "-"
    return value.replace("_", " ").replace("-", " ").title()


def _text_lines(value: Any, width: int, size: int = 10) -> list[str]:
    text = _clean_text(value)
    max_chars = max(20, int(width / (size * 0.48)))
    lines: list[str] = []
    for paragraph in text.split("\n") or [""]:
        lines.extend(wrap(paragraph, width=max_chars, break_long_words=False) or [""])
    return lines


def _score_label(score: Any) -> str:
    numeric = _numeric_score(score)
    if numeric is None:
        return "Not scored"
    if numeric >= 80:
        return "Strong"
    if numeric >= 60:
        return "Satisfactory"
    return "Needs Attention"


class PdfDocument:
    def __init__(self, title: str) -> None:
        self.title = _clean_text(title)
        self.pages: list[list[str]] = []
        self.current: list[str] = []
        self.page_number = 0
        self.y = PAGE_HEIGHT - MARGIN
        self._new_page()

    def _new_page(self) -> None:
        if self.current:
            self._footer()
            self.pages.append(self.current)
        self.page_number += 1
        self.current = []
        self.y = PAGE_HEIGHT - MARGIN
        self._header()

    def _header(self) -> None:
        self.fill_rect(0, PAGE_HEIGHT - 42, PAGE_WIDTH, 42, "0.12 0.18 0.32")
        self.text("AutoEval", x=MARGIN, y=PAGE_HEIGHT - 26, size=13, bold=True, color="1 1 1")
        self.text(self.title, x=MARGIN + 86, y=PAGE_HEIGHT - 26, size=9, color="0.84 0.90 1")
        self.y = PAGE_HEIGHT - 70

    def _footer(self) -> None:
        self.stroke_line(MARGIN, 40, PAGE_WIDTH - MARGIN, 40, color="0.84 0.87 0.91")
        self.text(f"AutoEval evaluation report", x=MARGIN, y=25, size=8, color="0.42 0.47 0.55")
        self.text(f"Page {self.page_number}", x=PAGE_WIDTH - MARGIN - 40, y=25, size=8, color="0.42 0.47 0.55")

    def _ensure_space(self, needed: int) -> None:
        if self.y - needed < BOTTOM_MARGIN:
            self._new_page()

    def fill_rect(self, x: float, y: float, width: float, height: float, color: str = "0.95") -> None:
        self.current.append(f"{color} rg {x} {y} {width} {height} re f")

    def stroke_rect(self, x: float, y: float, width: float, height: float, color: str = "0.82 0.86 0.91") -> None:
        self.current.append(f"{color} RG {x} {y} {width} {height} re S")

    def stroke_line(self, x1: float, y1: float, x2: float, y2: float, color: str = "0.82 0.86 0.91") -> None:
        self.current.append(f"{color} RG {x1} {y1} m {x2} {y2} l S")

    def text(
        self,
        value: Any,
        *,
        x: float = MARGIN,
        y: float | None = None,
        size: int = 10,
        bold: bool = False,
        color: str = "0.10 0.12 0.16",
    ) -> None:
        target_y = self.y if y is None else y
        font = "F2" if bold else "F1"
        self.current.append(
            f"BT /{font} {size} Tf {color} rg {x} {target_y} Td ({_escape_pdf_text(value)}) Tj ET"
        )

    def section_title(self, value: str) -> None:
        self._ensure_space(42)
        self.y -= 8
        self.text(value, size=15, bold=True, color="0.10 0.16 0.28")
        self.y -= 12
        self.stroke_line(MARGIN, self.y, PAGE_WIDTH - MARGIN, self.y, color="0.80 0.84 0.90")
        self.y -= 18

    def paragraph(self, value: Any, *, x: float = MARGIN, width: float = CONTENT_WIDTH, size: int = 10, color: str = "0.25 0.30 0.38") -> None:
        lines = _text_lines(value, int(width), size)
        for line in lines:
            self._ensure_space(size + 7)
            self.text(line, x=x, size=size, color=color)
            self.y -= size + 5
        self.y -= 4

    def label_value(self, label: str, value: Any, *, x: float, y: float, width: float) -> None:
        self.text(label.upper(), x=x, y=y, size=7, bold=True, color="0.45 0.50 0.58")
        lines = _text_lines(value, int(width), 9)
        for index, line in enumerate(lines[:2]):
            self.text(line, x=x, y=y - 15 - (index * 12), size=9, bold=index == 0, color="0.10 0.12 0.16")

    def summary_card(self, label: str, value: str, meta: str, *, x: float, y: float, width: float, color: str) -> None:
        self.fill_rect(x, y - 80, width, 80, "0.96 0.98 1")
        self.stroke_rect(x, y - 80, width, 80, "0.82 0.87 0.94")
        self.text(label.upper(), x=x + 14, y=y - 20, size=7, bold=True, color="0.45 0.50 0.58")
        self.text(value, x=x + 14, y=y - 47, size=22, bold=True, color=color)
        self.text(meta, x=x + 14, y=y - 66, size=8, color="0.36 0.41 0.49")

    def info_grid(self, items: list[tuple[str, Any]]) -> None:
        cols = 2
        gap = 12
        cell_width = (CONTENT_WIDTH - gap) / cols
        cell_height = 62
        rows = (len(items) + 1) // 2
        total_height = rows * cell_height + (rows - 1) * gap
        self._ensure_space(total_height + 6)
        start_y = self.y
        for index, (label, value) in enumerate(items):
            col = index % cols
            row = index // cols
            x = MARGIN + col * (cell_width + gap)
            y = start_y - row * (cell_height + gap)
            self.fill_rect(x, y - cell_height, cell_width, cell_height, "0.97 0.98 0.99")
            self.stroke_rect(x, y - cell_height, cell_width, cell_height, "0.86 0.89 0.93")
            self.label_value(label, value, x=x + 12, y=y - 17, width=cell_width - 24)
        self.y -= total_height + 12

    def note_box(self, title: str, body: Any, *, color: str = "0.95 0.99 0.97", border: str = "0.62 0.78 0.68") -> None:
        lines = _text_lines(body, CONTENT_WIDTH - 30, 10)
        height = 36 + len(lines) * 14
        self._ensure_space(height + 8)
        top = self.y
        self.fill_rect(MARGIN, top - height, CONTENT_WIDTH, height, color)
        self.stroke_rect(MARGIN, top - height, CONTENT_WIDTH, height, border)
        self.text(title, x=MARGIN + 14, y=top - 21, size=11, bold=True, color="0.10 0.16 0.28")
        y = top - 39
        for line in lines:
            self.text(line, x=MARGIN + 14, y=y, size=10, color="0.25 0.30 0.38")
            y -= 14
        self.y -= height + 12

    def bullet_card(self, title: str, items: list[str], *, x: float, y: float, width: float, height: float, fill: str, accent: str) -> None:
        self.fill_rect(x, y - height, width, height, fill)
        self.stroke_rect(x, y - height, width, height, "0.86 0.89 0.93")
        self.text(title.upper(), x=x + 12, y=y - 19, size=8, bold=True, color=accent)
        bullet_items = items or ["None"]
        line_y = y - 38
        for item in bullet_items[:4]:
            for line in _text_lines(item, int(width - 32), 8)[:3]:
                if line_y < y - height + 14:
                    return
                self.text(f"- {line}", x=x + 12, y=line_y, size=8, color="0.25 0.30 0.38")
                line_y -= 11

    def three_column_cards(self, sections: list[tuple[str, list[str], str, str]]) -> None:
        gap = 10
        width = (CONTENT_WIDTH - (gap * 2)) / 3
        height = 140
        self._ensure_space(height + 12)
        start_y = self.y
        for index, (title, items, fill, accent) in enumerate(sections):
            self.bullet_card(
                title,
                items,
                x=MARGIN + index * (width + gap),
                y=start_y,
                width=width,
                height=height,
                fill=fill,
                accent=accent,
            )
        self.y -= height + 16

    def rubric_table(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            self.note_box("Scoring Breakdown", "No criteria breakdown available for this evaluation.", color="0.98 0.98 0.99", border="0.84 0.87 0.91")
            return

        header_height = 26
        self._ensure_space(header_height + 44)
        self.fill_rect(MARGIN, self.y - header_height, CONTENT_WIDTH, header_height, "0.12 0.18 0.32")
        self.text("Criterion", x=MARGIN + 12, y=self.y - 17, size=8, bold=True, color="1 1 1")
        self.text("Score", x=MARGIN + 250, y=self.y - 17, size=8, bold=True, color="1 1 1")
        self.text("Reason", x=MARGIN + 320, y=self.y - 17, size=8, bold=True, color="1 1 1")
        self.y -= header_height

        for index, item in enumerate(rows):
            criterion_lines = _text_lines(item.get("criterion_name") or "Criterion", 215, 9)
            reason_lines = _text_lines(item.get("reason") or "No reason provided.", 180, 8)
            row_height = max(48, 20 + (max(len(criterion_lines), len(reason_lines)) * 12))
            self._ensure_space(row_height + 8)
            fill = "0.98 0.99 1" if index % 2 == 0 else "1 1 1"
            self.fill_rect(MARGIN, self.y - row_height, CONTENT_WIDTH, row_height, fill)
            self.stroke_rect(MARGIN, self.y - row_height, CONTENT_WIDTH, row_height, "0.86 0.89 0.93")
            y = self.y - 18
            for line in criterion_lines[:4]:
                self.text(line, x=MARGIN + 12, y=y, size=9, bold=y == self.y - 18)
                y -= 12
            self.text(
                f"{_format_score(item.get('score'))}/{_format_score(item.get('max_score'))}",
                x=MARGIN + 250,
                y=self.y - 18,
                size=10,
                bold=True,
                color="0.10 0.16 0.28",
            )
            y = self.y - 18
            for line in reason_lines[:6]:
                self.text(line, x=MARGIN + 320, y=y, size=8, color="0.30 0.35 0.43")
                y -= 11
            self.y -= row_height

        self.y -= 12

    def agent_cards(self, agents: list[dict[str, Any]]) -> None:
        for agent in agents:
            summary = agent.get("skip_reason") if agent.get("skipped") else agent.get("summary")
            summary_lines = _text_lines(summary or "No summary available.", CONTENT_WIDTH - 170, 9)
            height = max(76, 44 + len(summary_lines[:5]) * 12)
            self._ensure_space(height + 10)
            top = self.y
            self.fill_rect(MARGIN, top - height, CONTENT_WIDTH, height, "0.98 0.99 1")
            self.stroke_rect(MARGIN, top - height, CONTENT_WIDTH, height, "0.84 0.88 0.94")
            self.text(_title_case(agent.get("agent_name")), x=MARGIN + 14, y=top - 20, size=11, bold=True)
            self.text("Score", x=PAGE_WIDTH - MARGIN - 100, y=top - 19, size=7, bold=True, color="0.45 0.50 0.58")
            self.text(_format_score(agent.get("score")), x=PAGE_WIDTH - MARGIN - 100, y=top - 42, size=17, bold=True, color="0.10 0.16 0.28")
            self.text(f"Confidence: {_title_case(agent.get('confidence'))}", x=MARGIN + 14, y=top - 38, size=8, color="0.45 0.50 0.58")
            y = top - 56
            for line in summary_lines[:5]:
                self.text(line, x=MARGIN + 14, y=y, size=9, color="0.25 0.30 0.38")
                y -= 12
            self.y -= height + 10

    def render(self) -> bytes:
        if self.current:
            self._footer()
            self.pages.append(self.current)
            self.current = []

        objects: list[bytes] = []

        def add_object(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        catalog_id = add_object(b"<< /Type /Catalog /Pages 2 0 R >>")
        font_regular_id = 3
        font_bold_id = 4
        add_object(b"")
        add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

        page_ids = []
        for page in self.pages:
            content = "\n".join(page).encode("latin-1", "replace")
            stream = b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"
            content_id = add_object(stream)
            page_id = add_object(
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
                    f"/Resources << /Font << /F1 {font_regular_id} 0 R /F2 {font_bold_id} 0 R >> >> "
                    f"/Contents {content_id} 0 R >>"
                ).encode()
            )
            page_ids.append(page_id)

        kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
        objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()

        output = BytesIO()
        output.write(b"%PDF-1.4\n")
        offsets = [0]
        for index, body in enumerate(objects, start=1):
            offsets.append(output.tell())
            output.write(f"{index} 0 obj\n".encode())
            output.write(body)
            output.write(b"\nendobj\n")
        xref_offset = output.tell()
        output.write(f"xref\n0 {len(objects) + 1}\n".encode())
        output.write(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            output.write(f"{offset:010d} 00000 n \n".encode())
        output.write(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
                f"startxref\n{xref_offset}\n%%EOF"
            ).encode()
        )
        return output.getvalue()


def build_evaluation_report_pdf(
    submission: Submission,
    tech_stack: TechStack | None,
    student: User | None,
    evaluation: dict[str, Any],
) -> bytes:
    title = submission.title or f"Submission #{submission.id}"
    pdf = PdfDocument(title)
    score = evaluation.get("overall_score")
    numeric_score = _numeric_score(score)
    score_text = _format_score(score)
    score_color = (
        "0.05 0.45 0.24"
        if (numeric_score or 0) >= 80
        else "0.70 0.38 0.05"
        if (numeric_score or 0) >= 60
        else "0.70 0.12 0.18"
    )

    pdf.text("Evaluation Report", size=24, bold=True, color="0.10 0.16 0.28")
    pdf.y -= 22

    top = pdf.y
    pdf.summary_card("Final Score", score_text, _score_label(score), x=MARGIN, y=top, width=160, color=score_color)
    pdf.summary_card("Status", _title_case(evaluation.get("status")), "Evaluation state", x=MARGIN + 178, y=top, width=160, color="0.10 0.16 0.28")
    pdf.summary_card("Confidence", _title_case(evaluation.get("overall_confidence")), "Reviewer confidence", x=MARGIN + 356, y=top, width=160, color="0.10 0.16 0.28")
    pdf.y -= 98

    pdf.info_grid(
        [
            ("Submission", title),
            ("Submission ID", submission.id),
            ("Student", f"{student.name if student else '-'} ({student.email if student else '-'})"),
            ("Category", tech_stack.name if tech_stack else f"Category #{submission.tech_stack_id}"),
            ("Source", _title_case(submission.source_type)),
            ("Completed", _format_date(evaluation.get("created_at")) if evaluation.get("status") == "completed" else "-"),
        ]
    )

    if evaluation.get("originality_flagged"):
        pdf.note_box(
            "Originality Review Flagged",
            evaluation.get("originality_summary") or "This submission has been flagged by the originality review.",
            color="1 0.95 0.96",
            border="0.86 0.48 0.54",
        )

    pdf.section_title("Final Feedback")
    pdf.note_box(
        "Feedback Summary",
        evaluation.get("final_feedback") or evaluation.get("failure_reason") or "No final feedback available.",
        color="0.97 0.98 1",
        border="0.75 0.82 0.92",
    )

    pdf.section_title("Highlights")
    pdf.three_column_cards(
        [
            ("Strengths", evaluation.get("strengths") or [], "0.94 0.99 0.96", "0.05 0.45 0.24"),
            ("Weaknesses", evaluation.get("weaknesses") or [], "1 0.95 0.96", "0.70 0.12 0.18"),
            ("Suggestions", evaluation.get("suggestions") or [], "0.94 0.97 1", "0.13 0.34 0.68"),
        ]
    )

    pdf.section_title("Scoring Breakdown")
    pdf.rubric_table(evaluation.get("rubric_breakdown") or [])

    return pdf.render()

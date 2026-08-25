"""Parses official Cambridge 9709 Paper 5 mark scheme PDFs into structured
per-question-part rubrics: {question, part, answer, marks: [{code, desc}], total_marks}.

Layout notes (verified against a real 9709/52 May/June 2024 mark scheme):
- pdfplumber's default line-based table detection reliably finds a 4-logical-
  column grid (Question | Answer | Marks | Guidance) on each content page,
  split into 12 raw sub-columns by internal gridlines.
- A question label (e.g. "2(a)") is only printed on the first row of that
  part. When a part's working spans a page break, Cambridge reprints the same
  label at the top of the continuation table without a preceding total-marks
  row — so a repeated label must be treated as a continuation, not a new
  part, or a page-spanning answer gets split in two.
- Marks are printed as codes like "M1", "A1", "B1FT"; alternate-method marks
  (from a "Method 2"/"Method 3" working) are wrapped in parentheses, e.g.
  "(M1)", and are not added into total_marks. A bare integer in the Marks
  column is the total for that question part, not a mark code.
- Math operators are rendered with a Symbol-encoded font that PDF text
  extraction can't map to Unicode, surfacing as Private Use Area codepoints
  (0xF000 + the original Adobe Symbol Font Encoding code). Only the handful
  of codepoints below are fixed up with confidence; stacked tall-bracket
  glyph fragments used for multi-line expressions are a known unresolved
  gap, left as literal PUA characters rather than guessed — per PLAN.md this
  is intended to eventually be handled by an LLM-assisted cleanup pass.
"""

import re
from pathlib import Path

import pdfplumber
from pydantic import BaseModel

_HEADER_CELLS = {"question", "answer", "marks", "guidance"}

_SYMBOL_PUA_MAP = {
    0xF028: "(",
    0xF029: ")",
    0xF02B: "+",
    0xF02D: "−",  # minus sign
    0xF03C: "<",
    0xF03D: "=",
    0xF03E: ">",
    0xF05B: "[",
    0xF05D: "]",
    0xF073: "σ",  # sigma
    0xF0B4: "×",  # multiplication sign
    0xF0B7: "⋅",  # dot operator
}

_LABEL_RE = re.compile(r"^(\d+)(.*)$")
_MARK_CODE_RE = re.compile(r"^\(?([A-Za-z]+\d+[A-Za-z]*)\)?$")
_TOTAL_RE = re.compile(r"^\d+$")


def _fix_symbol_glyphs(text: str) -> str:
    return "".join(_SYMBOL_PUA_MAP.get(ord(ch), ch) for ch in text)


class MarkPoint(BaseModel):
    code: str
    is_alternate_method: bool = False
    description: str = ""


class QuestionPart(BaseModel):
    question: str
    part: str | None
    label: str
    answer: str = ""
    marks: list[MarkPoint] = []
    total_marks: int | None = None


def _collapse_row(row: list[str | None]) -> tuple[str, str, str, str]:
    cells = []
    for start in range(0, 12, 3):
        group = row[start : start + 3]
        value = next((c for c in group if c not in (None, "")), "")
        cells.append(_fix_symbol_glyphs(value).strip())
    return cells[0], cells[1], cells[2], cells[3]


def _is_header_row(cells: tuple[str, str, str, str]) -> bool:
    non_empty = [c.lower() for c in cells if c]
    return bool(non_empty) and set(non_empty) <= _HEADER_CELLS


def _split_label(label: str) -> tuple[str, str | None]:
    match = _LABEL_RE.match(label)
    if not match:
        return label, None
    question, rest = match.groups()
    return question, (rest or None)


def parse_marking_scheme(pdf_path: str | Path) -> list[QuestionPart]:
    parts: list[QuestionPart] = []
    current: QuestionPart | None = None

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                if not table or len(table[0]) != 12:
                    if current is not None and table:
                        # Supplementary table embedded on the page (e.g. an inline
                        # probability distribution table given as the answer) —
                        # attach its content to the part it appeared under.
                        extra = "\n".join(
                            " | ".join(_fix_symbol_glyphs(c or "") for c in row)
                            for row in table
                        )
                        current.answer = f"{current.answer}\n[inline table]\n{extra}".strip()
                    continue

                for row in table:
                    label, answer, marks_cell, guidance = _collapse_row(row)
                    if _is_header_row((label, answer, marks_cell, guidance)):
                        continue

                    if label and (current is None or label != current.label):
                        question, part = _split_label(label)
                        current = QuestionPart(question=question, part=part, label=label)
                        parts.append(current)

                    if current is None:
                        continue  # malformed input before any labelled row

                    if marks_cell and _TOTAL_RE.match(marks_cell):
                        current.total_marks = int(marks_cell)
                        continue

                    mark_match = _MARK_CODE_RE.match(marks_cell) if marks_cell else None
                    if mark_match:
                        current.marks.append(
                            MarkPoint(
                                code=mark_match.group(1),
                                is_alternate_method=marks_cell.startswith("("),
                                description=guidance,
                            )
                        )
                    elif guidance and current.marks:
                        last = current.marks[-1]
                        last.description = f"{last.description}\n{guidance}".strip()

                    if answer:
                        current.answer = f"{current.answer}\n{answer}".strip()

    return parts


if __name__ == "__main__":
    import sys

    for question_part in parse_marking_scheme(sys.argv[1]):
        print(question_part.model_dump_json(indent=2))

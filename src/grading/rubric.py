"""Looks up parsed mark-scheme question parts by question/part label, so a
transcribed student region can be matched against the rubric it should be
graded with."""

from src.parsing.marking_scheme_parser import QuestionPart


def _normalize_part(part: str | None) -> str | None:
    return part.strip() if part else None


class Rubric:
    def __init__(self, parts: list[QuestionPart]):
        self._by_label = {
            (part.question.strip(), _normalize_part(part.part)): part for part in parts
        }

    def find(self, question: str, part: str | None) -> QuestionPart | None:
        return self._by_label.get((question.strip(), _normalize_part(part)))

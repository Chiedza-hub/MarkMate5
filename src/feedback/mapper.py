"""Maps a graded question part to a Paper 5 syllabus topic and assembles
feedback for the student -- step 6 of the MVP pipeline in PLAN.md: for each
wrong/partial question, map to a syllabus topic, note *why* it was marked
down (tied to the specific mark points missed, from semantics.py's per-mark
justifications), and surface study tips + practice questions for that topic.

Topic classification is judgment about what a question is *testing*, not
something a fixed rule can read off the mark scheme reliably -- e.g. a
question can build a probability tree and then ask for E(X) on the resulting
distribution -- so it's an LLM call, same pattern as semantics.py's
mark-by-mark judgment.
"""

import anthropic
from pydantic import BaseModel

from src.feedback.practice import PracticeResource, practice_resources_for_topic
from src.feedback.topics import STUDY_TIPS, TOPIC_LABELS, SyllabusTopic
from src.grading.grader import QuestionPartResult
from src.grading.rubric import Rubric
from src.parsing.marking_scheme_parser import QuestionPart

MODEL = "claude-opus-5"

_SYSTEM_PROMPT = f"""Classify a Cambridge International AS & A Level Mathematics
9709 Paper 5 (Probability & Statistics 1) question part into exactly one
syllabus topic from this fixed list:

{", ".join(topic.value for topic in SyllabusTopic)}

Base the classification on what the question is testing (its model answer and
mark scheme content), not on the student's working. If a question spans more
than one topic (e.g. building a probability tree to find a discrete random
variable's distribution), pick whichever topic the mark scheme's method marks
are actually testing."""


class TopicClassification(BaseModel):
    topic: SyllabusTopic


def classify_topic(
    question_part: QuestionPart, client: anthropic.Anthropic | None = None
) -> SyllabusTopic:
    client = client or anthropic.Anthropic()

    prompt = "\n".join(
        [
            f"Question {question_part.label}",
            "",
            "Model answer:",
            question_part.answer or "(none transcribed)",
            "",
            "Mark codes:",
            "\n".join(f"- {mark.code}: {mark.description}" for mark in question_part.marks),
        ]
    )

    response = client.messages.parse(
        model=MODEL,
        max_tokens=100,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        output_format=TopicClassification,
    )
    return response.parsed_output.topic


class QuestionFeedback(BaseModel):
    question: str
    part: str | None
    label: str
    topic: SyllabusTopic
    topic_label: str
    why_notes: list[str]
    study_tips: list[str]
    practice_resources: list[PracticeResource]


def _why_notes(result: QuestionPartResult) -> list[str]:
    return [mark.justification for mark in result.marks if not mark.awarded]


def build_feedback(
    result: QuestionPartResult, topic: SyllabusTopic
) -> QuestionFeedback:
    return QuestionFeedback(
        question=result.question,
        part=result.part,
        label=result.label,
        topic=topic,
        topic_label=TOPIC_LABELS[topic],
        why_notes=_why_notes(result),
        study_tips=STUDY_TIPS[topic],
        practice_resources=practice_resources_for_topic(topic),
    )


def generate_page_feedback(
    parts: list[QuestionPart],
    results: list[QuestionPartResult],
    client: anthropic.Anthropic | None = None,
) -> list[QuestionFeedback]:
    """Builds feedback for every graded result that lost at least one mark.
    Fully-correct parts are skipped (nothing to explain), as are parts still
    pending a clarification (grading isn't final yet).
    """
    rubric = Rubric(parts)
    feedback = []
    for result in results:
        if result.pending_clarification or result.score >= result.max_score:
            continue
        question_part = rubric.find(result.question, result.part)
        if question_part is None:
            continue
        topic = classify_topic(question_part, client=client)
        feedback.append(build_feedback(result, topic))
    return feedback

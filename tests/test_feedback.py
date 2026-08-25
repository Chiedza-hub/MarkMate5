from unittest.mock import MagicMock, patch

from src.feedback import mapper
from src.feedback.mapper import (
    QuestionFeedback,
    TopicClassification,
    build_feedback,
    classify_topic,
    generate_page_feedback,
)
from src.feedback.topics import STUDY_TIPS, TOPIC_LABELS, SyllabusTopic
from src.grading.grader import QuestionPartResult
from src.grading.semantics import AwardedMark
from src.parsing.marking_scheme_parser import MarkPoint, QuestionPart


def _question_part(question="1", part="(a)"):
    return QuestionPart(
        question=question,
        part=part,
        label=f"{question}{part or ''}",
        answer="0.832",
        marks=[MarkPoint(code="M1", description="correct method")],
        total_marks=2,
    )


def _result(question="1", part="(a)", score=1, max_score=2, pending_clarification=False):
    return QuestionPartResult(
        question=question,
        part=part,
        label=f"{question}{part or ''}",
        marks=[
            AwardedMark(code="M1", awarded=True, justification="method shown correctly"),
            AwardedMark(code="A1", awarded=False, justification="final answer not simplified"),
        ],
        score=score,
        max_score=max_score,
        pending_clarification=pending_clarification,
    )


def test_classify_topic_sends_question_content_and_returns_parsed_topic():
    fake_response = MagicMock()
    fake_response.parsed_output = TopicClassification(topic=SyllabusTopic.NORMAL_DISTRIBUTION)
    fake_client = MagicMock()
    fake_client.messages.parse.return_value = fake_response

    topic = classify_topic(_question_part(), client=fake_client)

    assert topic is SyllabusTopic.NORMAL_DISTRIBUTION
    call_kwargs = fake_client.messages.parse.call_args.kwargs
    assert call_kwargs["output_format"] is TopicClassification
    prompt = call_kwargs["messages"][0]["content"]
    assert "0.832" in prompt
    assert "M1" in prompt


def test_build_feedback_collects_only_unawarded_mark_justifications():
    feedback = build_feedback(_result(), SyllabusTopic.PROBABILITY)

    assert feedback.why_notes == ["final answer not simplified"]
    assert feedback.topic is SyllabusTopic.PROBABILITY
    assert feedback.topic_label == TOPIC_LABELS[SyllabusTopic.PROBABILITY]
    assert feedback.study_tips == STUDY_TIPS[SyllabusTopic.PROBABILITY]
    assert len(feedback.practice_resources) == 2
    assert all(r.url.startswith("https://") for r in feedback.practice_resources)


def test_generate_page_feedback_skips_fully_correct_results():
    parts = [_question_part()]
    results = [_result(score=2, max_score=2)]

    with patch.object(mapper, "classify_topic") as mocked:
        feedback = generate_page_feedback(parts, results)

    assert feedback == []
    mocked.assert_not_called()


def test_generate_page_feedback_skips_pending_clarifications():
    parts = [_question_part()]
    results = [_result(pending_clarification=True)]

    with patch.object(mapper, "classify_topic") as mocked:
        feedback = generate_page_feedback(parts, results)

    assert feedback == []
    mocked.assert_not_called()


def test_generate_page_feedback_builds_feedback_for_lost_marks():
    parts = [_question_part()]
    results = [_result()]

    with patch.object(mapper, "classify_topic", return_value=SyllabusTopic.DISCRETE_RANDOM_VARIABLES):
        feedback = generate_page_feedback(parts, results)

    assert len(feedback) == 1
    assert isinstance(feedback[0], QuestionFeedback)
    assert feedback[0].label == "1(a)"
    assert feedback[0].topic is SyllabusTopic.DISCRETE_RANDOM_VARIABLES


def test_generate_page_feedback_skips_results_with_no_matching_rubric_part():
    parts = [_question_part(question="1", part="(a)")]
    results = [_result(question="9", part="(z)")]

    with patch.object(mapper, "classify_topic") as mocked:
        feedback = generate_page_feedback(parts, results)

    assert feedback == []
    mocked.assert_not_called()

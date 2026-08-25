from src.feedback.practice import practice_resources_for_topic
from src.feedback.topics import SyllabusTopic


def test_practice_resources_returns_both_formats_with_valid_urls():
    resources = practice_resources_for_topic(SyllabusTopic.NORMAL_DISTRIBUTION)

    assert len(resources) == 2
    labels = [r.label for r in resources]
    assert any("Format 1" in label for label in labels)
    assert any("Format 2" in label for label in labels)
    for resource in resources:
        assert resource.url.startswith("https://pastpapers.papacambridge.com/")
        assert resource.url.endswith(".pdf")
        assert " " not in resource.url  # spaces must be percent-encoded


def test_practice_resources_covers_every_syllabus_topic():
    for topic in SyllabusTopic:
        resources = practice_resources_for_topic(topic)
        assert len(resources) == 2

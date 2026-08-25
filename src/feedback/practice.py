"""Practice-problem links for each Paper 5 syllabus topic, sourced from
PapaCambridge's topical past-paper compilations -- the source picked in
PLAN.md's "Resolved in Round 2" section.

These are direct links to PDFs PapaCambridge hosts and compiles themselves;
the backend never downloads, stores, or redistributes a copy. Per PLAN.md's
personal/educational-use-only, no-redistribution posture (PapaCambridge has
no published Terms of Use to check against, so this is the safest available
stance), the app only ever points a student back to PapaCambridge's own
hosted material, and only for the student who requested it.

PapaCambridge publishes two topical compilations per topic -- "Format 1" and
"Format 2" -- with no documented explanation of how they differ (likely
different exam-code eras). Both are surfaced rather than guessing which is
more current. URLs were verified by hand (HTTP 200, content-type PDF)
against pastpapers.papacambridge.com; if PapaCambridge reorganizes this
static mapping will need updating, same as any hardcoded external link.
"""

from urllib.parse import quote

from pydantic import BaseModel

from src.feedback.topics import SyllabusTopic

_BASE_URL = "https://pastpapers.papacambridge.com/directories/CAIE/CAIE-pastpapers/upload"

_TOPIC_FILENAMES: dict[SyllabusTopic, str] = {
    SyllabusTopic.REPRESENTATION_OF_DATA: "Representation of Data",
    SyllabusTopic.PERMUTATIONS_COMBINATIONS: "Permutations and Combinations",
    SyllabusTopic.PROBABILITY: "Probability",
    SyllabusTopic.DISCRETE_RANDOM_VARIABLES: "Discrete Random Variables",
    SyllabusTopic.NORMAL_DISTRIBUTION: "The Normal Distribution",
}

_FORMATS = ("Format 1", "Format 2")


class PracticeResource(BaseModel):
    label: str
    url: str


def practice_resources_for_topic(topic: SyllabusTopic) -> list[PracticeResource]:
    filename = _TOPIC_FILENAMES[topic]
    return [
        PracticeResource(
            label=f"PapaCambridge topical practice questions ({fmt})",
            url=f"{_BASE_URL}/{quote(f'Maths 9709 Paper 5 {fmt} - {filename}.pdf')}",
        )
        for fmt in _FORMATS
    ]

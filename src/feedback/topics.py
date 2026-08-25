"""Cambridge 9709 Paper 5 (Probability & Statistics 1) syllabus topics and
static study-tip content for the feedback layer (MVP step 6 in PLAN.md):
every wrong/partial question part gets mapped to one of these topics so
feedback and study tips can be surfaced against it.

These five are the actual Paper 5 syllabus topics -- verified against both
Cambridge's own syllabus content and PapaCambridge's Paper 5 topical past
papers (which compile practice questions under exactly these five topic
names; see practice.py). An earlier version of this enum mixed in three
Paper 6 (Probability & Statistics 2) topics -- Binomial/Geometric/Poisson,
Sampling & Estimation, Hypothesis Testing -- which can't appear in a Paper 5
script and have no Paper 5 practice material, so they were dropped.
"""

from enum import Enum


class SyllabusTopic(str, Enum):
    REPRESENTATION_OF_DATA = "representation_of_data"
    PERMUTATIONS_COMBINATIONS = "permutations_combinations"
    PROBABILITY = "probability"
    DISCRETE_RANDOM_VARIABLES = "discrete_random_variables"
    NORMAL_DISTRIBUTION = "normal_distribution"


TOPIC_LABELS: dict[SyllabusTopic, str] = {
    SyllabusTopic.REPRESENTATION_OF_DATA: "Representation of Data",
    SyllabusTopic.PERMUTATIONS_COMBINATIONS: "Permutations & Combinations",
    SyllabusTopic.PROBABILITY: "Probability",
    SyllabusTopic.DISCRETE_RANDOM_VARIABLES: "Discrete Random Variables",
    SyllabusTopic.NORMAL_DISTRIBUTION: "Normal Distribution",
}

STUDY_TIPS: dict[SyllabusTopic, list[str]] = {
    SyllabusTopic.REPRESENTATION_OF_DATA: [
        "For grouped data, use mid-interval values for the mean/variance -- and remember class boundaries, not the printed class limits, when finding widths for a histogram.",
        "Histogram bar heights are frequency density (frequency / class width), not frequency -- unequal class widths make this matter.",
        "For a stem-and-leaf diagram or box plot, read the question carefully for whether outliers should be identified using the 1.5 x IQR rule before sketching.",
    ],
    SyllabusTopic.PERMUTATIONS_COMBINATIONS: [
        "Decide arrangement vs selection first: does order matter (permutation) or not (combination)?",
        "Watch for repeated items -- divide by the factorial of each repeated group's size.",
        "For 'at least one' or 'not both' constraints, it's often easier to count the complement and subtract.",
    ],
    SyllabusTopic.PROBABILITY: [
        "Draw a tree diagram or Venn diagram for multi-stage or overlapping events -- it makes conditional probabilities much harder to get wrong.",
        "P(A|B) = P(A and B) / P(B) -- check whether the question gives you P(A and B) directly or expects you to build it from independent/mutually-exclusive assumptions.",
        "Independent means P(A and B) = P(A) x P(B); mutually exclusive means P(A and B) = 0 -- a question can't assume both unless one event has probability 0.",
    ],
    SyllabusTopic.DISCRETE_RANDOM_VARIABLES: [
        "Check probabilities in a distribution table sum to 1 before doing anything else with it.",
        "E(X) and Var(X) = E(X^2) - E(X)^2 are formula-sheet lookups -- practice until they're automatic.",
        "For E(aX+b) and Var(aX+b), remember the variance scales by a^2 and the '+b' drops out entirely.",
    ],
    SyllabusTopic.NORMAL_DISTRIBUTION: [
        "Standardise with Z = (X - mu) / sigma before reading the table -- a wrong sign here flips the whole answer.",
        "Continuity correction is needed only when using Normal to approximate a discrete distribution.",
        "Sketch the curve and shade the required region -- it catches 'wrong tail' mistakes before they cost marks.",
    ],
}

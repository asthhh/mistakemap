"""The fixed vocabulary MistakeMap works with: SAT sections, domains and error types."""

SECTIONS = {
    "math": "Math",
    "rw": "Reading & Writing",
}

# The eight content domains of the digital SAT, grouped by section.
DOMAINS = {
    "algebra": ("math", "Algebra"),
    "advanced_math": ("math", "Advanced Math"),
    "data_analysis": ("math", "Problem-Solving & Data Analysis"),
    "geometry_trig": ("math", "Geometry & Trigonometry"),
    "craft_structure": ("rw", "Craft & Structure"),
    "info_ideas": ("rw", "Information & Ideas"),
    "conventions": ("rw", "Standard English Conventions"),
    "expression": ("rw", "Expression of Ideas"),
}

ERROR_TYPES = {
    "careless": {
        "label": "Careless slip",
        "meaning": "You knew the method but made a small execution error (arithmetic, sign, copying).",
        "tip": "Before you lock in an answer, redo only the last step and check signs and units.",
    },
    "misread": {
        "label": "Misread question",
        "meaning": "You answered a different question than the one asked (for example x instead of 2x).",
        "tip": "Underline exactly what the question asks for and re-read it before choosing.",
    },
    "concept_gap": {
        "label": "Concept gap",
        "meaning": "The rule or idea behind this question is not solid yet.",
        "tip": "Review the core rule for {domain}, then solve three similar questions in a row.",
    },
    "trap_answer": {
        "label": "Trap answer",
        "meaning": "You picked a tempting distractor that looks right at first glance.",
        "tip": "Eliminate each wrong choice with a concrete reason instead of picking the first that sounds right.",
    },
    "time_pressure": {
        "label": "Time pressure",
        "meaning": "You spent too long and rushed, or ran out of time.",
        "tip": "Set a 90-second limit: if you are stuck, mark it, move on and come back later.",
    },
}


def domain_label(domain: str) -> str:
    return DOMAINS[domain][1] if domain in DOMAINS else "this topic"


def tip_for(error_type: str, domain: str) -> str:
    return ERROR_TYPES[error_type]["tip"].format(domain=domain_label(domain))

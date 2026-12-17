"""Spaced repetition: when should a mistake come back for review?

A new mistake comes back after 1 day. Each time the student gets it right,
the gap grows (1 -> 3 -> 7 -> 14 days). After the last step it counts as
mastered. Getting it wrong sends it back to the start.
"""

from dataclasses import dataclass
from datetime import date, timedelta

INTERVALS = (1, 3, 7, 14)


@dataclass(frozen=True)
class ReviewState:
    stage: int  # index into INTERVALS of the gap that was just scheduled
    due: date | None  # None once mastered
    mastered: bool
    lapses: int


def first_review(today: date) -> ReviewState:
    return ReviewState(stage=0, due=today + timedelta(days=INTERVALS[0]), mastered=False, lapses=0)


def after_review(state: ReviewState, got_it: bool, today: date) -> ReviewState:
    if state.mastered:
        return state
    if not got_it:
        return ReviewState(stage=0, due=today + timedelta(days=INTERVALS[0]),
                           mastered=False, lapses=state.lapses + 1)
    next_stage = state.stage + 1
    if next_stage >= len(INTERVALS):
        return ReviewState(stage=next_stage, due=None, mastered=True, lapses=state.lapses)
    return ReviewState(stage=next_stage, due=today + timedelta(days=INTERVALS[next_stage]),
                       mastered=False, lapses=state.lapses)

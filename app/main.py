"""MistakeMap API: log SAT mistakes, learn why they happened, review them until mastered."""

import re
from collections import Counter
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from . import db
from .classifier import classify_with_rules, diagnose
from .scheduler import ReviewState, after_review, first_review
from .taxonomy import DOMAINS, ERROR_TYPES, SECTIONS, domain_label, tip_for

STATIC_DIR = Path(__file__).parent / "static"
STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="MistakeMap", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def today() -> date:
    return date.today()


def student(x_student_id: str | None) -> str:
    """Students are anonymous: the browser makes a random ID and sends it in a header."""
    if not x_student_id or not STUDENT_ID_RE.fullmatch(x_student_id):
        raise HTTPException(status_code=400, detail="Missing or invalid X-Student-Id header")
    return x_student_id


# ---------------------------------------------------------------- models

class MistakeIn(BaseModel):
    section: Literal["math", "rw"]
    domain: str | None = None
    question: str = Field(min_length=3, max_length=2000)
    my_answer: str = Field(min_length=1, max_length=200)
    correct_answer: str = Field(min_length=1, max_length=200)
    time_spent_sec: int | None = Field(default=None, ge=0, le=3600)
    confidence: Literal["sure", "unsure", "guess"] | None = None

    @model_validator(mode="after")
    def _check(self):
        self.question, self.my_answer, self.correct_answer = (
            self.question.strip(), self.my_answer.strip(), self.correct_answer.strip())
        if self.domain is not None:
            if self.domain not in DOMAINS or DOMAINS[self.domain][0] != self.section:
                raise ValueError("domain does not belong to this section")
        if self.my_answer.lower() == self.correct_answer.lower():
            raise ValueError("your answer matches the correct answer, so this is not a mistake")
        return self


class ReviewIn(BaseModel):
    got_it: bool


def to_dict(row) -> dict:
    d = dict(row)
    d.pop("student_id", None)
    d["mastered"] = bool(d["mastered"])
    d["error_label"] = ERROR_TYPES[d["error_type"]]["label"]
    d["domain_label"] = domain_label(d["domain"])
    d["section_label"] = SECTIONS[d["section"]]
    return d


def save_mistake(conn, sid: str, m: MistakeIn, error_type: str, domain: str, explanation: str,
                 tip: str, source: str, due: date | None = None) -> int:
    state = first_review(today())
    cur = conn.execute(
        """INSERT INTO mistakes (student_id, created_at, section, domain, question, my_answer,
               correct_answer, time_spent_sec, confidence, error_type, explanation, tip,
               classified_by, stage, due_date)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (sid, datetime.now(timezone.utc).isoformat(timespec="seconds"), m.section, domain, m.question,
         m.my_answer, m.correct_answer, m.time_spent_sec, m.confidence, error_type, explanation, tip,
         source, state.stage, (due or state.due).isoformat()),
    )
    return cur.lastrowid


# ---------------------------------------------------------------- routes

@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/meta")
def meta():
    return {
        "sections": SECTIONS,
        "domains": {k: {"section": s, "label": label} for k, (s, label) in DOMAINS.items()},
        "error_types": {k: {"label": v["label"], "meaning": v["meaning"]} for k, v in ERROR_TYPES.items()},
    }


@app.post("/api/mistakes", status_code=201)
def add_mistake(m: MistakeIn, x_student_id: str | None = Header(default=None)):
    sid = student(x_student_id)
    d = diagnose(m.section, m.domain, m.question, m.my_answer, m.correct_answer,
                 m.time_spent_sec, m.confidence)
    with db.connect() as conn:
        new_id = save_mistake(conn, sid, m, d.error_type, d.domain, d.explanation, d.tip, d.source)
        row = conn.execute("SELECT * FROM mistakes WHERE id = ?", (new_id,)).fetchone()
    return to_dict(row)


@app.get("/api/mistakes")
def list_mistakes(status: Literal["active", "mastered", "all"] = Query(default="all"),
                  x_student_id: str | None = Header(default=None)):
    sid = student(x_student_id)
    sql = "SELECT * FROM mistakes WHERE student_id = ?"
    if status == "active":
        sql += " AND mastered = 0"
    elif status == "mastered":
        sql += " AND mastered = 1"
    with db.connect() as conn:
        rows = conn.execute(sql + " ORDER BY id DESC", (sid,)).fetchall()
    return [to_dict(r) for r in rows]


@app.delete("/api/mistakes/{mistake_id}", status_code=204)
def delete_mistake(mistake_id: int, x_student_id: str | None = Header(default=None)):
    sid = student(x_student_id)
    with db.connect() as conn:
        cur = conn.execute("DELETE FROM mistakes WHERE id = ? AND student_id = ?", (mistake_id, sid))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Mistake not found")


@app.get("/api/reviews/due")
def due_reviews(x_student_id: str | None = Header(default=None)):
    sid = student(x_student_id)
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM mistakes WHERE student_id = ? AND mastered = 0 AND due_date <= ? "
            "ORDER BY due_date, id", (sid, today().isoformat())).fetchall()
    return [to_dict(r) for r in rows]


@app.post("/api/reviews/{mistake_id}")
def review(mistake_id: int, body: ReviewIn, x_student_id: str | None = Header(default=None)):
    sid = student(x_student_id)
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM mistakes WHERE id = ? AND student_id = ?",
                           (mistake_id, sid)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Mistake not found")
        state = ReviewState(stage=row["stage"],
                            due=date.fromisoformat(row["due_date"]) if row["due_date"] else None,
                            mastered=bool(row["mastered"]), lapses=row["lapses"])
        new = after_review(state, body.got_it, today())
        conn.execute(
            "UPDATE mistakes SET stage = ?, due_date = ?, mastered = ?, lapses = ?, reviews = reviews + 1 "
            "WHERE id = ?",
            (new.stage, new.due.isoformat() if new.due else None, int(new.mastered), new.lapses, mistake_id))
        row = conn.execute("SELECT * FROM mistakes WHERE id = ?", (mistake_id,)).fetchone()
    return to_dict(row)


@app.get("/api/stats")
def stats(x_student_id: str | None = Header(default=None)):
    sid = student(x_student_id)
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM mistakes WHERE student_id = ?", (sid,)).fetchall()
    t = today().isoformat()
    active = [r for r in rows if not r["mastered"]]
    type_counts = Counter(r["error_type"] for r in active)

    by_domain = []
    for key, (section, label) in DOMAINS.items():
        mine = [r for r in rows if r["domain"] == key]
        open_ = sum(1 for r in mine if not r["mastered"])
        lapses = sum(r["lapses"] for r in mine)
        by_domain.append({"domain": key, "label": label, "section": section, "total": len(mine),
                          "active": open_, "lapses": lapses, "weakness": open_ + 2 * lapses})

    if not rows:
        insight = "Log your first mistake to see where your points are leaking."
    elif not active:
        insight = "Every logged mistake is mastered. Log new ones from your next practice test."
    else:
        top_type = type_counts.most_common(1)[0][0]
        top_domain = max(by_domain, key=lambda d: (d["weakness"], d["active"]))
        insight = (f"Your biggest leak right now: {ERROR_TYPES[top_type]['label'].lower()} mistakes, "
                   f"and your weakest domain is {top_domain['label']}. "
                   f"{tip_for(top_type, top_domain['domain'])}")

    return {
        "total": len(rows),
        "active": len(active),
        "mastered": len(rows) - len(active),
        "due_today": sum(1 for r in active if r["due_date"] and r["due_date"] <= t),
        "reviews_done": sum(r["reviews"] for r in rows),
        "by_type": [{"type": k, "label": v["label"], "count": type_counts.get(k, 0)}
                    for k, v in ERROR_TYPES.items()],
        "by_domain": by_domain,
        "insight": insight,
    }


DEMO = [
    ("math", "algebra", "If 3x + 7 = 22, what is the value of 6x?", "5", "30", 60, "sure"),
    ("math", "advanced_math", "What is the positive solution of x^2 - 5x - 14 = 0?", "-7", "7", 80, "sure"),
    ("math", "data_analysis", "A $40 jacket is discounted 15%. What is the sale price in dollars?", "6", "34", 70, "unsure"),
    ("math", "geometry_trig", "A circle has radius 6. What is its area in terms of pi?", "12pi", "36pi", 95, "guess"),
    ("math", "algebra", "What is the slope of the line through (2, 3) and (6, 11)?", "1/2", "2", 175, "unsure"),
    ("rw", "conventions", "Choose the correct punctuation: The results were clear__ the hypothesis failed.", "B", "C", 40, "sure"),
    ("rw", "craft_structure", "As used in the text, what does 'novel' most nearly mean?", "A", "D", 50, "guess"),
    ("rw", "info_ideas", "Which quotation from the poem best supports the student's claim?", "C", "A", 140, "unsure"),
]


@app.post("/api/demo", status_code=201)
def load_demo(x_student_id: str | None = Header(default=None)):
    """Fill the notebook with sample mistakes (due today) so a new visitor can try every feature."""
    sid = student(x_student_id)
    created = 0
    with db.connect() as conn:
        for section, domain, q, mine, right, secs, conf in DEMO:
            m = MistakeIn(section=section, domain=domain, question=q, my_answer=mine,
                          correct_answer=right, time_spent_sec=secs, confidence=conf)
            d = classify_with_rules(section, domain, q, mine, right, secs, conf)
            save_mistake(conn, sid, m, d.error_type, d.domain, d.explanation, d.tip, "demo", due=today())
            created += 1
    return {"created": created}

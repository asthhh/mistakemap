# MistakeMap 🎯

**An SAT mistake notebook that tells you *why* you got a question wrong, then brings it back until you master it.**

Built for **Ryze Hacks 2026**, track **AI in Education** (with Student Wellbeing & Productivity).

---

## The problem

Students preparing for the SAT solve hundreds of practice questions, check the answer, and move on.
The same mistakes keep coming back on test day, because nobody asks *why* the question was missed.

I saw this first-hand while teaching SAT Math to students at an American Corner. Most lost points were
not "I don't know this topic". They were careless slips, misread questions and tempting trap answers:
habits that more practice alone does not fix.

## What MistakeMap does

1. **Log a mistake.** Paste the question, your answer, the correct answer and, optionally, how long you spent and how sure you were.
2. **Get a diagnosis.** MistakeMap sorts the mistake into one of five types and gives one concrete fix:

   | Type | What it means |
   |---|---|
   | Careless slip | You knew the method but made a small error (sign, arithmetic, copying). |
   | Misread question | You answered a different question (x instead of 6x). |
   | Concept gap | The underlying rule is not solid yet. |
   | Trap answer | You picked a tempting distractor. |
   | Time pressure | You spent too long and rushed. |

3. **Review on a schedule.** Every mistake comes back after **1, 3, 7 and 14 days** (spaced repetition).
   Get it right and the gap grows. Miss it again and the cycle restarts.
4. **See your weak-spot map** across all **8 digital-SAT domains**, plus a chart of *why* you lose points.

Try it instantly with **"Try it with sample mistakes"**: no sign-up needed.

## How the diagnosis works

- **With AI:** if `GEMINI_API_KEY` is set, the mistake is sent to Google Gemini with a strict prompt.
  The model must answer in JSON with one of the five error types and one of the section's domains.
  Any invalid answer is rejected.
- **Without AI (fallback):** transparent rules run instead, so the app always works, even offline:
  - well over the SAT time budget → *time pressure*
  - answer off by a small whole factor (5 vs 30) → *misread question*
  - answer within 10% or opposite sign → *careless slip*
  - wrong while feeling "sure" → *trap answer*
  - otherwise → *concept gap*

Each diagnosis shows whether it came from AI or from the rules.

## Tech

- **Backend:** Python, FastAPI, SQLite
- **Frontend:** plain HTML, CSS and JavaScript (no build step), responsive, keyboard-navigable, dark-mode aware
- **AI:** Google Gemini API (optional)
- **Tests:** pytest (24 tests: scheduler, rules, mocked AI responses, full API flows)

```
app/
  main.py        API routes and stats
  classifier.py  AI diagnosis + rule-based fallback
  scheduler.py   spaced-repetition logic
  taxonomy.py    SAT sections, domains, error types
  db.py          SQLite storage
  static/        the web app
tests/
```

## Run it locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000

Optional AI: copy `.env.example` values into your environment (never commit your key):

```bash
# Windows PowerShell
$env:GEMINI_API_KEY="your-key"
# macOS/Linux
export GEMINI_API_KEY="your-key"
```

Run tests:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## API

| Method | Path | What it does |
|---|---|---|
| POST | `/api/mistakes` | Log and diagnose a mistake |
| GET | `/api/mistakes?status=all\|active\|mastered` | List the notebook |
| DELETE | `/api/mistakes/{id}` | Delete a mistake |
| GET | `/api/reviews/due` | Mistakes due for review today |
| POST | `/api/reviews/{id}` | Record a review: `{"got_it": true}` |
| GET | `/api/stats` | Counts, weak-spot map data and insight |
| POST | `/api/demo` | Load sample mistakes |

Every request carries an anonymous `X-Student-Id` header that the browser generates.

## Privacy

No accounts and no personal data. The browser creates a random ID, and each student sees only their own notebook.
No API keys are stored in the repository.

## Tools and AI used

- Google **Gemini API** for mistake diagnosis (optional at runtime).
- **Claude** (Anthropic) as an AI coding assistant while building the project.
  I reviewed, tested and can explain every part of the code.

## What's next

- Photo upload of a question (OCR) instead of typing
- Export the notebook as a printable "my traps" sheet before test day
- Teacher view: a class-wide map of the most common mistake types

## License

MIT

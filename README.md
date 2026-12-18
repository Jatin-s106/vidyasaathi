# 📘 VidyaSaathi — Free AI Study Buddy

**SDG 4 · Quality Education** — an AI tutor that gives every student a free, personalised,
bilingual (English + हिंदी) learning companion on any phone or laptop.

> Capstone project for the *Artificial Intelligence* program (Lenovo × Bharat Cares / Skill India).

## The problem
Millions of Indian students, especially in rural and low-income homes, cannot afford private
tuition. They get one-size-fits-all teaching, little feedback, and no way to know *what to study
next*. Most good learning apps are paid, English-only or need fast internet.

## What VidyaSaathi does
| Feature | How it works |
|---|---|
| 💬 **Chatbot tutor** | Ask any question in English or हिंदी. NLP (TF-IDF retrieval) finds the right topic and explains it simply, with an example, a memory tip or a detailed version. |
| 🌐 **Bilingual** | One tap switches explanations to हिंदी. Devanagari questions also work. |
| 📝 **Adaptive practice** | Quiz difficulty (Easy / Medium / Challenge) follows your mastery score. |
| 🎯 **Smart recommendations** | Suggests the next topic and respects prerequisites (e.g. Fractions before Percentages). |
| 📊 **Progress dashboard** | Level, XP, day streak, accuracy, per-topic mastery and badges. |
| 📚 **Topic library** | 12 topics across Mathematics, Science and AI & Computing. |
| 🔒 **Private & light** | No login, no tracking. Learner data stays in a local SQLite file. Works on low bandwidth (no external APIs, no heavy JS). |

## Tech stack
* **Python 3.10+**, **Flask** (web server + JSON API)
* **scikit-learn** — TF-IDF vectoriser + cosine similarity (NLP retrieval)
* **SQLite** — learner profile, mastery, history
* **HTML / CSS / vanilla JavaScript** — mobile-first single-page UI
* **unittest** — 18 automated tests · **Playwright** — real screenshots of the running app

## Run it
```bash
git clone https://github.com/Jatin-s106/vidyasaathi.git
cd vidyasaathi
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open **http://127.0.0.1:5000** (on a phone on the same Wi-Fi, run with `host="0.0.0.0"` in `app.py`).

## Test & evaluate
```bash
python -m unittest discover -s tests -v     # 18 tests
python evaluate.py                          # topic-matching accuracy
python tools/take_screenshots.py            # regenerate docs/screenshots (app must be running)
```

### Evaluation results (honest numbers)
| Query set | Size | Correct topic ranked #1 |
|---|---|---|
| Development set (used while tuning) | 48 | 100 % |
| **Held-out set (written after tuning)** | 24 | **79.2 %** (top-3: 91.7 %) |
| Out-of-scope questions correctly rejected | 12 | 66.7 % |

The held-out figure is the realistic one. Known weaknesses: very short or maths-only queries
(e.g. "2/3 times 3/4"), and a few off-topic questions that share words with a topic.

## Project structure
```
app.py                  Flask routes (/api/chat, /api/quiz, /api/answer, /api/progress, ...)
tutor.py                KnowledgeBase (TF-IDF) · Store (SQLite) · AdaptiveEngine · Tutor
data/knowledge_base.json  12 topics: explanations, examples, tips, Hindi text, 36 quiz questions
templates/ static/      UI (index.html, style.css, app.js)
tests/test_tutor.py     unit + API tests
evaluate.py             retrieval evaluation (dev / held-out / out-of-scope)
tools/take_screenshots.py  drives the real app in headless Chrome
docs/screenshots/       proof-of-work screenshots
```

## How the AI works
1. **Understanding** — the question is normalised (e.g. `15%` → `15 percent`) and converted to a TF-IDF
   vector (English + Devanagari tokens, 1–2 word n-grams). Cosine similarity against every
   explanation / example / quiz text of every topic gives a score; the best topic above a
   threshold (0.12) wins. Below the threshold the bot says it is unsure and offers the closest topics.
2. **Intent** — rules detect greeting, quiz, progress, recommendation, example, detail, tip and
   language requests, and remember the last topic so follow-ups like "give an example" work.
3. **Adaptive learning** — mastery `m ∈ [0,1]` per topic. Correct answer:
   `m ← m + α(1−m)` with `α = 0.30/0.35/0.40` for Easy/Medium/Challenge; wrong answer: `m ← 0.75·m`.
   Difficulty = Easy if `m<0.35`, Medium if `m<0.65`, else Challenge. A topic is *mastered* at `m ≥ 0.70`.
4. **Recommendation** — unmastered topics whose prerequisites are ≥ 0.5 mastery, started topics first,
   lowest mastery first.

## Limitations
* Answers come from a curated knowledge base (12 topics), not a generative model — so they are
  accurate but limited in scope.
* Hindi support is Devanagari input/output; romanised Hindi ("kaise jodte hain") is not understood yet.
* The retrieval model is classical TF-IDF; it does not understand meaning the way a Transformer does.

## Future scope
* Add more subjects and the full NCERT syllabus; teacher dashboard for classes.
* Replace TF-IDF with multilingual sentence embeddings or an LLM with retrieval, and add more Indian languages.
* Voice input/output, WhatsApp / Botpress channel and an installable offline PWA.
* Teacher-reviewed content, parent reports and certificates for completed learning paths.

## License
MIT — free for schools, NGOs and students. See `LICENSE`.

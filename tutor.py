"""VidyaSaathi - core AI tutor engine.

Components
----------
KnowledgeBase   : loads the curriculum and does TF-IDF semantic retrieval (NLP).
Store           : SQLite storage of learner profile, mastery and history.
AdaptiveEngine  : mastery tracking, adaptive difficulty, topic recommendation.
Tutor           : intent detection + conversation logic that ties everything together.
"""
import json
import os
import random
import re
import sqlite3
import warnings
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

warnings.filterwarnings("ignore", category=UserWarning)

BASE_DIR = Path(__file__).parent
KB_PATH = BASE_DIR / "data" / "knowledge_base.json"
DB_PATH = os.environ.get("VIDYA_DB", str(BASE_DIR / "data" / "vidyasaathi.db"))

# English words and Devanagari (Hindi) words are both valid tokens.
TOKEN_PATTERN = r"(?u)[\w\u0900-\u097F]{2,}|\b[xy]\b"   # also keep the algebra letters x and y
EXTRA_STOP = ["today", "work", "works", "does", "use", "used", "like", "make", "makes"]
MATCH_THRESHOLD = 0.12      # minimum similarity to accept a topic match
MASTERED = 0.70             # mastery score at which a topic counts as "mastered"


# --------------------------------------------------------------------------
# Knowledge base + retrieval
# --------------------------------------------------------------------------
def normalise(text):
    """Lower-case and spell out symbols so "15%" and "percent" match each other."""
    text = text.lower().replace("%", " percent ")
    return re.sub(r"\s+", " ", text)


class KnowledgeBase:
    def __init__(self, path=KB_PATH):
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        self.subjects = raw["subjects"]
        self.topics = {t["id"]: t for t in raw["topics"]}
        self.order = [t["id"] for t in raw["topics"]]
        self._build_index()

    def _build_index(self):
        self.doc_topic, docs = [], []
        for tid in self.order:
            t = self.topics[tid]
            head = f"{t['title']} {t['keywords']} {t['keywords']} {t['keywords_hi']}"
            for kind in ("simple", "detailed", "example", "tip", "hindi"):
                self.doc_topic.append(tid)
                docs.append(normalise(f"{head} {t[kind]}"))
            for q in t["questions"]:
                self.doc_topic.append(tid)
                docs.append(normalise(f"{head} {q['q']} {q['explain']}"))
        self.vectorizer = TfidfVectorizer(
            token_pattern=TOKEN_PATTERN, ngram_range=(1, 2),
            sublinear_tf=True, lowercase=True,
            stop_words=sorted(ENGLISH_STOP_WORDS.union(EXTRA_STOP)))
        self.matrix = self.vectorizer.fit_transform(docs)

    def search(self, query, top_k=3):
        """Return [(topic_id, score)] best first. Score combines TF-IDF cosine
        similarity with a small boost when a topic keyword appears verbatim."""
        q = normalise(query)
        vec = self.vectorizer.transform([q])
        sims = cosine_similarity(vec, self.matrix).ravel()
        best = {}
        for tid, s in zip(self.doc_topic, sims):
            if s > best.get(tid, 0):
                best[tid] = s
        for tid in self.order:
            t = self.topics[tid]
            title = t["title"].lower().rstrip("?")
            if title in q:
                best[tid] = best.get(tid, 0) + 0.35
            for kw in t["keywords_hi"].split():
                if kw in query:
                    best[tid] = best.get(tid, 0) + 0.30
        ranked = sorted(best.items(), key=lambda x: -x[1])
        return [(t, round(float(s), 3)) for t, s in ranked[:top_k]]

    def best_topic(self, query):
        res = self.search(query, 1)
        if res and res[0][1] >= MATCH_THRESHOLD:
            return res[0][0]
        return None


# --------------------------------------------------------------------------
# Persistent storage
# --------------------------------------------------------------------------
class Store:
    def __init__(self, path=None):
        self.path = path or os.environ.get("VIDYA_DB", DB_PATH)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS users(
              id TEXT PRIMARY KEY, name TEXT DEFAULT 'Learner', lang TEXT DEFAULT 'en',
              last_topic TEXT, xp INTEGER DEFAULT 0, streak INTEGER DEFAULT 0,
              last_active TEXT, best_streak INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS progress(
              user_id TEXT, topic_id TEXT, mastery REAL DEFAULT 0,
              attempts INTEGER DEFAULT 0, correct INTEGER DEFAULT 0,
              PRIMARY KEY(user_id, topic_id));
            CREATE TABLE IF NOT EXISTS history(
              id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, qid TEXT,
              correct INTEGER, ts TEXT DEFAULT CURRENT_TIMESTAMP);
            """)

    @contextmanager
    def _conn(self):
        """Open a connection, commit on success, and always close it."""
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    def get_user(self, uid):
        with self._conn() as c:
            row = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            if row is None:
                c.execute("INSERT INTO users(id) VALUES(?)", (uid,))
                row = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            return dict(row)

    def update_user(self, uid, **fields):
        self.get_user(uid)
        if not fields:
            return
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._conn() as c:
            c.execute(f"UPDATE users SET {cols} WHERE id=?", (*fields.values(), uid))

    def get_progress(self, uid):
        with self._conn() as c:
            rows = c.execute("SELECT * FROM progress WHERE user_id=?", (uid,)).fetchall()
        return {r["topic_id"]: dict(r) for r in rows}

    def set_progress(self, uid, topic, mastery, attempts, correct):
        with self._conn() as c:
            c.execute("""INSERT INTO progress(user_id, topic_id, mastery, attempts, correct)
                         VALUES(?,?,?,?,?)
                         ON CONFLICT(user_id, topic_id) DO UPDATE SET
                         mastery=excluded.mastery, attempts=excluded.attempts,
                         correct=excluded.correct""",
                      (uid, topic, mastery, attempts, correct))

    def add_history(self, uid, qid, correct):
        with self._conn() as c:
            c.execute("INSERT INTO history(user_id, qid, correct) VALUES(?,?,?)",
                      (uid, qid, int(correct)))

    def recent_qids(self, uid, n=6):
        with self._conn() as c:
            rows = c.execute("SELECT qid FROM history WHERE user_id=? ORDER BY id DESC LIMIT ?",
                             (uid, n)).fetchall()
        return [r["qid"] for r in rows]


# --------------------------------------------------------------------------
# Adaptive learning engine
# --------------------------------------------------------------------------
def level_for_mastery(m):
    """Pick question difficulty (1 easy .. 3 hard) from the mastery score."""
    if m < 0.35:
        return 1
    if m < 0.65:
        return 2
    return 3


def update_mastery(old, correct, level):
    """Exponential-moving-average style update. Harder questions give bigger gains."""
    if correct:
        alpha = 0.25 + 0.05 * level          # 0.30 / 0.35 / 0.40
        return round(old + alpha * (1 - old), 4)
    return round(old * 0.75, 4)


class AdaptiveEngine:
    def __init__(self, kb, store):
        self.kb, self.store = kb, store

    def next_question(self, uid, topic_id):
        prog = self.store.get_progress(uid).get(topic_id, {})
        mastery = prog.get("mastery", 0.0)
        want = level_for_mastery(mastery)
        recent = set(self.store.recent_qids(uid))
        qs = self.kb.topics[topic_id]["questions"]
        indexed = [(i, q) for i, q in enumerate(qs)]
        # Prefer a question not asked recently, but never jump more than one
        # difficulty level away from what the learner is ready for.
        fresh = [(i, q) for i, q in indexed
                 if f"{topic_id}:{i}" not in recent and abs(q["level"] - want) <= 1]
        pool = fresh or indexed
        pool.sort(key=lambda iq: (abs(iq[1]["level"] - want), random.random()))
        i, q = pool[0]
        options = q["options"][:]
        random.shuffle(options)
        return {"qid": f"{topic_id}:{i}", "topic": topic_id,
                "topic_title": self.kb.topics[topic_id]["title"],
                "level": q["level"], "question": q["q"], "options": options,
                "mastery": mastery}

    def check_answer(self, uid, qid, choice):
        topic_id, idx = qid.split(":")
        q = self.kb.topics[topic_id]["questions"][int(idx)]
        correct = (choice == q["answer"])
        prog = self.store.get_progress(uid).get(topic_id, {})
        old = prog.get("mastery", 0.0)
        new = update_mastery(old, correct, q["level"])
        self.store.set_progress(uid, topic_id, new, prog.get("attempts", 0) + 1,
                                prog.get("correct", 0) + int(correct))
        self.store.add_history(uid, qid, correct)
        xp_gain = {1: 10, 2: 15, 3: 20}[q["level"]] if correct else 2
        user = self.store.get_user(uid)
        streak, best = self._touch_streak(user)
        self.store.update_user(uid, xp=user["xp"] + xp_gain, streak=streak,
                               best_streak=best, last_active=date.today().isoformat(),
                               last_topic=topic_id)
        return {"correct": correct, "answer": q["answer"], "explain": q["explain"],
                "mastery": new, "old_mastery": old, "xp_gain": xp_gain,
                "newly_mastered": old < MASTERED <= new, "topic": topic_id,
                "topic_title": self.kb.topics[topic_id]["title"]}

    @staticmethod
    def _touch_streak(user, today=None):
        today = today or date.today()
        last = user.get("last_active")
        streak = user.get("streak") or 0
        if last == today.isoformat():
            pass
        elif last == (today - timedelta(days=1)).isoformat():
            streak += 1
        else:
            streak = 1
        return streak, max(streak, user.get("best_streak") or 0)

    def recommend(self, uid):
        """Return (topic_id, reason) for the best next topic, or (None, message)."""
        prog = self.store.get_progress(uid)
        m = lambda t: prog.get(t, {}).get("mastery", 0.0)
        candidates = []
        for tid in self.kb.order:
            if m(tid) >= MASTERED:
                continue
            weak = [p for p in self.kb.topics[tid]["prerequisites"] if m(p) < 0.5]
            if weak:
                continue            # learn the prerequisite first
            started = tid in prog and prog[tid]["attempts"] > 0
            candidates.append((0 if started else 1, m(tid), self.kb.order.index(tid), tid))
        if not candidates:
            return None, "You have mastered every topic. Amazing work!"
        candidates.sort()
        _, mastery, _, tid = candidates[0]
        title = self.kb.topics[tid]["title"]
        if tid in prog and prog[tid]["attempts"] > 0:
            return tid, f"You are at {int(mastery * 100)}% in {title}. A little more practice will lock it in."
        pre = self.kb.topics[tid]["prerequisites"]
        if pre:
            return tid, f"You are ready for {title}, because you have a good base in {self.kb.topics[pre[0]]['title']}."
        return tid, f"{title} is a great place to start."

    def badges(self, uid):
        prog = self.store.get_progress(uid)
        user = self.store.get_user(uid)
        out = []
        total = sum(p["attempts"] for p in prog.values())
        if total >= 1:
            out.append({"icon": "🌱", "name": "First Step", "desc": "Answered your first question"})
        if sum(1 for p in prog.values() if p["attempts"] > 0) >= 4:
            out.append({"icon": "🧭", "name": "Explorer", "desc": "Practised 4 different topics"})
        if any(p["mastery"] >= MASTERED for p in prog.values()):
            out.append({"icon": "🏅", "name": "Topic Master", "desc": "Mastered a topic"})
        if (user.get("best_streak") or 0) >= 3:
            out.append({"icon": "🔥", "name": "On Fire", "desc": "3-day learning streak"})
        if total >= 20:
            out.append({"icon": "🚀", "name": "Dedicated", "desc": "Answered 20 questions"})
        return out

    def summary(self, uid):
        user = self.store.get_user(uid)
        prog = self.store.get_progress(uid)
        topics = []
        for tid in self.kb.order:
            t = self.kb.topics[tid]
            p = prog.get(tid, {"mastery": 0.0, "attempts": 0, "correct": 0})
            topics.append({"id": tid, "title": t["title"], "subject": t["subject"],
                           "mastery": p["mastery"], "attempts": p["attempts"],
                           "correct": p["correct"]})
        rec_id, rec_reason = self.recommend(uid)
        total = sum(t["attempts"] for t in topics)
        right = sum(t["correct"] for t in topics)
        return {"name": user["name"], "lang": user["lang"], "xp": user["xp"],
                "level": 1 + user["xp"] // 100, "streak": user["streak"],
                "mastered": sum(1 for t in topics if t["mastery"] >= MASTERED),
                "total_topics": len(topics),
                "accuracy": round(100 * right / total) if total else 0,
                "answered": total, "topics": topics,
                "recommendation": {"topic": rec_id,
                                   "title": self.kb.topics[rec_id]["title"] if rec_id else None,
                                   "reason": rec_reason},
                "badges": self.badges(uid)}


# --------------------------------------------------------------------------
# Conversation logic
# --------------------------------------------------------------------------
GREET = re.compile(r"^\s*(hi+|hello+|hey+|namaste|नमस्ते|good (morning|afternoon|evening))\b|^\s*नमस्ते", re.I)
RE_QUIZ = re.compile(r"\b(quiz|test me|practice|practise|question me|mcq|ask me|assess)\b|क्विज़|क्विज|प्रश्न पूछ|अभ्यास", re.I)
RE_PROGRESS = re.compile(r"\b(progress|my score|how am i doing|my level|my xp|streak|report card|dashboard)\b|प्रगति", re.I)
RE_RECOMMEND = re.compile(r"\b(recommend|what should i (study|learn)|what next|what now|suggest|next topic|study plan)\b|आगे क्या|क्या पढ़ूँ|क्या पढूं", re.I)
RE_TOPICS = re.compile(r"\b(topics|what can you teach|syllabus|subjects|menu|help|what can you do)\b", re.I)
RE_EXAMPLE = re.compile(r"\b(example|for instance|real life)\b|उदाहरण", re.I)
RE_DETAIL = re.compile(r"\b(detail|detailed|in depth|elaborate|deeper|advanced|more|explain more|formula)\b|विस्तार", re.I)
RE_HINDI = re.compile(r"in hindi|hindi (me|mein|mai)|हिंदी|हिन्दी", re.I)
RE_ENGLISH = re.compile(r"in english|english (me|mein)|अंग्रेज़ी|अंग्रेजी", re.I)
RE_TIP = re.compile(r"\b(tip|trick|remember|shortcut|mnemonic)\b", re.I)
RE_THANKS = re.compile(r"\b(thanks|thank you|thx)\b|धन्यवाद|शुक्रिया", re.I)


class Tutor:
    def __init__(self, kb=None, store=None):
        self.kb = kb or KnowledgeBase()
        self.store = store or Store()
        self.engine = AdaptiveEngine(self.kb, self.store)

    # ---- helpers --------------------------------------------------------
    def _chips_for(self, tid):
        t = self.kb.topics[tid]
        chips = ["Show an example", "Explain in detail", "हिंदी में बताओ", f"Quiz me on {t['title']}"]
        return chips

    def _explain(self, user, tid, mode="simple", lang=None):
        t = self.kb.topics[tid]
        lang = lang or user["lang"]
        subj = self.kb.subjects[t["subject"]]["icon"]
        head = f"{subj} **{t['title']}** · {t['subject']}"
        if mode == "example":
            body = f"💡 **Example**\n{t['example']}"
        elif mode == "tip":
            body = f"✨ **Memory tip**\n{t['tip']}"
        elif mode == "detail":
            body = f"{t['detailed']}"
        elif lang == "hi":
            body = t["hindi"]
        else:
            body = t["simple"]
        if mode == "simple" and lang != "hi":
            body += f"\n\n💡 **Example:** {t['example']}"
        text = f"{head}\n\n{body}"
        pre = t["prerequisites"]
        if mode == "simple" and pre:
            text += f"\n\n📚 Good to know first: {', '.join(self.kb.topics[p]['title'] for p in pre)}."
        self.store.update_user(user["id"], last_topic=tid)
        return {"type": "explain", "topic": tid, "text": text, "suggestions": self._chips_for(tid)}

    def _quiz(self, user, tid):
        q = self.engine.next_question(user["id"], tid)
        lvl = {1: "Easy", 2: "Medium", 3: "Challenge"}[q["level"]]
        self.store.update_user(user["id"], last_topic=tid)
        return {"type": "quiz", "topic": tid, "quiz": q,
                "text": f"📝 **Quick check: {q['topic_title']}** ({lvl})",
                "suggestions": []}

    # ---- main entry -----------------------------------------------------
    def chat(self, uid, message):
        user = self.store.get_user(uid)
        msg = (message or "").strip()
        if not msg:
            return {"type": "text", "text": "Type a question, for example “What is photosynthesis?”", "suggestions": []}

        if GREET.search(msg) and len(msg.split()) <= 4:
            rec, why = self.engine.recommend(uid)
            chips = ["What can you teach?", "Quiz me", "What should I study next?"]
            return {"type": "text", "suggestions": chips,
                    "text": f"Namaste {user['name']}! 👋 I am **VidyaSaathi**, your free AI study buddy.\n\nAsk me anything from Maths, Science or AI, ask for a quiz, or say “what should I study next?”. I can also explain in हिंदी."}

        if RE_THANKS.search(msg) and len(msg.split()) <= 4:
            return {"type": "text", "text": "You're welcome! Keep learning, one small step every day. 🌟",
                    "suggestions": ["Quiz me", "What should I study next?"]}

        if RE_PROGRESS.search(msg):
            s = self.engine.summary(uid)
            return {"type": "progress", "text":
                    f"📊 **Your progress**\nLevel {s['level']} · {s['xp']} XP · 🔥 {s['streak']}-day streak\nMastered {s['mastered']} of {s['total_topics']} topics · accuracy {s['accuracy']}% over {s['answered']} questions.\n\nOpen the **Progress** tab for the full dashboard.",
                    "suggestions": ["What should I study next?", "Quiz me"]}

        if RE_RECOMMEND.search(msg):
            tid, why = self.engine.recommend(uid)
            if not tid:
                return {"type": "text", "text": f"🎉 {why}", "suggestions": []}
            return {"type": "recommend", "topic": tid,
                    "text": f"🎯 **Recommended next: {self.kb.topics[tid]['title']}**\n{why}",
                    "suggestions": [f"Explain {self.kb.topics[tid]['title']}", f"Quiz me on {self.kb.topics[tid]['title']}"]}

        if RE_TOPICS.search(msg) and not self.kb.best_topic(msg):
            lines = []
            for subj, meta in self.kb.subjects.items():
                names = ", ".join(self.kb.topics[t]["title"] for t in self.kb.order
                                  if self.kb.topics[t]["subject"] == subj)
                lines.append(f"{meta['icon']} **{subj}**: {names}")
            return {"type": "text", "text": "Here is what I can teach right now:\n\n" + "\n".join(lines),
                    "suggestions": ["What is photosynthesis?", "Explain neural networks", "Quiz me"]}

        topic = self.kb.best_topic(msg)
        want_hi, want_en = bool(RE_HINDI.search(msg)), bool(RE_ENGLISH.search(msg))
        lang = "hi" if want_hi else ("en" if want_en else None)

        if RE_QUIZ.search(msg):
            tid = topic or user["last_topic"] or self.engine.recommend(uid)[0] or self.kb.order[0]
            return self._quiz(user, tid)

        # follow-up requests about the topic we were just discussing
        tid = topic or user["last_topic"]
        if tid and (topic or RE_EXAMPLE.search(msg) or RE_DETAIL.search(msg) or want_hi or want_en or RE_TIP.search(msg)):
            if RE_EXAMPLE.search(msg):
                return self._explain(user, tid, "example", lang)
            if RE_TIP.search(msg):
                return self._explain(user, tid, "tip", lang)
            if RE_DETAIL.search(msg):
                return self._explain(user, tid, "detail", lang)
            return self._explain(user, tid, "simple", lang)

        # fallback: suggest closest topics
        near = [t for t, s in self.kb.search(msg, 3) if s > 0.05][:3]
        chips = [f"Explain {self.kb.topics[t]['title']}" for t in near] or ["What can you teach?"]
        return {"type": "text", "suggestions": chips,
                "text": "I am not sure I understood that. 🤔 I can explain topics from Maths, Science and AI. Try asking, for example, “How do plants make food?”"}

    # ---- quiz API -------------------------------------------------------
    def quiz(self, uid, topic=None):
        user = self.store.get_user(uid)
        tid = topic if topic in self.kb.topics else (self.engine.recommend(uid)[0] or self.kb.order[0])
        return self._quiz(user, tid)["quiz"]

    def answer(self, uid, qid, choice):
        res = self.engine.check_answer(uid, qid, choice)
        return res

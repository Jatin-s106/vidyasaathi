"""Automated tests.  Run:  python -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["VIDYA_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from tutor import (MASTERED, KnowledgeBase, Store, Tutor, level_for_mastery,  # noqa: E402
                   update_mastery, AdaptiveEngine)
import app as webapp  # noqa: E402


class KnowledgeBaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = KnowledgeBase()

    def test_every_topic_has_three_levels_and_valid_answers(self):
        for t in self.kb.topics.values():
            self.assertEqual(sorted(q["level"] for q in t["questions"]), [1, 2, 3], t["id"])
            for q in t["questions"]:
                self.assertIn(q["answer"], q["options"], f"{t['id']}: {q['q']}")
                self.assertEqual(len(set(q["options"])), len(q["options"]))

    def test_prerequisites_exist(self):
        for t in self.kb.topics.values():
            for p in t["prerequisites"]:
                self.assertIn(p, self.kb.topics)

    def test_english_and_hindi_search(self):
        self.assertEqual(self.kb.best_topic("how do plants make food"), "photosynthesis")
        self.assertEqual(self.kb.best_topic("प्रकाश संश्लेषण क्या है"), "photosynthesis")
        self.assertEqual(self.kb.best_topic("what is ohm's law"), "electricity_basics")

    def test_out_of_scope_rejected(self):
        self.assertIsNone(self.kb.best_topic("tell me a joke"))
        self.assertIsNone(self.kb.best_topic("how to cook biryani"))


class AdaptiveTests(unittest.TestCase):
    def test_level_thresholds(self):
        self.assertEqual(level_for_mastery(0.0), 1)
        self.assertEqual(level_for_mastery(0.4), 2)
        self.assertEqual(level_for_mastery(0.8), 3)

    def test_mastery_moves_in_right_direction(self):
        self.assertGreater(update_mastery(0.3, True, 2), 0.3)
        self.assertLess(update_mastery(0.5, False, 2), 0.5)
        self.assertLessEqual(update_mastery(0.99, True, 3), 1.0)

    def test_harder_correct_answer_gains_more(self):
        self.assertGreater(update_mastery(0.2, True, 3), update_mastery(0.2, True, 1))

    def test_streak_logic(self):
        today = date(2026, 1, 10)
        self.assertEqual(AdaptiveEngine._touch_streak({"last_active": None, "streak": 0}, today)[0], 1)
        y = (today - timedelta(days=1)).isoformat()
        self.assertEqual(AdaptiveEngine._touch_streak({"last_active": y, "streak": 4}, today)[0], 5)
        old = (today - timedelta(days=5)).isoformat()
        self.assertEqual(AdaptiveEngine._touch_streak({"last_active": old, "streak": 4}, today)[0], 1)


class TutorFlowTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(os.path.join(tempfile.mkdtemp(), "t.db"))
        self.tutor = Tutor(store=self.store)

    def test_explain_and_followups_use_context(self):
        r = self.tutor.chat("learner1", "What is photosynthesis?")
        self.assertEqual(r["type"], "explain")
        self.assertEqual(r["topic"], "photosynthesis")
        ex = self.tutor.chat("learner1", "give me an example")
        self.assertEqual(ex["topic"], "photosynthesis")
        self.assertIn("dark cupboard", ex["text"])
        hi = self.tutor.chat("learner1", "हिंदी में बताओ")
        self.assertIn("प्रकाश संश्लेषण", hi["text"])

    def test_quiz_does_not_leak_answer_and_updates_mastery(self):
        r = self.tutor.chat("learner2", "quiz me on fractions")
        q = r["quiz"]
        self.assertNotIn("answer", q)
        right = self.tutor.kb.topics["fractions"]["questions"][int(q["qid"].split(":")[1])]["answer"]
        res = self.tutor.answer("learner2", q["qid"], right)
        self.assertTrue(res["correct"])
        self.assertGreater(res["mastery"], 0)
        wrong = self.tutor.answer("learner2", q["qid"], "definitely wrong")
        self.assertFalse(wrong["correct"])

    def test_difficulty_adapts_after_correct_answers(self):
        uid = "learner3"
        levels = []
        for _ in range(4):
            q = self.tutor.engine.next_question(uid, "probability")
            levels.append(q["level"])
            ans = self.tutor.kb.topics["probability"]["questions"][int(q["qid"].split(":")[1])]["answer"]
            self.tutor.answer(uid, q["qid"], ans)
        self.assertEqual(levels[0], 1)
        self.assertGreaterEqual(max(levels), 2)

    def test_recommendation_respects_prerequisites(self):
        tid, _ = self.tutor.engine.recommend("newbie")
        self.assertEqual(tid, "fractions")          # first topic, no prerequisites
        # weak fractions -> percentages must NOT be recommended yet
        self.store.set_progress("newbie", "fractions", 0.2, 3, 1)
        tid, _ = self.tutor.engine.recommend("newbie")
        self.assertEqual(tid, "fractions")
        self.store.set_progress("newbie", "fractions", 0.8, 5, 4)
        tid, _ = self.tutor.engine.recommend("newbie")
        self.assertNotEqual(tid, "fractions")

    def test_everything_mastered(self):
        for tid in self.tutor.kb.order:
            self.store.set_progress("pro", tid, 0.9, 5, 5)
        tid, msg = self.tutor.engine.recommend("pro")
        self.assertIsNone(tid)
        self.assertIn("mastered", msg.lower())

    def test_greeting_progress_topics_and_fallback(self):
        self.assertIn("VidyaSaathi", self.tutor.chat("u1234", "hello")["text"])
        self.assertEqual(self.tutor.chat("u1234", "show my progress")["type"], "progress")
        self.assertIn("Mathematics", self.tutor.chat("u1234", "what can you teach?")["text"])
        self.assertIn("not sure", self.tutor.chat("u1234", "blorp zzz")["text"])

    def test_badges(self):
        self.store.set_progress("b1", "fractions", MASTERED, 3, 3)
        names = [b["name"] for b in self.tutor.engine.badges("b1")]
        self.assertIn("Topic Master", names)


class ApiTests(unittest.TestCase):
    def setUp(self):
        webapp.tutor = Tutor(store=Store(os.path.join(tempfile.mkdtemp(), "api.db")))
        self.c = webapp.app.test_client()

    def test_home_and_library(self):
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertEqual(len(self.c.get("/api/library").get_json()["topics"]), 12)

    def test_chat_quiz_answer_progress_roundtrip(self):
        r = self.c.post("/api/chat", json={"user": "apiuser1", "message": "explain neural networks"})
        self.assertEqual(r.get_json()["topic"], "neural_networks")
        q = self.c.get("/api/quiz?user=apiuser1&topic=nlp").get_json()
        a = self.c.post("/api/answer", json={"user": "apiuser1", "qid": q["qid"], "choice": q["options"][0]})
        self.assertIn("correct", a.get_json())
        p = self.c.get("/api/progress?user=apiuser1").get_json()
        self.assertEqual(p["answered"], 1)

    def test_validation(self):
        self.assertEqual(self.c.post("/api/chat", json={"user": "x", "message": "hi"}).status_code, 400)
        self.assertEqual(self.c.post("/api/answer", json={"user": "apiuser2", "qid": "bad", "choice": "a"}).status_code, 400)
        self.assertEqual(self.c.get("/api/progress").status_code, 400)


if __name__ == "__main__":
    unittest.main()

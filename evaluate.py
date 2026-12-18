"""Evaluate how well the tutor matches a student's question to the right topic.

Run:  python evaluate.py
Writes docs/evaluation.json.

Three query sets are used:
  DEV      48 student-style queries (incl. Hindi) used while building/tuning.
  HELD_OUT 24 NEW queries written after tuning was finished (honest estimate).
  OUT_OF_SCOPE 12 questions the tutor should NOT claim to know.
A query counts as correct only if the top topic is right AND its similarity
is at or above MATCH_THRESHOLD, which is exactly what the chatbot does.
"""
import json
from pathlib import Path

from tutor import MATCH_THRESHOLD, KnowledgeBase

DEV = [
    ("how do I add 1/2 and 1/3", "fractions"),
    ("what are numerator and denominator", "fractions"),
    ("भिन्न क्या होती है", "fractions"),
    ("how to reduce a fraction to lowest terms", "fractions"),
    ("how to calculate discount on a shirt", "percentages"),
    ("what does 25 percent mean", "percentages"),
    ("percentage increase formula", "percentages"),
    ("प्रतिशत कैसे निकालते हैं", "percentages"),
    ("solve for x in an equation", "linear_equations"),
    ("how to solve 2x + 3 = 11", "linear_equations"),
    ("what is the slope of a straight line", "linear_equations"),
    ("समीकरण हल कैसे करें", "linear_equations"),
    ("chance of getting heads when tossing a coin", "probability"),
    ("what is the likelihood of rolling a six on a die", "probability"),
    ("प्रायिकता क्या है", "probability"),
    ("odds of picking a red ball from a bag", "probability"),
    ("how do plants make food", "photosynthesis"),
    ("what is chlorophyll", "photosynthesis"),
    ("why do leaves need sunlight", "photosynthesis"),
    ("प्रकाश संश्लेषण क्या है", "photosynthesis"),
    ("why does it rain", "water_cycle"),
    ("what is evaporation and condensation", "water_cycle"),
    ("how do clouds form", "water_cycle"),
    ("जल चक्र समझाओ", "water_cycle"),
    ("what is ohm's law", "electricity_basics"),
    ("difference between series and parallel circuits", "electricity_basics"),
    ("what are current and voltage", "electricity_basics"),
    ("विद्युत धारा क्या है", "electricity_basics"),
    ("difference between solid liquid and gas", "states_of_matter"),
    ("why does ice melt into water", "states_of_matter"),
    ("what is sublimation", "states_of_matter"),
    ("पदार्थ की अवस्थाएँ", "states_of_matter"),
    ("what is artificial intelligence", "what_is_ai"),
    ("examples of AI in daily life", "what_is_ai"),
    ("is AI biased or dangerous", "what_is_ai"),
    ("कृत्रिम बुद्धिमत्ता क्या है", "what_is_ai"),
    ("how do computers learn from data", "machine_learning"),
    ("supervised vs unsupervised learning", "machine_learning"),
    ("what is overfitting", "machine_learning"),
    ("मशीन लर्निंग क्या है", "machine_learning"),
    ("how do neural networks work", "neural_networks"),
    ("what is backpropagation", "neural_networks"),
    ("what is deep learning", "neural_networks"),
    ("न्यूरल नेटवर्क क्या है", "neural_networks"),
    ("how do chatbots understand language", "nlp"),
    ("what is tokenization", "nlp"),
    ("how does sentiment analysis work", "nlp"),
    ("भाषा संसाधन क्या है", "nlp"),
]


HELD_OUT = [
    ("what is 2/3 times 3/4", "fractions"),
    ("what does the bottom number in a fraction tell us", "fractions"),
    ("my exam score was 42 out of 50, what percent is that", "percentages"),
    ("how much will I pay after a 10% discount on ₹500", "percentages"),
    ("find x when 4x - 7 = 9", "linear_equations"),
    ("what is an equation with one variable", "linear_equations"),
    ("what is the probability of getting an even number on a die", "probability"),
    ("if I flip two coins what are the chances both land heads", "probability"),
    ("what do plants need to produce glucose", "photosynthesis"),
    ("what is the role of stomata in leaves", "photosynthesis"),
    ("what is the process by which water vapour becomes clouds", "water_cycle"),
    ("how does water return to the sea after rain", "water_cycle"),
    ("what happens to current if resistance increases", "electricity_basics"),
    ("why do bulbs in a house stay on when one fuses", "electricity_basics"),
    ("what is the boiling point of water", "states_of_matter"),
    ("difference between melting and freezing", "states_of_matter"),
    ("what is narrow AI", "what_is_ai"),
    ("how is AI used in farming and healthcare", "what_is_ai"),
    ("what is a training dataset", "machine_learning"),
    ("what is reinforcement learning", "machine_learning"),
    ("what is an activation function like ReLU", "neural_networks"),
    ("how do hidden layers help in image recognition", "neural_networks"),
    ("what is TF-IDF used for", "nlp"),
    ("how does a computer understand the intent of my message", "nlp"),
]

OUT_OF_SCOPE = [
    "who is the richest person in the world", "how do I lose weight fast",
    "write a poem about the moon", "what is the score of the India match",
    "how to learn guitar", "what is the history of the Mughal empire",
    "which is the highest mountain", "balance this chemical equation H2 + O2",
    "how to start a business", "what is the capital of Japan",
    "best movies of 2025", "explain the French Revolution",
]


def run_set(kb, tests):
    top1 = top3 = 0
    misses = []
    for q, expected in tests:
        res = kb.search(q, 3)
        ranked = [t for t, _ in res]
        ok1 = bool(res) and ranked[0] == expected and res[0][1] >= MATCH_THRESHOLD
        top1 += ok1
        top3 += expected in ranked
        if not ok1:
            misses.append({"query": q, "expected": expected, "got": res})
    n = len(tests)
    return {"n": n, "top1": top1, "top3": top3,
            "top1_acc": round(100 * top1 / n, 1), "top3_acc": round(100 * top3 / n, 1),
            "misses": misses}


def main():
    kb = KnowledgeBase()
    result = {"threshold": MATCH_THRESHOLD,
              "dev": run_set(kb, DEV), "held_out": run_set(kb, HELD_OUT)}
    rejected = 0
    wrong = []
    for q in OUT_OF_SCOPE:
        res = kb.search(q, 1)
        if not res or res[0][1] < MATCH_THRESHOLD:
            rejected += 1
        else:
            wrong.append({"query": q, "matched": res[0]})
    result["out_of_scope"] = {"n": len(OUT_OF_SCOPE), "rejected": rejected,
                              "rejected_pct": round(100 * rejected / len(OUT_OF_SCOPE), 1),
                              "false_accepts": wrong}
    out = Path(__file__).parent / "docs" / "evaluation.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for name in ("dev", "held_out"):
        r = result[name]
        print(f"{name:9s} n={r['n']:3d}  top-1 {r['top1']} ({r['top1_acc']}%)  top-3 {r['top3']} ({r['top3_acc']}%)")
        for m in r["misses"]:
            print("   MISS:", m)
    o = result["out_of_scope"]
    print(f"out-of-scope rejected {o['rejected']}/{o['n']} ({o['rejected_pct']}%)")
    for w in o["false_accepts"]:
        print("   FALSE ACCEPT:", w)


if __name__ == "__main__":
    main()

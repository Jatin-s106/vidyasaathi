"""VidyaSaathi - Flask web server.

Run:  python app.py        ->  http://127.0.0.1:5000
"""
import re

from flask import Flask, jsonify, render_template, request

from tutor import Tutor

app = Flask(__name__)
tutor = Tutor()

UID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


def uid_from(data):
    uid = (data or {}).get("user") or request.args.get("user", "")
    if not UID_RE.match(uid or ""):
        return None
    return uid


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/api/chat")
def api_chat():
    data = request.get_json(silent=True) or {}
    uid = uid_from(data)
    if not uid:
        return jsonify(error="invalid user id"), 400
    return jsonify(tutor.chat(uid, str(data.get("message", ""))[:500]))


@app.get("/api/quiz")
def api_quiz():
    uid = uid_from(None)
    if not uid:
        return jsonify(error="invalid user id"), 400
    return jsonify(tutor.quiz(uid, request.args.get("topic")))


@app.post("/api/answer")
def api_answer():
    data = request.get_json(silent=True) or {}
    uid = uid_from(data)
    qid = str(data.get("qid", ""))
    choice = str(data.get("choice", ""))
    if not uid:
        return jsonify(error="invalid user id"), 400
    try:
        topic, idx = qid.split(":")
        tutor.kb.topics[topic]["questions"][int(idx)]
    except (ValueError, KeyError, IndexError):
        return jsonify(error="unknown question"), 400
    return jsonify(tutor.answer(uid, qid, choice))


@app.get("/api/progress")
def api_progress():
    uid = uid_from(None)
    if not uid:
        return jsonify(error="invalid user id"), 400
    return jsonify(tutor.engine.summary(uid))


@app.post("/api/profile")
def api_profile():
    data = request.get_json(silent=True) or {}
    uid = uid_from(data)
    if not uid:
        return jsonify(error="invalid user id"), 400
    fields = {}
    if data.get("lang") in ("en", "hi"):
        fields["lang"] = data["lang"]
    if data.get("name"):
        fields["name"] = str(data["name"]).strip()[:30]
    tutor.store.update_user(uid, **fields)
    return jsonify(ok=True)


@app.get("/api/library")
def api_library():
    out = []
    for tid in tutor.kb.order:
        t = tutor.kb.topics[tid]
        out.append({"id": tid, "title": t["title"], "subject": t["subject"],
                    "blurb": t["simple"], "prerequisites": t["prerequisites"]})
    return jsonify(subjects=tutor.kb.subjects, topics=out)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)

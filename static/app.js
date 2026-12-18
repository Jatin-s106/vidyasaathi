/* VidyaSaathi front-end (vanilla JS, no build step) */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  // ---- anonymous learner id kept in the browser ----
  let uid = "";
  try { uid = localStorage.getItem("vidya_uid") || ""; } catch (e) {}
  if (!/^[A-Za-z0-9_-]{4,64}$/.test(uid)) {
    uid = "u" + Math.random().toString(36).slice(2, 12) + Date.now().toString(36);
    try { localStorage.setItem("vidya_uid", uid); } catch (e) {}
  }
  // allow ?user=demo for demos/tests
  const forced = new URLSearchParams(location.search).get("user");
  if (forced && /^[A-Za-z0-9_-]{4,64}$/.test(forced)) uid = forced;

  const api = async (path, body) => {
    const opt = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user: uid, ...body }) } : {};
    const sep = path.includes("?") ? "&" : "?";
    const r = await fetch(body ? path : `${path}${sep}user=${uid}`, opt);
    return r.json();
  };

  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const md = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\n/g, "<br>");

  let lang = "en";
  let practiceTopic = null;

  // ---- tabs ----
  function showTab(name) {
    $$(".tab").forEach((t) => t.classList.toggle("active", t.id === "tab-" + name));
    $$(".tabbar button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
    if (name === "progress") loadProgress();
    if (name === "practice") initPractice();
    if (name === "library") loadLibrary();
  }
  $$(".tabbar button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));

  // ---- language ----
  function setLang(l, save = true) {
    lang = l;
    $("#lang-en").classList.toggle("on", l === "en");
    $("#lang-hi").classList.toggle("on", l === "hi");
    if (save) api("/api/profile", { lang: l });
  }
  $("#lang-en").onclick = () => setLang("en");
  $("#lang-hi").onclick = () => setLang("hi");

  // ---- chat ----
  const box = $("#messages");
  function addMsg(role, html, extra) {
    const d = document.createElement("div");
    d.className = "msg " + role;
    d.innerHTML = html;
    box.appendChild(d);
    if (extra) box.appendChild(extra);
    box.scrollTop = box.scrollHeight;
    return d;
  }
  function setChips(list) {
    const c = $("#chips");
    c.innerHTML = "";
    (list || []).forEach((t) => {
      const b = document.createElement("button");
      b.className = "chip";
      b.textContent = t;
      b.onclick = () => send(t);
      c.appendChild(b);
    });
  }

  async function send(text) {
    text = (text || "").trim();
    if (!text) return;
    addMsg("user", esc(text));
    setChips([]);
    const typing = addMsg("bot typing", "Thinking…");
    let res;
    try { res = await api("/api/chat", { message: text }); }
    catch (e) { typing.remove(); addMsg("bot", "Sorry, I could not reach the server. Please try again."); return; }
    typing.remove();
    addMsg("bot", md(res.text));
    if (res.type === "quiz") renderQuiz(res.quiz, box, true);
    setChips(res.suggestions);
    box.scrollTop = box.scrollHeight;
  }
  $("#chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const i = $("#chat-input");
    const v = i.value; i.value = "";
    send(v);
  });

  // ---- quiz card (used in chat and in practice) ----
  function renderQuiz(q, host, inChat) {
    const card = document.createElement("div");
    card.className = "card quiz";
    if (inChat) card.style.alignSelf = "stretch";
    const lv = { 1: "Easy", 2: "Medium", 3: "Challenge" }[q.level];
    card.innerHTML = `<div class="qtitle">${esc(q.topic_title)} <span class="level-tag">${lv}</span></div>
                      <div class="q">${esc(q.question)}</div><div class="opts"></div><div class="fb"></div>`;
    const opts = $(".opts", card);
    q.options.forEach((o) => {
      const b = document.createElement("button");
      b.className = "opt"; b.textContent = o;
      b.onclick = () => answer(q, o, card);
      opts.appendChild(b);
    });
    host.appendChild(card);
    if (host === box) box.scrollTop = box.scrollHeight;
    return card;
  }

  async function answer(q, choice, card) {
    $$(".opt", card).forEach((b) => (b.disabled = true));
    const r = await api("/api/answer", { qid: q.qid, choice });
    $$(".opt", card).forEach((b) => {
      if (b.textContent === r.answer) b.classList.add("right");
      else if (b.textContent === choice) b.classList.add("wrong");
    });
    const pct = Math.round(r.mastery * 100);
    const mastered = r.newly_mastered ? "<br>🏅 <b>Topic mastered!</b>" : "";
    $(".fb", card).innerHTML = `<div class="feedback ${r.correct ? "ok" : "no"}">
      ${r.correct ? "✅ <b>Correct!</b>" : "❌ <b>Not quite.</b> The answer is <b>" + esc(r.answer) + "</b>."}<br>
      ${esc(r.explain)}<br><small>+${r.xp_gain} XP · ${esc(r.topic_title)} mastery ${pct}%</small>${mastered}</div>
      <button class="btn next">Next question ➜</button>
      <button class="btn ghost back">Back to learning</button>`;
    $(".next", card).onclick = async () => {
      const nq = await api("/api/quiz?topic=" + r.topic);
      renderQuiz(nq, card.parentElement, card.parentElement === box);
    };
    $(".back", card).onclick = () => {
      if (card.parentElement !== box) showTab("chat");
      send("What should I study next?");
      showTab("chat");
    };
    if (card.parentElement === box) box.scrollTop = box.scrollHeight;
  }

  // ---- practice tab ----
  async function initPractice() {
    const lib = await api("/api/library");
    const row = $("#practice-topics");
    row.innerHTML = "";
    const all = [{ id: "", title: "🎯 Recommended" }, ...lib.topics];
    all.forEach((t) => {
      const b = document.createElement("button");
      b.className = "pill" + ((practiceTopic || "") === t.id ? " on" : "");
      b.textContent = t.title;
      b.onclick = () => { practiceTopic = t.id || null; initPractice(); };
      row.appendChild(b);
    });
    const host = $("#practice-card");
    host.innerHTML = "";
    const q = await api("/api/quiz" + (practiceTopic ? "?topic=" + practiceTopic : ""));
    renderQuiz(q, host, false);
  }

  // ---- progress tab ----
  async function loadProgress() {
    const s = await api("/api/progress");
    const subjects = {};
    s.topics.forEach((t) => (subjects[t.subject] = subjects[t.subject] || []).push(t));
    let html = `<div class="name-edit"><input id="name-in" value="${esc(s.name)}" maxlength="30" aria-label="Your name"><button class="btn" id="name-save" style="margin:0">Save name</button></div>
      <div class="tiles">
        <div class="tile"><b>${s.level}</b><span>Level</span></div>
        <div class="tile"><b>${s.xp}</b><span>XP points</span></div>
        <div class="tile"><b>🔥 ${s.streak}</b><span>Day streak</span></div>
        <div class="tile"><b>${s.mastered}/${s.total_topics}</b><span>Topics mastered</span></div>
      </div>
      <div class="card rec"><h3>🎯 Recommended next</h3>
        <p><b>${esc(s.recommendation.title || "All done!")}</b></p>
        <p class="muted" style="margin:2px 0 0">${esc(s.recommendation.reason)}</p>
        ${s.recommendation.topic ? `<button class="btn" id="rec-go">Learn it now</button><button class="btn ghost" id="rec-quiz">Quiz me</button>` : ""}
      </div>
      <div class="card"><b>Accuracy:</b> ${s.accuracy}% across ${s.answered} questions</div>`;
    for (const [name, list] of Object.entries(subjects)) {
      html += `<div class="subject">${esc(name)}</div>`;
      list.forEach((t) => {
        const p = Math.round(t.mastery * 100);
        html += `<div class="bar-row"><div class="name">${esc(t.title)}</div><div class="bar"><i style="width:${p}%"></i></div><div class="pct">${p}%</div></div>`;
      });
    }
    html += `<div class="subject">Badges</div><div class="badges">` +
      (s.badges.length ? s.badges.map((b) => `<div class="badge">${b.icon} <b>${esc(b.name)}</b><br><small>${esc(b.desc)}</small></div>`).join("") : `<span class="muted">Answer a question to earn your first badge.</span>`) + `</div>`;
    $("#progress-body").innerHTML = html;
    $("#name-save").onclick = async () => { await api("/api/profile", { name: $("#name-in").value }); loadProgress(); };
    const go = $("#rec-go");
    if (go) {
      go.onclick = () => { showTab("chat"); send("Explain " + s.recommendation.title); };
      $("#rec-quiz").onclick = () => { practiceTopic = s.recommendation.topic; showTab("practice"); };
    }
  }

  // ---- library tab ----
  async function loadLibrary() {
    const lib = await api("/api/library");
    let html = "";
    for (const [name, meta] of Object.entries(lib.subjects)) {
      html += `<div class="subject">${meta.icon} ${esc(name)}</div><div class="lib-grid">`;
      lib.topics.filter((t) => t.subject === name).forEach((t) => {
        html += `<button class="lib-card" style="border-left-color:${meta.color}" data-t="${esc(t.title)}"><h4>${esc(t.title)}</h4><p>${esc(t.blurb.slice(0, 110))}…</p></button>`;
      });
      html += "</div>";
    }
    $("#library-body").innerHTML = html;
    $$(".lib-card").forEach((c) => (c.onclick = () => { showTab("chat"); send("Explain " + c.dataset.t); }));
  }

  // ---- start ----
  (async function start() {
    try {
      const p = await api("/api/progress");
      setLang(p.lang || "en", false);
    } catch (e) {}
    addMsg("bot", md("Namaste! 👋 I am **VidyaSaathi**, your free AI study buddy.\n\nAsk me anything from Maths, Science or AI. I can explain in English or हिंदी, quiz you, and plan what to study next."));
    setChips(["What can you teach?", "How do plants make food?", "Quiz me", "What should I study next?"]);
  })();
})();

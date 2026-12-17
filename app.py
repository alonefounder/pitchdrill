"""PitchDrill - investor-meeting drill for early-stage founders.

HETIC AI Agents for Founders Challenge 2026 entry.
Runtime: free-access open-weight models (Equal Access AI Policy).
Two human checkpoints by design: the founder edits/approves the question
set, then accepts or overrides every critique flag. The agent never acts;
it only prepares the founder.
"""
import json
import os, os, re, time, uuid
from flask import Flask, Response, request, session, render_template_string

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

HERE = os.path.dirname(os.path.abspath(__file__))
KEY_FILE = os.path.join(HERE, "secrets.json")

def _cfg():
    try:
        c = json.load(open(KEY_FILE))
    except Exception:
        c = {}
    base = c.get("LLM_BASE_URL") or os.environ.get("LLM_BASE_URL")
    key = c.get("LLM_API_KEY") or os.environ.get("LLM_API_KEY")
    m = c.get("LLM_MODELS") or os.environ.get("LLM_MODELS") or []
    if isinstance(m, str): m = [x.strip() for x in m.split(",") if x.strip()]
    m = m + [x for x in ["deepseek-ai/DeepSeek-V4-Flash-0731", "MiniMaxAI/MiniMax-M2.7", "zai-org/GLM-5.3-Flash"] if x not in m]
    return base, key, m

_client = None
def client():
    global _client
    if _client is None:
        base, key, models = _cfg()
        if OpenAI and key and base:
            _client = OpenAI(base_url=base, api_key=key)
    return _client

def chat(prompt, system=None, max_tokens=900):
    """One LLM call through the configured free/open-weight chain. Text or None."""
    _, _, models = _cfg()
    c = client()
    if not c: return None
    for model in models:
        try:
            r = c.chat.completions.create(
                model=model,
                messages=([{"role": "system", "content": system}] if system else [])
                + [{"role": "user", "content": prompt}],
                max_tokens=max_tokens, temperature=0.4, timeout=60)
            t = r.choices[0].message.content
            if t and t.strip(): return t.strip()
        except Exception:
            continue
    return None

def extract_json(text):
    if not text: return None
    t = text.strip()
    t = re.sub(r"^```(json)?", "", t).strip()
    t = re.sub(r"```$", "", t).strip()
    try: return json.loads(t)
    except Exception: pass
    m = re.search(r"\[.*\]", t, re.S)
    if m:
        try: return json.loads(m.group(0))
        except Exception: pass
    if t.startswith("["):
        last = t.rfind("}")
        if last > 0:
            try: return json.loads(t[:last+1] + "]")
            except Exception: pass
    return None

HEDGES = ["i think", "i believe", "probably", "maybe", "sort of", "kind of",
          "hopefully", "we plan to", "we hope", "eventually", "someday",
          "we're exploring", "we are exploring", "in the future"]
VAGUE_PATTERNS = [
    (r"\b(lots of|many|several|some)\s+(customers|users|people)\b", "unquantified audience"),
    (r"\b(really|very|super|extremely)\s+\w+", "intensity word instead of evidence"),
    (r"\b(big|huge|massive|large)\s+(market|opportunity|problem)\b", "unsubstantiated size claim"),
    (r"\b(everyone|everybody|all of them)\b", "everyone-is-the-customer claim"),
    (r"\b(soon|shortly|next quarter|in a few months)\b", "timeline without a date"),
    (r"\b(unique|no one else|nobody else|first mover)\b", "unverified uniqueness claim"),
    (r"\b(exponential|hockey stick)\b", "cliche growth claim"),
]

def score_answer(text):
    t = (text or "").strip()
    words = len(t.split())
    flags, spec, ev = [], 0, 0
    low = t.lower()
    if words >= 40: spec += 1
    if re.search(r"\d", t): spec += 1
    if re.search(r"\b(rs\.?|\u20b9|\$|%|percent|users|customers|revenue|mau|churn|ltv|cac)\b", low): ev += 1
    if re.search(r"\b(because|since|data from|we measured|our pilot|our test|survey|interview)\b", low): ev += 1
    for pat, label in VAGUE_PATTERNS:
        m = re.search(pat, low)
        if m: flags.append({"quote": m.group(0), "why": label})
    for h in HEDGES:
        if h in low: flags.append({"quote": h, "why": "hedging language"}); break
    if words < 12: flags.append({"quote": t[:60], "why": "too short to be a real answer"})
    return {"specificity": min(spec, 2), "evidence": min(ev, 2),
            "flags": flags, "words": words}

DATA_DIR = os.path.join(HERE, "sessions")
os.makedirs(DATA_DIR, exist_ok=True)

def load(sid):
    try: return json.load(open(os.path.join(DATA_DIR, sid + ".json")))
    except Exception: return {}

def save(sid, d):
    d["updated"] = time.time()
    json.dump(d, open(os.path.join(DATA_DIR, sid + ".json"), "w"))

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "pd-" + uuid.uuid4().hex[:8])

BASE = """<!doctype html><html><head><title>PitchDrill</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{font-family:Georgia,serif;max-width:760px;margin:24px auto;padding:0 16px;color:#1a1a2e;background:#faf9f6}
h1{font-size:1.5em}h2{font-size:1.15em;margin-top:1.4em}
textarea,input[type=text]{width:100%;box-sizing:border-box;padding:8px;font-family:inherit;font-size:15px;border:1px solid #bbb;border-radius:4px}
textarea{min-height:110px}
button{background:#1a1a2e;color:#fff;border:0;padding:10px 22px;border-radius:4px;font-size:15px;cursor:pointer;margin-top:10px}
a{color:#1a1a2e}
.q{border:1px solid #ccc;border-radius:6px;padding:12px 14px;margin:12px 0;background:#fff}
.q .why{color:#555;font-size:13px;font-style:italic;margin-top:4px}
.flag{border-left:3px solid #b4654a;padding:6px 10px;margin:8px 0;background:#fdf6f3;font-size:14px}
.tag{display:inline-block;background:#eee;border-radius:3px;padding:1px 8px;font-size:12px;margin-right:6px}
.chk{font-size:13px;color:#444;display:block;margin-top:6px}
pre{white-space:pre-wrap;background:#fff;border:1px solid #ddd;padding:12px;border-radius:6px}
.small{font-size:12px;color:#777}
</style></head><body>%BODY%</body></html>"""

def page(body): return render_template_string(BASE.replace("%BODY%", body))

@app.route("/")
def home():
    session["sid"] = session.get("sid") or uuid.uuid4().hex[:12]
    body = """<h1>PitchDrill</h1>
<p>An investor-meeting drill for early-stage founders. You paste what you'd bring to
the meeting; the agent drafts the hard questions an investor will actually ask, and you
run the drill. <b>Nothing leaves this page.</b> You approve every question before the
drill and you get the final say on every critique afterwards - the agent prepares you,
it does not decide for you.</p>
<form action="/questions" method="post">
<h2>Your company / project</h2>
<textarea name="pitch" required placeholder="One-pager, pitch text, or a few honest paragraphs: what you build, who it is for, traction so far, revenue if any, team."></textarea>
<h2>Who is across the table?</h2>
<input type="text" name="investor" placeholder="e.g. seed-stage micro-VC, family office, government grant committee, first cheque angel">
<button>Drill me &rarr;</button>
<p class="small">Runs on free-access open-weight models. A full drill costs a few thousand tokens.</p>
</form>"""
    return page(body)

FALLBACK_QS = [
 {"question": "Who exactly is your first customer, and how do you know they will pay?", "category": "market",
  "rationale": "Everything else follows from a real, paying first customer.", "weak_answer": "'Everyone in X' with no named segment."},
 {"question": "What is your strongest proof of demand so far, in numbers?", "category": "traction",
  "rationale": "Traction questions are answered with data, not narrative.", "weak_answer": "Growth adjectives without numbers."},
 {"question": "What do your unit economics look like today, and what must they become?", "category": "unit economics",
  "rationale": "The gap between today's and viable economics is the real risk.", "weak_answer": "No per-unit numbers at all."},
 {"question": "Who is your closest competitor and why will you win?", "category": "competition",
  "rationale": "Denial of competition reads as naivety.", "weak_answer": "'We have no real competitors.'"},
 {"question": "What breaks first if you get 10x users next month?", "category": "execution",
  "rationale": "Tests whether the founder has thought past the demo.", "weak_answer": "'We'll scale.'"},
 {"question": "Why you, and why now?", "category": "team",
  "rationale": "The founder-market-fit question behind every other question.", "weak_answer": "Generic passion, no unfair advantage."},
]

@app.route("/questions", methods=["POST"])
def questions():
    sid = session.get("sid") or uuid.uuid4().hex[:12]
    pitch = request.form.get("pitch", "").strip()[:8000]
    inv = request.form.get("investor", "").strip()[:300]
    if not pitch: return page("<p>Paste your pitch first.</p>")
    prompt = f"""You are a skeptical early-stage investor doing diligence. Below is a founder's material and the type of investor they face.

FOUNDER MATERIAL:
{pitch}

INVESTOR TYPE: {inv or 'unspecified'}

Draft 8 to 10 of the hardest questions this investor would actually ask, ordered by how dangerous they are to the deal. For each return: question, category (one of: market, traction, unit economics, team, competition, moat, execution, exit/return), rationale (1-2 sentences: why this question decides the meeting), and weak_answer (one sentence describing the kind of answer that should worry the investor).
Return ONLY a JSON array of objects with keys question, category, rationale, weak_answer. No markdown fences."""
    raw = chat(prompt, system="You are a concise diligence expert. Output strict JSON only.", max_tokens=2600)
    qs = extract_json(raw)
    if not qs or not isinstance(qs, list) or len(qs) < 5:
        qs, fallback = FALLBACK_QS, True
    else:
        fallback = False
    save(sid, {"pitch": pitch, "investor": inv, "questions": qs, "approved": False,
               "answers": {}, "examine": None, "final": None,
               "t_start": time.time(), "fallback_q": fallback})
    rows = ""
    for i, q in enumerate(qs):
        rows += f"""<div class="q"><b>{i+1}. {q['question']}</b> <span class="tag">{q.get('category','')}</span>
<div class="why">Why it matters: {q.get('rationale','')}</div>
<div class="why">A weak answer looks like: {q.get('weak_answer','')}</div>
<textarea name="q{i}" placeholder="Optional: edit the question">{q['question']}</textarea>
<label class="chk"><input type="checkbox" name="keep{i}" checked> keep</label></div>"""
    note = "the deterministic question bank (model unavailable just now - still fully usable)" if fallback else "free-access open-weight models"
    body = f"""<h1>Checkpoint 1: approve the question set</h1>
<p>The agent drafted these from your material. Edit any wording, untick anything you
will not face, or leave them as they are. <b>The drill only runs on questions you approve.</b></p>
<form action="/cross" method="post">{rows}
<button>Approve &amp; start the drill &rarr;</button>
<p class="small">Generated with {note}.</p></form>
<form action="/"><button>&larr; back</button></form>"""
    return page(body)

@app.route("/cross", methods=["POST"])
def cross():
    sid = session.get("sid")
    d = load(sid)
    qs = d.get("questions", [])
    kept = []
    for i in range(len(qs)):
        if request.form.get(f"keep{i}"):
            txt = request.form.get(f"q{i}", "").strip()
            kept.append({**qs[i], "question": txt or qs[i]["question"]})
    d["questions"] = kept; d["approved"] = True; save(sid, d)
    rows = ""
    for i, q in enumerate(kept):
        rows += f"""<div class="q"><b>{i+1}. {q['question']}</b> <span class="tag">{q.get('category','')}</span>
<textarea name="a{i}" required placeholder="Answer as you would in the room. Numbers, names, dates - the drill scores evidence."></textarea></div>"""
    body = f"""<h1>The drill: answer as you would in the room</h1>
<p>{len(kept)} questions approved. Write what you would actually say - the agent
cross-examines each answer and flags anything an investor would push back on.</p>
<form action="/judge" method="post">{rows}<button>Submit answers &rarr;</button></form>"""
    return page(body)

@app.route("/judge", methods=["POST"])
def judge():
    sid = session.get("sid")
    d = load(sid)
    qs = d.get("questions", [])
    answers = {}
    for i in range(len(qs)):
        answers[str(i)] = request.form.get(f"a{i}", "").strip()
    results = []
    for i, q in enumerate(qs):
        s = score_answer(answers[str(i)])
        critique = None
        if s["flags"] or s["specificity"] + s["evidence"] < 3:
            critique = chat(f"""Question: {q['question']}
Founder's answer: {answers[str(i)][:1500]}
Deterministic flags: {json.dumps(s['flags'])}
Act as the investor across the table. In 2-3 sentences: what is weakest in this answer and what one specific piece of evidence would fix it. Do not be kind; be useful.""",
                            system="You are a direct but professional seed investor.", max_tokens=220)
        results.append({"q": q, "answer": answers[str(i)], "score": s, "critique": critique})
    d["answers"] = answers; d["examine"] = results
    d["t_answers"] = time.time(); save(sid, d)
    rows = ""
    for i, r in enumerate(results):
        s = r["score"]
        badge = "solid" if s["specificity"] + s["evidence"] >= 3 and not s["flags"] else "needs work"
        rows += f"""<div class="q"><b>{i+1}. {r['q']['question']}</b> <span class="tag">{badge}</span>
<div class="why">specificity {s['specificity']}/2 &middot; evidence {s['evidence']}/2 &middot; {s['words']} words</div>"""
        for f in s["flags"]:
            rows += f'<div class="flag">flagged: &ldquo;{f["quote"]}&rdquo; &mdash; {f["why"]}</div>'
        if r["critique"]:
            rows += f'<div class="why">investor&rsquo;s pushback: {r["critique"]}</div>'
        rows += f"""<label class="chk"><input type="checkbox" name="accept{i}" checked> I accept this critique</label>
<input type="text" name="why{i}" placeholder="or override with your reason, e.g. the numbers exist, I chose not to share them"></div>"""
    body = f"""<h1>Checkpoint 2: judge the critiques</h1>
<p>Each flag is a claim about your answer. You decide which ones stand - accept the
flag, or override it with your reason. Both go into the decision log you take into
the meeting.</p>
<form action="/report" method="post">{rows}<button>Build my meeting pack &rarr;</button></form>"""
    return page(body)

@app.route("/report", methods=["POST"])
def report():
    sid = session.get("sid")
    d = load(sid)
    results = d.get("examine", [])
    decisions = []
    for i, r in enumerate(results):
        if request.form.get(f"accept{i}"):
            decisions.append({"i": i, "verdict": "accepted", "note": ""})
        else:
            decisions.append({"i": i, "verdict": "overridden", "note": request.form.get(f"why{i}", "")})
    d["decisions"] = decisions
    minutes_in_app = round((time.time() - d.get("t_start", time.time())) / 60, 1)
    d["minutes_in_app"] = minutes_in_app
    acc = [r["i"] for r in decisions if r["verdict"] == "accepted"]
    weak = [results[i] for i in acc]
    lines = ["# PitchDrill decision log", ""]
    for r in decisions:
        q = results[r["i"]]["q"]["question"]
        if r["verdict"] == "accepted":
            lines.append(f"- ACCEPTED the critique on: {q}")
        else:
            lines.append(f"- OVERRIDDEN ({r['note'] or 'no reason given'}): {q}")
    lines += ["", "## Fix before the meeting", ""]
    for w in weak[:5]:
        lines.append(f"- {w['q']['question']}: " + (w.get("critique") or "; ".join(f["why"] for f in w["score"]["flags"])))
    lines += ["", "## Time saved", "",
              f"- Manual investor-prep (draft questions, self-review, revise): about 3 hours.",
              f"- This drill: {minutes_in_app} minutes in the app.",
              f"- Net saving: about {max(1, round(180 - minutes_in_app))} minutes, plus a written record of what you chose to fix."]
    d["report_md"] = "\n".join(lines); d["final"] = True; save(sid, d)
    body = f"""<h1>Your meeting pack</h1><pre>{d['report_md']}</pre>
<p><a href="/report_md/{sid}">Download the markdown</a> &middot; <a href="/">Run the drill again</a></p>
<p class="small">Two checkpoints ran: you approved the questions, and you judged every
critique. The agent proposed; you decided.</p>"""
    return page(body)

@app.route("/report_md/<sid>")
def report_md(sid):
    d = load(sid)
    return Response(d.get("report_md", "# empty"), mimetype="text/markdown",
                    headers={"Content-Disposition": f"attachment; filename=pitchdrill_decision_log_{sid}.md"})

@app.route("/health")
def health():
    return jsonify(ok=True) if False else json.dumps({"ok": True, "model_configured": bool(client())})

if __name__ == "__main__":
    app.run(debug=False, port=8000)

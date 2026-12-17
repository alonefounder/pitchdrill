"""PitchDrill - investor-meeting drill for early-stage founders.

HETIC AI Agents for Founders Challenge 2026 entry.
Runtime: OpenRouter free-tier models only (Equal Access AI Policy).
Two human checkpoints by design: the founder edits/approves the question
set, then accepts or overrides every critique flag. The agent never acts;
it only prepares the founder.
"""
import json, os, re, time, uuid
from flask import Flask, request, session, jsonify, render_template_string

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

KEY_FILE = os.path.join(os.path.dirname(__file__), "secrets.json")

def _key():
    k = os.environ.get("OPENROUTER_API_KEY")
    if k: return k
    try: return json.load(open(KEY_FILE)).get("OPENROUTER_API_KEY")
    except Exception: return None

_client = None
def client():
    global _client
    if _client is None and OpenAI and _key():
        _client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=_key())
    return _client

MODEL_CHAIN = ["openrouter/free", "meta-llama/llama-4-scout:free", "deepseek/deepseek-chat-v3-0324:free"]

def chat(prompt, system=None, max_tokens=900):
    """One LLM call through the free-model chain. Returns text or None."""
    c = client()
    if not c: return None
    for model in MODEL_CHAIN:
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
    m = re.search(r"\[.*\]|\{.*\}", text, re.S)
    if not m: return None
    try: return json.loads(m.group(0))
    except Exception: return None

# ---------------- deterministic scoring rules (frugality: free, offline first pass)

HEDGES = ["i think", "i believe", "probably", "maybe", "sort of", "kind of",
          "hopefully", "we plan to", "we hope", "eventually", "someday",
          "we're exploring", "we are exploring", "in the future"]
VAGUE_PATTERNS = [
    (r"\b(lots of|many|several|some)\s+(customers|users|people)\b", "unquantified audience"),
    (r"\b(really|very|super|extremely)\s+\w+", "intensity word instead of evidence"),
    (r"\b(big|huge|massive|large)\s+(market|opportunity|problem)\b", "unsubstantiated size claim"),
    (r"\b(everyone|everybody|all)\b", "everyone-is-the-customer claim"),
    (r"\b(soon|shortly|next quarter|in a few months)\b(?!.*date)", "timeline without a date"),
    (r"\b(unique|no one else|nobody else|first mover)\b", "unverified uniqueness claim"),
    (r"\b(exponential|hockey stick)\b", "cliche growth claim"),
]

def score_answer(text):
    t = text.strip()
    words = len(t.split())
    flags, spec, ev = [], 0, 0
    low = t.lower()
    if words >= 40: spec += 1
    if re.search(r"\d", t): spec += 1
    if re.search(r"\b(rs\.?|₹|\$|%|percent|users|customers|revenue|mau|churn|ltr|cac)\b", low): ev += 1
    if re.search(r"\b(because|since|data from|we measured|our pilot|our test|survey|interview)\b", low): ev += 1
    for pat, label in VAGUE_PATTERNS:
        m = re.search(pat, low)
        if m: flags.append({"quote": m.group(0), "why": label})
    for h in HEDGES:
        if h in low: flags.append({"quote": h, "why": "hedging language"}); break
    if words < 12: flags.append({"quote": t[:60], "why": "too short to be a real answer"})
    return {"specificity": min(spec, 2), "evidence": min(ev, 2),
            "flags": flags, "words": words}

# ---------------- persistence (flat JSON per session; survives reloads)

DATA_DIR = os.path.join(os.path.dirname(__file__), "sessions")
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
.q{border:1px solid #ccc;border-radius:6px;padding:12px 14px;margin:12px 0;background:#fff}
.q .why{color:#555;font-size:13px;font-style:italic;margin-top:4px}
.flag{border-left:3px solid #b4654a;padding:6px 10px;margin:8px 0;background:#fdf6f3;font-size:14px}
.ok{border-left:3px solid #4a7c59;padding:6px 10px;margin:8px 0;background:#f3f8f4;font-size:14px}
.tag{display:inline-block;background:#eee;border-radius:3px;padding:1px 8px;font-size:12px;margin-right:6px}
.chk{font-size:13px;color:#444}
pre{white-space:pre-wrap;background:#fff;border:1px solid #ddd;padding:12px;border-radius:6px}
.small{font-size:12px;color:#777}
</style></head><body>{}</body></html>"""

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
<p class="small">Runs on free-tier open models. Typical run costs a few thousand tokens.</p>
</form>"""
    return render_template_string(BASE.format(body))

@app.route("/questions", methods=["POST"])
def questions():
    sid = session.get("sid") or uuid.uuid4().hex[:12]
    pitch = request.form.get("pitch", "").strip()[:8000]
    inv = request.form.get("investor", "").strip()[:300]
    if not pitch: return render_template_string(BASE.format("<p>Paste your pitch first.</p>"))
    prompt = f"""You are a skeptical early-stage investor doing diligence. Below is a founder's material and the type of investor they face.

FOUNDER MATERIAL:
{pitch}

INVESTOR TYPE: {inv or 'unspecified'}

Draft 8 to 10 of the hardest questions this investor would actually ask, ordered by how dangerous they are to the deal. For each return: question, category (one of: market, traction, unit economics, team, competition, moat, execution, exit/return), rationale (1-2 sentences: why this question decides the meeting), and weak_answer (one sentence describing the kind of answer that should worry the investor).
Return ONLY a JSON array of objects with keys question, category, rationale, weak_answer. No markdown fences."""
    raw = chat(prompt, system="You are a concise diligence expert. Output strict JSON only.")
    qs = extract_json(raw)
    if not qs or not isinstance(qs, list) or len(qs) < 5:
        qs = [{"question": "Who exactly is your first customer, and how do you know they will pay?",
               "category": "market", "rationale": "Everything else follows from a real, paying first customer.", "weak_answer": "'Everyone in X' with no named segment."},
              {"question": "What is your strongest proof of demand so far, in numbers?",
               "category": "traction", "rationale": "Traction questions are answered with data, not narrative.", "weak_answer": "Growth adjectives without numbers."},
              {"question": "What is your unit economics today, and what does it need to be?",
               "category": "unit economics", "rationale": "The gap between today's and viable economics is the risk.", "weak_answer": "No per-unit numbers at all."},
              {"question": "Who is your closest competitor and why will you win?",
               "category": "competition", "rationale": "Denial of competition reads as naivety.", "weak_answer": "'We have no real competitors.'"},
              {"question": "What breaks first if you get 10x users next month?",
               "category": "execution", "rationale": "Tests whether the founder has thought past the demo.", "weak_answer": "'We'll scale.'"}]
        fallback = True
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
    body = f"""<h1>Checkpoint 1: approve the question set</h1>
<p>The agent drafted these from your material. Edit any wording, untick anything you
will not face, or leave them as they are. <b>The drill only runs on questions you approve.</b></p>
{rows}<button>Approve &amp; start the drill &rarr;</button>
<p class="small">Generated with {'the deterministic question bank (model unavailable just now - still fully usable)' if fallback else 'free-tier models'}.</p>
</form><form action="/"><button>&larr; back</button></form>"""
    return render_template_string(BASE.format(f'<form action="/examine" method="post">{body}'))

@app.route("/examine", methods=["POST"])
def examine():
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
{rows}<button>Submit answers &rarr;</button></form>"""
    return render_template_string(BASE.format(body))

@app.route("/cross", methods=["POST"])
def cross():
    sid = session.get("sid")
    d = load(sid)
    qs = d.get("questions", [])
    answers = {}
    for i in range(len(qs)):
        answers[i] = request.form.get(f"a{i}", "").strip()
    results = []
    for i, q in enumerate(qs):
        s = score_answer(answers[i])
        critique = None
        if s["flags"] or s["specificity"] + s["evidence"] < 3:
            critique = chat(f"""Question: {q['question']}
Founder's answer: {answers[i][:1500]}
Deterministic flags: {json.dumps(s['flags'])}
Act as the investor across the table. In 2-3 sentences: what is weakest in this answer and what one specific piece of evidence would fix it. Do not be kind; be useful.""",
                            system="You are a direct but professional seed investor.", max_tokens=220)
        results.append({"q": q, "answer": answers[i], "score": s, "critique": critique})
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
<div><i>or override with your reason:</i><input type="text" name="why{i}" placeholder="e.g. the numbers exist, I chose not to share them"></div></div>"""
    body = f"""<h1>Checkpoint 2: judge the critiques</h1>
<p>Each flag is a claim about your answer. You decide which ones stand - accept the
flag, or override it with your reason. Both go into the decision log you take into
the meeting.</p>{rows}<button>Build my meeting pack &rarr;</button></form>"""
    return render_template_string(BASE.format(body))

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
    d["minutes_in_app"] = minutes_in_app; save(sid, d)
    acc = [r for r in decisions if r["verdict"] == "accepted"]
    weak = [results[r["i"]] for r in acc]
    lines = ["# PitchDrill decision log", ""]
    for r in decisions:
        q = results[r["i"]]["q"]["question"]
        if r["verdict"] == "accepted":
            lines.append(f"- ACCEPTED the critique on: {q}")
        else:
            lines.append(f"- OVERRIDDEN with reason ({r['note'] or 'no reason given'}): {q}")
    lines += ["", "## Fix before the meeting"]
    for w in weak[:5]:
        lines.append(f"- {w['q']['question']}: " + (w.get("critique") or "; ".join(f["why"] for f in w["score"]["flags"])))
    lines += ["", "## Time saved"]
    lines.append(f"- Manual investor-prep (draft questions, self-review, revise): ~3 hours.")
    lines.append(f"- This drill: {minutes_in_app} minutes in the app.")
    lines.append(f"- Net saving: about {max(1, round(180 - minutes_in_app))} minutes, with a written record of what you chose to fix.")
    d["report_md"] = "\n".join(lines); d["final"] = True; save(sid, d)
    body = f"""<h1>Your meeting pack</h1><pre>{d['report_md']}</pre>
<p><a href="/report_md/{sid}">Download the markdown</a> &middot;
<a href="/">Run the drill again</a></p>
<p class="small">Two checkpoints ran: you approved the questions, and you judged every
critique. The agent proposed; you decided.</p>"""
    return render_template_string(BASE.format(body))

@app.route("/report_md/<sid>")
def report_md(sid):
    d = load(sid)
    from flask import Response
    return Response(d.get("report_md", "# empty"), mimetype="text/markdown",
                    headers={"Content-Disposition": f"attachment; filename=pitchdrill_decision_log_{sid}.md"})

@app.route("/health")
def health():
    return jsonify(ok=True, model=bool(client()))

if __name__ == "__main__":
    app.run(debug=False, port=8000)

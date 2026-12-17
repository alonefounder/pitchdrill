# PitchDrill - investor-meeting drill for early-stage founders

An AI agent that prepares founders for investor meetings without deciding anything for
them. Built for the **AI Agents for Founders Challenge - HETIC 2026**.

**The founder task it takes over:** investor-prep is hours of unstructured self-review.
PitchDrill turns it into a 30-45 minute structured drill and leaves a written decision
log the founder carries into the meeting.

**Human checkpoints (by design, not by afterthought):**
1. **Checkpoint 1 - question approval.** The agent drafts the 8-10 hardest investor
   questions from the founder's own material, each with its rationale and what a weak
   answer looks like. The founder edits, removes, or approves each question. The drill
   runs only on approved questions.
2. **Checkpoint 2 - critique adjudication.** After the founder answers, the agent flags
   vague claims (quoting the exact phrase), scores specificity and evidence, and drafts
   pushback. The founder accepts each flag or overrides it with a written reason. Both
   verdicts go into the decision log.

**What the human decides:** which questions are real, what answer they will stand
behind, and which critiques are right. The agent proposes; the founder decides.

**Equal Access AI Policy compliance:** runtime uses OpenRouter's free-model router
(free tier, no paid credits, no premium subscriptions). A deterministic scoring layer
(regex rules for hedging, unquantified claims, missing numbers) does the first pass
offline, so the app stays fully usable even if the model call fails, and keeps token
spend at a few thousand per run.

**AI-assisted building declaration:** the code and rules were drafted with AI coding
assistance and reviewed by the team; the full disclosure (models, roles, token
estimates) ships in the Devpost submission.

## Run it

```bash
pip install -r requirements.txt
cp secrets.example.json secrets.json   # paste an OpenRouter free-tier key
python app.py                          # http://localhost:8000
```

Deployed demo: see the Devpost submission (free to test, no signup).

## Architecture

Browser (Flask server-rendered pages, no JS framework)
  -> /questions  : LLM drafts question set (JSON) ; fallback deterministic bank
  -> /cross      : deterministic scorer first pass -> LLM critique only for flagged answers
  -> /report     : decision log + time-saved report (markdown download)
Sessions: flat JSON per session id on server disk. No third-party trackers, no data leaves the server except the model calls.

MIT license.

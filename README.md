# MyoAssist

An educational muscle health and movement care website. MyoAssist combines a guided symptom assessment, safety-screened mobility education, an assistant, and personal progress tracking.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
python app.py
```

When `DATABASE_URL` is set to a Neon PostgreSQL connection string, MyoAssist uses Neon. Without it, local development uses SQLite. Set `MYOASSIST_SECRET_KEY` to a private random value before deployment.

## Deploy on Vercel

Import this repository in Vercel using the repository root. Add `DATABASE_URL` and `MYOASSIST_SECRET_KEY` as encrypted environment variables for Production, Preview, and Development. Vercel uses `vercel.json` and `requirements.txt` to serve the Flask app.

## Features included

1. Select muscle regions on interactive front and back body views.
2. Complete guided symptom and pain questions.
3. Review transparent rule-based assessment feedback and safety flags.
4. Browse region-matched mobility exercises with durations and precautions.
5. Use guided timers, save exercises, and record completed sessions.
6. Ask the educational assistant questions using its built-in knowledge base.
7. Create an account, sign in, and sign out.
8. Track pain history and personal progress.
9. Store hosted user data in Neon PostgreSQL.
10. Use the responsive website on mobile or desktop.

MyoAssist is educational. It does not diagnose or replace advice from a qualified health professional.

# Deploying ClearCompile

ClearCompile is a single Python web service (FastAPI). Render's free tier works well, and it keeps the project off your limited Hostinger website slots.

## Render (free)

1. Push the repo to GitHub (`Noufil69/clearcompile`).
2. On render.com: **New → Blueprint**, then pick the repo. `render.yaml` sets everything up.
   (Or **New → Web Service** with build command `pip install -r requirements.txt` and start command `uvicorn server.app:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'`.)
3. Under **Environment**, add `ANTHROPIC_API_KEY` in Render's dashboard. Never put it in the repo.
   If you leave it empty, the app runs on built-in explanations only, which costs nothing.
4. Health check path: `/api/health`.

The free tier sleeps after about 15 minutes idle, so the first visit takes around 30–50 seconds to wake up. The other portfolio apps on Render behave the same way.

## Custom subdomain: clearcompile.noufilnaveed.com

1. In Render: **Settings → Custom Domains → Add** `clearcompile.noufilnaveed.com`. Render shows a target such as `clearcompile.onrender.com`.
2. In Hostinger: **Domains → DNS / Nameservers → Add record**
   - Type: `CNAME`
   - Name: `clearcompile`
   - Target: the `.onrender.com` address Render showed you
3. Wait for DNS to update (usually a few minutes). Render issues the HTTPS certificate automatically.

## Portfolio tile

Add a project card on noufilnaveed.com that links to `https://clearcompile.noufilnaveed.com` and to the GitHub repo. Suggested copy:

> **ClearCompile**: a MiniC compiler (lexer, recursive-descent parser with error recovery, type checker, interpreter) whose error messages are explained by Claude. Every AI-suggested fix is verified by recompiling before it is shown. Python · FastAPI · Claude API · pytest.

## Docker (any host)

```powershell
docker build -t clearcompile .
docker run -p 8000:8000 -e ANTHROPIC_API_KEY=your-key clearcompile
```

## Cost control

- `CLEARCOMPILE_MODEL` defaults to `claude-haiku-5-5`, the cheapest current model.
- `LLM_DAILY_CAP` (default 400 explained errors per day) and `LLM_PER_IP_PER_HOUR` (default 30) cap spending. Past the cap, users get built-in explanations.
- Also set a monthly spend limit in the Anthropic Console as a hard backstop.

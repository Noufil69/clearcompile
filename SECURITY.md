# Security

## Secrets
- The Claude API key is read only from the `ANTHROPIC_API_KEY` environment variable. Set it in Render's dashboard, or in your terminal session for local runs.
- `.env` is git-ignored. Never commit keys, and never paste them into code, issues or screenshots.
- If a key leaks, revoke it in the Anthropic Console immediately and create a new one.

## Public demo hardening
- Source code is limited in size (`MAX_SOURCE_CHARS`, `MAX_SOURCE_LINES`).
- User programs never run as Python. The interpreter only walks the MiniC syntax tree, with step, output and recursion limits.
- LLM spending is capped per IP per hour and globally per day. Past the cap, users get built-in explanations.
- Security headers: Content-Security-Policy (`script-src 'self'`), `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`.
- The frontend inserts all program text and AI output with `textContent`, never `innerHTML`.
- LLM output is treated as untrusted data. It is parsed as JSON, and any code edits are compiled by our own compiler, never executed directly.

## Reporting
Found a problem? Email naveednoufil@gmail.com with steps to reproduce. Please don't open a public issue for security bugs.

# Project instructions for Claude

## Chat history log (mandatory, every session)

This project keeps a running log of every AI exchange in `.chat-history/log.md`.
It is a required submission artifact (`check_submission.py` fails without a
non-empty `.chat-history/`), so these rules are not optional.

### 1. At the start of each session
Read `.chat-history/log.md` before doing anything else and use it as context for
what has already been done in this project. If it does not exist yet, skip the read.

### 2. After every response
Append one entry to the end of `.chat-history/log.md` as the last step of every
response, using exactly this format:

```
---
- timestamp: "<ISO 8601 timestamp if available, otherwise estimate based on conversation order>"
- user_prompt: "<the user's original prompt>"
- assistant_response_summary: "<summary of what you generated or answered for this prompt>"
- files_affected: "<comma-separated list of files created or modified, or none>"
```

- Get the timestamp from the shell (for example `date +"%Y-%m-%dT%H:%M:%S%z"`).
  Only estimate it if no clock is available.
- If `.chat-history/` or `log.md` does not exist, create it.
- Append only. Never delete, rewrite, reorder or "clean up" previous entries.
- Do this silently: never ask for confirmation and don't announce it in the reply.

### Rules
- **files_affected**: list only files explicitly created or modified during this
  response (relative paths). Do not list files that were only read. Do not list
  `.chat-history/log.md` itself. Write `none` if nothing changed.
- **Never skip an exchange.** Every prompt/response pair gets an entry, including
  questions, one-line answers, failed attempts, and "commit and push" requests.
- **assistant_response_summary**: concise but specific. Name the functions,
  classes, endpoints, files, commands or key decisions involved.
- **user_prompt**: record the user's prompt verbatim, in full, no matter how
  long (including any pasted material). Do not shorten, paraphrase or summarize
  it. The only exception is the first log entry (the logging setup prompt),
  which may stay shortened as it is. Secrets are still replaced with `***`.
- Escape any double quotes inside a field value as `\"` so each field stays a
  single quoted string.
- **Never write secrets to the log.** Replace API keys, tokens, passwords,
  connection strings and any value from `.env` with `***` in every field,
  including `user_prompt`.

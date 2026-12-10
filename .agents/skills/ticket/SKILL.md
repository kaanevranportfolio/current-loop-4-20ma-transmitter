---
name: ticket
description: Start working a ticket when the user writes a ticket number or file name ("ticket 45", "/ticket 45", "T-45", "45", "T-045.md"), or a bare "ticket". The ticket is the instruction; do not ask what to do with it.
argument-hint: "[ticket number; empty picks the next ticket]"
version: "3.0.0"
---

# /ticket: work a ticket

Input: $ARGUMENTS (a number or name; may be empty). The protocol is in CLAUDE.md; this file only adds how to pick and how to stop.

## 1. Pick

With a number: 45, 045, T-45, T-045.md all mean `tickets/T-045.md`. If it does not exist, say so in one sentence, list INDEX.md, stop.

Without a number (or from /go), read the Status lines of `tickets/T-*.md` and take the first match:
1. PAUSED with a Decision written: the most recently changed.
2. OPEN with every dependency DONE: the lowest number.
3. BLOCKED whose dependencies are now DONE.
4. IN_PROGRESS: it may have been interrupted; ask in one sentence before taking it over.

If nothing matches: "No ticket waiting", or "T-NNN needs a decision; say check on Desktop".

## 2. Work

- Read INDEX.md and the ticket. Other files only if Input names them.
- Request (plus Decision, if any) is the whole job. If Decision says to close with the current result, fill Result, set DONE, do nothing else.
- OPEN or BLOCKED: check dependencies, then start. PAUSED without Decision: do not start. DONE: leave it.

## 3. Stopping: disk first, chat second

1. Set Status PAUSED and update INDEX.md.
2. Fill If paused: Why stopped (the error text or the question itself), Remaining (concrete steps), Decision needed (options A/B with your recommendation).
3. Then at most 3 lines in chat: ticket number, status, "details are in the ticket; say check on Desktop".

## 4. Finishing

Fill Result, set DONE, update INDEX.md, run `.venv\Scripts\python toolbox\ms\ms.py status --write`, commit ("T-NNN: short description"). Do not paste the status output into the ticket.

## Versiyon Doğrulaması (Script Öncesi Zorunlu)
- Skill sürümü: `3.0.0` (`SKILL_VERSION = "3.0.0"`).
- Bu skill kapsamında herhangi bir `.py` / `.ps1` / `.m` scriptini çalıştırmadan önce scriptteki `SKILL_VERSION` değerinin bu skill sürümü (`3.0.0`) ile eşleştiğini doğrula (`uv run --no-project python toolbox\verify_skill_version.py <SKILL.md> <script>` veya `--version` / `Select-String SKILL_VERSION`). Uyuşmazlık varsa scripti çalıştırma ve kullanıcıyı uyar.

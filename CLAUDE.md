# CLAUDE.md · pipeline project

## Language and tags
- Files are written in English. Reply in the engineer's language. Datasheet, standard and tool terms stay as printed.
- Tag every fact: [V] read in a document (only the engineer sets it) | [M] measured, with numbers | [C] calculated | [R] agent report | [A] assumption.

## Safety
- Nothing is deleted or overwritten; move or rename instead. Commit only under the ticket rule; if a tool prints a git command, show it, do not run it.
- Never read `.env`; never write a real API key into a file. Python: `.venv\Scripts\python`.
- Rules are not bent. On a conflict, stop and present the options.

## Milestones
- Roadmap: `milestones\MILESTONES.md`, written only through the `ms` skill. Current state: `milestones\STATUS.md` (12 lines; read this, not the roadmap).
- Design values live in `docs\VALUES.md`. Tickets and testbenches refer to it; do not restate values elsewhere.
- Files listed in a `milestones\freeze\Mn_*\MANIFEST.tsv` are sealed. If a ticket needs one changed, pause the ticket (Why stopped: sealed file). Reopening is the engineer's call.
- `freeze`, `reopen`, `scaffold` and `migrate` run only when the engineer types the command. If something looks ready, say so and stop.
- `milestones\APPROVALS.md` is written only by the engineer's `/approve`. Never infer an approval.
- If a ticket's milestone is not listed as Active in STATUS.md, its dependency is not frozen yet: do the work, tag new values [A], and say so in Result.

## Gate order
- Parts: datasheet -> D-number record -> vendor model (SHA-256 in `MODELS.md`) -> check-spice -> pin map PDF [V] -> standalone qualification run (LTspice required, QSPICE informative).
- Design: value [C] in VALUES.md -> simulation (vendor model byte-exact, never edited; rules in `docs\ARAYUZ.md`) -> figures -> criterion -> approval -> freeze.
- When a result looks wrong, check the model qualification evidence first, then the circuit values.

## Ticket protocol
- The unit of work is a ticket: `tickets\T-NNN.md`. A ticket is the instruction; do not ask what to do with it.
- "ticket 45", "T-45", "45" or a file name starts that ticket. "/go" or a bare "go" picks the next one (rules in the `ticket` skill).
- Only the coordinator writes Request and Decision. Only the worker writes Result, If paused and the Status line.
- Starting: set Status IN_PROGRESS and update `tickets\INDEX.md`. If a dependency is not DONE, set BLOCKED and stop.
- Resuming a PAUSED ticket: read Decision first; without one, do not start.
- Before stopping or asking anything: write the ticket first (Status PAUSED, Why stopped, Remaining, Decision needed), then at most 3 lines in chat. Never ask the engineer to copy an error or a status.
- Small ambiguity: make a reasonable assumption, record it under Assumptions, continue. A conflict with a rule is not a small ambiguity: pause.
- Finishing: fill Result, set Status DONE, update INDEX.md, run `.venv\Scripts\python toolbox\ms\ms.py status --write`, then commit ("T-NNN: short description").

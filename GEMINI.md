# GEMINI.md · pipeline project (v3)

## Language and tags
- Files are written in English (or project language where specified). Reply in the engineer's language. Datasheet, standard and tool terms stay as printed.
- Tag every fact: `[V]` verified by engineer with crop | `[K]` verified in primary source | `[S]` simulated (with ticket ID) | `[G]` observed on real board/repo | `[M]` measured, with numbers | `[C]` calculated | `[R]` agent report | `[A]` assumption.

## Safety
- Nothing is deleted or overwritten; move or rename instead. Commit only under the ticket rule; if a tool prints a git command, show it, do not run it.
- Never read `.env`; never write a real API key into a file. Python: `.venv\Scripts\python` (or `uv run --no-project` for plugin scripts).
- Rules are not bent. On a conflict, stop and present the options.

## Milestones
- Roadmap: `milestones\MILESTONES.md`, written only through the `ms` skill. Current state: `milestones\STATUS.md` (read this, not the roadmap).
- Design values live in `docs\VALUES.md`. Tickets and testbenches refer to it; do not restate values elsewhere.
- Files listed in a `milestones\freeze\Mn_*\MANIFEST.tsv` are sealed. If a ticket needs one changed, pause the ticket (Why stopped: sealed file). Reopening is the engineer's call.
- `freeze`, `reopen`, `scaffold` and `migrate` run only when the engineer types the command. If something looks ready, say so and stop.
- `milestones\APPROVALS.md` is written only by the engineer's `/approve`. Never infer an approval.
- If a ticket's milestone is not listed as Active in `STATUS.md`, its dependency is not frozen yet: do the work, tag new values `[A]`, and say so in Result.

## Gate order & PCB closed-loop
- Parts: datasheet -> D-number record -> vendor model (SHA-256 in `MODELS.md`) -> `check-spice` -> pin map PDF `[V]` -> standalone qualification run (`ltspice-sim` required, `qspice-sim` informative).
- PCB Layout (`pcb-recon` -> `pcb-design` skills):
  0. At project start, run `pcb-recon` for the core IC(s) to collect official vendor PDFs (`docs\ref\`) and trusted reference designs (`docs\ref\kicad\`); if an official PDF blocks automatic download after all technical paths are exhausted, report the missing docs for manual download without stalling.
  1. Read relevant `pcb-design/references/*.md` topic cards first.
  2. Extract project-specific rules with `toolbox\pcb-design\pdf_digest.py` (Level 1 PDFs) and `kicad_github_digest.py` (Level 2 KiCad repos) into `docs\layout_constraints.md` + `docs\layout_constraints.json`, and approve via `check-pdf`.
  3. After routing, run `toolbox\pcb-design\kicad_layout_audit.py <board.kicad_pcb> --constraints docs\layout_constraints.json --out docs\review\layout_audit.md` and resolve every `FAIL` (cross-check critical cross-sections with `toolbox\xs2d` and `openems-sim`).
- Design: value `[C]` in `VALUES.md` -> simulation -> figures -> criterion -> approval -> freeze.

## Ticket protocol
- The unit of work is a ticket: `tickets\T-NNN.md`. A ticket is the instruction; do not ask what to do with it.
- `"ticket 45"`, `"T-45"`, `"45"` or a file name starts that ticket. `"/go"` or a bare `"go"` picks the next one (rules in `.agents\skills\ticket\SKILL.md`).
- Only the coordinator writes Request and Decision. Only the worker writes Result, If paused and the Status line.
- Starting: set Status `IN_PROGRESS` and update `tickets\INDEX.md`. If a dependency is not `DONE`, set `BLOCKED` and stop.
- Resuming a `PAUSED` ticket: read Decision first; without one, do not start.
- Before stopping or asking anything: write the ticket first (Status `PAUSED`, Why stopped, Remaining, Decision needed), then at most 3 lines in chat. Never ask the engineer to copy an error or a status.
- Small ambiguity: make a reasonable assumption, record it under Assumptions, continue. A conflict with a rule is not a small ambiguity: pause.
- Finishing: fill Result, set Status `DONE`, update `INDEX.md`, run `.venv\Scripts\python toolbox\ms\ms.py status --write`, then commit (`"T-NNN: short description"`).

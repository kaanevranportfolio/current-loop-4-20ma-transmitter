---
name: ms
description: "Milestone roadmap for pipeline projects. Use when the user types /ms (status, new, revise, validate, freeze Mn, reopen Mn, verify, scaffold, migrate) or asks to create, revise, freeze or reopen milestones."
version: "3.0.0"
---

# /ms: the milestone roadmap

Input: $ARGUMENTS. The first word is the command; empty means `status`.

Tool: `toolbox\ms\ms.py` (stdlib only). Inside a project run it from the project root with `.venv\Scripts\python toolbox\ms\ms.py <command>`. A new project is created with `<root>\new_project.cmd <name>` (for example `C:\pipelines_v2`). For `migrate` use the template copy: `py -3.12 <root>\toolbox_template\ms\ms.py`. If the script or the venv is missing, stop and say so.

The model in three lines: every milestone closes with `freeze Mn` once its dependencies are frozen and its criteria are met. `reopen Mn` also reopens everything that depends on Mn and voids those approvals. Current state is always in `milestones\STATUS.md` (12 lines, written by the tool).

## Where each command runs

- **Desktop (coordinator, no shell on the engineer's computer):** `status` (read the file), `new`, `revise`, `validate` (in the sandbox).
- **VS Code (shell):** everything.
- `freeze`, `reopen`, `scaffold` and `migrate` run only in VS Code and only because the engineer typed the command. On Desktop, say "type `/ms <command>` in VS Code" and stop; do not open a ticket for it. If something merely looks ready, say so and stop.

## status

Desktop: read `milestones\STATUS.md` and show it as is. VS Code: run `status --write` and show the output as is. No commentary; at most one line naming the next step.

## new <topic>

Only when `milestones\MILESTONES.md` does not exist. If it exists, this is `revise`.

1. **Requirements.** Take what the engineer gave. If key items are missing, ask at most 4 questions in one go (input and output, load, the priority among ripple, efficiency and size, environment and board limits). Fill anything unanswered with a reasonable assumption tagged [A].
2. **Research at roadmap level.** Use the web for typical stages, design rules, application notes and standards. Never take a part value, limit or number from the web; those come through the datasheet gate. Record every source with URL and access date under Sources, tagged [R]. Mark what you could not verify as "not verified". Do not insist on sites that refuse access.
3. **Write from `toolbox\ms\MILESTONES_TEMPLATE.md`.** Its FORMAT comment is binding. Start from the 7 default milestones and rename, merge or split for the topic (4 to 12). Put a freeze where a later change gets expensive, not after every step: steps that iterate against each other (values, simulation, worst case) stay in one milestone. Every judgement is an `approval` criterion. Every tool verdict (verification table, ERC, DRC) is a `report` criterion.
4. **IC milestone, mandatory criteria:** datasheet downloaded and registered; vendor SPICE model downloaded with SHA-256; check-spice report; engineer-approved pin map [V]; a standalone LTspice qualification run that converged [M]; stock, lifecycle and derating as facts. QSPICE is informative.
5. **Decisions** such as topology and IC selection belong to the engineer. Name them in `Decision:`; never make them.
6. **Validate before saving.**
   - Desktop: stage `toolbox\ms\ms.py`, write the draft into a sandbox folder as `<tmp>/milestones/MILESTONES.md`, run `python3 ms.py validate --root <tmp>`, fix until it prints `validate: clean`, then commit the file to the project (no Write/Edit; stage, change in the sandbox, commit, check the size).
   - VS Code: write the file, run `validate`, fix until clean.
7. **Report** in at most 8 lines: number of milestones, assumptions [A], decisions waiting for the engineer, the first ticket to open.

## revise <what changed>

Read `MILESTONES.md` and `STATUS.md`. If the input is empty, ask in one sentence what changed.

- Milestones listed under Seals in STATUS.md are frozen: do not edit them. If the change touches one, stop and say which `/ms reopen Mn` is needed and what it will cascade to.
- Never renumber or reuse a criterion ID; approvals are keyed by ID. Add new IDs for new criteria.
- Bump `Rev`, validate as in step 6 above, and report what changed in 3 lines.

## freeze Mn (VS Code)

1. If `milestones\SUMMARY\Mn.md` is missing, write it first: at most 40 lines covering decisions, locked values (refer to `docs\VALUES.md` IDs, do not copy the table) and open risks. Show it to the engineer and wait.
2. Run `freeze Mn`. If it refuses, show the blockers as printed and stop. Do not fix them on your own initiative.
3. If the tool prints a git command, show it; do not run it.

## reopen Mn "reason" (VS Code)

The reason is required; if missing, ask in one sentence. Run `reopen Mn --reason "..."` and show the output as is: it lists every milestone that was reopened with it. Then say in one line what comes next: rework tickets where needed, then `/approve` and `/ms freeze` for each reopened milestone, in dependency order.

## verify, validate (read-only)

Run and show the output as is. If `verify` reports CHANGED on a sealed file: do not restore the file and do not suggest a fix; say "open a change ticket or `/ms reopen Mn`".

## scaffold <name> (VS Code)

One command does everything: `<root>\new_project.cmd <name>` (folder from the templates, Python environment, API key file, git repository with a first commit). It is safe to run again for the same name: finished steps are skipped. Delete nothing.

1. Run it and show its summary block as printed. Each line is `OK` or `ATTENTION` with the reason; do not try to fix an ATTENTION item on your own initiative, relay it.
2. Tell the engineer in one message: (a) open VS Code in `<root>\<name>` in a new session; (b) create a Desktop project whose instructions are the content of `COORDINATOR.md`, with folder access to `<root>\<name>` only; (c) first step on Desktop: `/ms new <topic>`.

## migrate (VS Code, existing v1 project)

Run the template copy with `migrate --root <project> --dry-run`, show the plan as is, and wait for the engineer's approval. Ask that the project be committed in git first. Then run without `--dry-run` and show the output, including the by-hand steps it prints.

## Rules

- Tool output is shown as printed. Add no commentary, no advice and no approval language; name the next step in one line.
- `milestones\APPROVALS.md` is written only by `/approve`. Never write it here and never infer an approval.
- Only this skill writes `MILESTONES.md`. Nothing is deleted.
- Tags: [V] read in a document (engineer only) | [M] measured | [C] calculated | [R] agent report | [A] assumption.
- If a rule conflicts with the request, do not bend it; present the options.

## Versiyon Doğrulaması (Script Öncesi Zorunlu)
- Skill sürümü: `3.0.0` (`SKILL_VERSION = "3.0.0"`).
- Bu skill kapsamında herhangi bir `.py` / `.ps1` / `.m` scriptini çalıştırmadan önce scriptteki `SKILL_VERSION` değerinin bu skill sürümü (`3.0.0`) ile eşleştiğini doğrula (`uv run --no-project python toolbox\verify_skill_version.py <SKILL.md> <script>` veya `--version` / `Select-String SKILL_VERSION`). Uyuşmazlık varsa scripti çalıştırma ve kullanıcıyı uyar.

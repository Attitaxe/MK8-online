## Project rules

The working rules for this repository are in `AGENTS.md`. It is written in Brazilian Portuguese and covers the build, verification, fidelity to the original game, private data, and Git and PR conventions. Read the sections that apply to your task before changing code. Its handoff section matches the one below.

## Agent handoff
<!-- agent-handoff:v3 -->

Several AI agents work on this project at different times, and none of them can see another agent's conversation. The git-ignored `.ai/` directory carries work from one agent to the next. Without it, an agent can redo finished work, undo something still in progress, or miss a blocker that someone already found.

### Pick up where others left off

Read these four short files before you start:

- `.ai/conversations/HANDOFF.md`: recent work by other agents, what is in progress, and blockers.
- `.ai/PLAN.md`: the current plan and the status of each task.
- `.ai/PROJECT.md`: the stack, the architecture and the conventions.
- `.ai/PATHS.md`: key files and reference documents.

If a file is missing, empty or still holds installer placeholder text, rebuild it from the project as it is now before you rely on it. The `agent-handoff` skill has templates for the expected formats.

### Leave a trail for the next agent

Before you end your final response, record enough that another agent could continue without asking you anything. Scale the write-up to the work:

- Every conversation gets an entry in `.ai/conversations/LOG.md`. For a question with no file changes, one line is enough.
- File changes, tests, investigations, plans and decisions also get a new entry at the top of `.ai/conversations/HANDOFF.md`. Give the branch and commits, what was verified and what comes next. They also get a session file with the details, at `.ai/conversations/sessions/YYYY-MM-DD/HHMMSS-agent-task-slug.md`. The name sorts by time and stays unique.
- An architecture or design decision goes in `.ai/conversations/decisions/`. A change to the project layout goes in `.ai/PATHS.md`, and a change in task status goes in `.ai/PLAN.md`.

Sign each entry with your agent name. Get timestamps from the system clock. Do not take them from model memory or from earlier entries, because those dates have been wrong before and entries are ordered by time. In PowerShell, use `Get-Date -Format 'yyyy-MM-dd HH:mm zzz'` and `Get-Date -Format 'yyyy-MM-dd/HHmmss'`. On Unix, use `date '+%Y-%m-%d %H:%M %Z'` and `date '+%Y-%m-%d/%H%M%S'`.

In your final response, tell the user whether you updated the handoff, so they know the record is current.

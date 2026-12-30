# Decisions

Newest last. With `CLAUDE.md`, this is the ground truth for goal drift reviews.

- **By:** User, Claude, or Claude + user (Claude proposed it, the user accepted).
- **Status:** Accepted, Default (Claude chose it, the user has not confirmed), or Superseded by D-xxx.

| ID | Date | Decision | Why | By | Status |
|---|---|---|---|---|---|
| D-001 | 2026-12-29 | Nothing is added to `main` directly; everything goes through a PR | User's rule | User | Accepted |
| D-002 | 2026-12-29 | Each milestone gets a PR, opened when it is done | User's rule | User | Accepted |
| D-003 | 2026-12-29 | Subagents review code and goal drift after every checkpoint | Catch bugs and drift early | User | Accepted |
| D-004 | 2026-12-29 | Every decision is recorded in this file | Ground truth for drift reviews | User | Accepted |
| D-005 | 2026-12-29 | Answers are concise, using tables and bullets | User's preference | User | Accepted |
| D-006 | 2026-12-29 | The existing code was committed to `main` once as the baseline | PRs need a starting point to compare against | Claude | Default |
| D-007 | 2026-12-29 | Milestones are M0 to M4, as listed in `CLAUDE.md` | Follows the README phases, plus setup and baseline fixes | Claude | Default |
| D-008 | 2026-12-29 | The user merges PRs, not Claude | Keeps final approval with the user | Claude | Default |
| D-009 | 2026-12-29 | Rust comes after the Docker sandbox | `RESEARCH_REPORT.md` contradicts itself: its summary puts Rust in Phase 3, while section 8 and the README put it in Phase 4 | Claude | Default |
| D-010 | 2026-12-29 | Claude asks exhaustive questions, then restates the plan in its own words before building | Both sides need the same understanding of the project | User | Accepted |

# Decisions

How this project was shaped, and by whom. Newest last. With `CLAUDE.md`, this is the ground truth for goal drift reviews.

- **By:** User, Claude, or Claude + user (Claude proposed it, the user accepted).
- **Status:** Accepted, Default (Claude chose it, the user has not confirmed), or Superseded by D-xxx. This is the only column that changes later.

| ID | Date | Decision | Why | By | Status |
|---|---|---|---|---|---|
| D-001 | 2026-12-29 | Nothing is added to `main` directly; everything goes through a PR | User's rule | User | Accepted |
| D-002 | 2026-12-29 | Each milestone gets a PR, opened when it is done | User's rule | User | Accepted |
| D-003 | 2026-12-29 | Subagents review code and goal drift after every checkpoint | Catch bugs and drift early | User | Superseded by D-013 and D-025 |
| D-004 | 2026-12-29 | Every decision is recorded in this file | Ground truth for drift reviews | User | Accepted |
| D-005 | 2026-12-29 | Answers are concise, using tables and bullets | User's preference | User | Accepted |
| D-006 | 2026-12-29 | The existing code was committed to `main` once as the baseline | PRs need a starting point to compare against | Claude | Default |
| D-007 | 2026-12-29 | Milestones are M0 to M4, as listed in `CLAUDE.md` | Follows the README phases, plus setup and baseline fixes | Claude | Superseded by D-023 |
| D-008 | 2026-12-29 | The user merges PRs, not Claude | Keeps final approval with the user | Claude | Accepted 2026-12-30 |
| D-009 | 2026-12-29 | Rust comes after the Docker sandbox | `RESEARCH_REPORT.md` contradicts itself: its summary puts Rust in Phase 3, while section 8 and the README put it in Phase 4 | Claude | Accepted 2026-12-30 |
| D-010 | 2026-12-29 | Claude asks exhaustive questions, then restates the plan in its own words before building | Both sides need the same understanding of the project | User | Accepted |
| D-011 | 2026-12-29 | The GitHub repo is public | GitHub's free plan only enforces branch protection on public repos, and others can follow the project | Claude + user | Accepted |
| D-012 | 2026-12-29 | The project answers one question: is Rust worth it for real RAG systems? "No, use Python" is a good result | The user has heard Rust is faster and wants to know if that holds in practice | User | Accepted |
| D-013 | 2026-12-29 | A `tester` agent joins the reviews and tries to break the code | Catch edge cases that reading the code misses | Claude + user | Accepted |
| D-014 | 2026-12-29 | Claude does the research, coding and testing; the user writes no Rust | The user does not know Rust and wants little hands-on work | User | Accepted |
| D-015 | 2026-12-29 | Refusing is correct when a question is dangerous or its answer is not in the documents. It lowers the score when the answer is there | The old score passed almost everything, so it hid wrong answers | User | Accepted |
| D-016 | 2026-12-29 | Priorities are accuracy, then speed, then security | Accuracy matters most; a closed container covers much of the security | User | Accepted |
| D-017 | 2026-12-29 | Only the slow parts move to Rust, not the whole service | A full rewrite would take too long | User | Accepted |
| D-018 | 2026-12-29 | Use public data only, starting small and adding SciFact later | The user has no documents of their own and wants the system working first | User | Accepted |
| D-019 | 2026-12-29 | Start with local models; Google Colab comes later through an MCP server the user will add | Some models may not fit this machine | User | Accepted |
| D-020 | 2026-12-29 | Restart from zero: delete the old code and research, keep the goal and the way of working | User's choice. Claude had recommended keeping both and fixing the gaps | User | Accepted |
| D-021 | 2026-12-29 | Compare three versions: pure Python, Python with ready-made fast libraries, Python with custom Rust | Most teams would try a ready-made library before writing Rust, so two versions could flatter Rust | Claude + user | Accepted |
| D-022 | 2026-12-29 | Rust passes if full answers arrive at least 20% faster, or one machine handles at least twice the users, with no accuracy drop | Set before measuring, so the conclusion stays honest | Claude + user | Accepted |
| D-023 | 2026-12-30 | Milestones are M0 to M6, one PR each: setup, research, Python RAG in Docker, real data and models, fast libraries, Rust, final answer | Follows from the restart and the three versions | Claude + user | Accepted |
| D-024 | 2026-12-30 | Lint and strict type checks for Python and Rust, including where the two meet | Keep data types intact | User | Accepted |
| D-025 | 2026-12-30 | Four separate subagents: test review, code review, goal drift and testing | Each does one job without being influenced by the others | User | Accepted |
| D-026 | 2026-12-30 | The guardrails listed in `milestones/M0.md` are adopted | The user asked Claude to suggest ways to keep bugs out | Claude + user | Accepted |
| D-027 | 2026-12-30 | API keys and security information are always encrypted, and never put in the repo | Prevent leaks | User | Accepted |
| D-028 | 2026-12-30 | Personal data is removed from PRs. If it is needed, the user must approve that exact item explicitly | Prevent leaks through implied consent | User | Accepted |
| D-029 | 2026-12-30 | Tests come before code and cover 100% of a milestone's requirements; a separate subagent checks them | Make sure what was asked for is what gets built | User | Accepted |
| D-030 | 2026-12-30 | Before each milestone, the user explains in their own words what it is for and which features it adds. "Approved" is not enough | Make sure both sides understand the same thing | User | Accepted |

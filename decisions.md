# Decisions

How this project was shaped, and by whom. Newest last. With `CLAUDE.md`, this is the ground truth for goal drift reviews.

- **By:** User or Model, whoever came up with it.
- **Type:** Explicit (the user asked for it or clearly agreed to it) or Implicit (the model assumed it). Goal drift reviews check whether each Implicit decision serves the goal.
- **Status:** Accepted, Not confirmed, or Superseded by D-xxx. This is the only column that changes later.

| ID | Date | Decision | Why | By | Type | Status |
|---|---|---|---|---|---|---|
| D-001 | 2026-12-29 | Nothing is added to `main` directly; everything goes through a PR | User's rule | User | Explicit | Accepted |
| D-002 | 2026-12-29 | Each milestone gets a PR, opened when it is done | User's rule | User | Explicit | Accepted |
| D-003 | 2026-12-29 | Subagents review code and goal drift after every checkpoint | Catch bugs and drift early | User | Explicit | Superseded by D-013 and D-025 |
| D-004 | 2026-12-29 | Every decision is recorded in this file | Ground truth for drift reviews | User | Explicit | Accepted |
| D-005 | 2026-12-29 | Answers are concise, using tables and bullets | User's preference | User | Explicit | Accepted |
| D-006 | 2026-12-29 | The existing code was committed to `main` once as the baseline | PRs need a starting point to compare against | Model | Implicit | Not confirmed |
| D-007 | 2026-12-29 | Milestones are M0 to M4, as listed in `CLAUDE.md` | Follows the README phases, plus setup and baseline fixes | Model | Implicit | Superseded by D-023 |
| D-008 | 2026-12-29 | The user merges PRs, not Claude | Keeps final approval with the user | Model | Explicit | Accepted 2026-12-30 |
| D-009 | 2026-12-29 | Rust comes after the Docker sandbox | `RESEARCH_REPORT.md` contradicts itself: its summary puts Rust in Phase 3, while section 8 and the README put it in Phase 4 | Model | Explicit | Accepted 2026-12-30 |
| D-010 | 2026-12-29 | Claude asks exhaustive questions, then restates the plan in its own words before building | Both sides need the same understanding of the project | User | Explicit | Accepted |
| D-011 | 2026-12-29 | The GitHub repo is public | GitHub's free plan only enforces branch protection on public repos, and others can follow the project | Model | Explicit | Accepted |
| D-012 | 2026-12-29 | The project answers one question: is Rust worth it for real RAG systems? "No, use Python" is a good result | The user has heard Rust is faster and wants to know if that holds in practice | User | Explicit | Accepted |
| D-013 | 2026-12-29 | A `tester` agent joins the reviews and tries to break the code | Catch edge cases that reading the code misses | Model | Explicit | Accepted |
| D-014 | 2026-12-29 | Claude does the research, coding and testing; the user writes no Rust | The user does not know Rust and wants little hands-on work | User | Explicit | Accepted |
| D-015 | 2026-12-29 | Refusing is correct when a question is dangerous or its answer is not in the documents. It lowers the score when the answer is there | The old score passed almost everything, so it hid wrong answers | User | Explicit | Accepted |
| D-016 | 2026-12-29 | Priorities are accuracy, then speed, then security | Accuracy matters most; a closed container covers much of the security | User | Explicit | Accepted |
| D-017 | 2026-12-29 | Only the slow parts move to Rust, not the whole service | A full rewrite would take too long | Model | Explicit | Accepted |
| D-018 | 2026-12-29 | Use public data only, starting small and adding SciFact later | The user has no documents of their own and wants the system working first | Model | Explicit | Accepted |
| D-019 | 2026-12-29 | Start with local models; Google Colab comes later through an MCP server the user will add | Some models may not fit this machine | User | Explicit | Accepted |
| D-020 | 2026-12-29 | Restart from zero: delete the old code and research, keep the goal and the way of working | User's choice. Claude had recommended keeping both and fixing the gaps | User | Explicit | Accepted |
| D-021 | 2026-12-29 | Compare three versions: pure Python, Python with ready-made fast libraries, Python with custom Rust | Most teams would try a ready-made library before writing Rust, so two versions could flatter Rust | Model | Explicit | Accepted |
| D-022 | 2026-12-29 | Rust passes if full answers arrive at least 20% faster, or one machine handles at least twice the users, with no accuracy drop | Set before measuring, so the conclusion stays honest | Model | Explicit | Accepted |
| D-023 | 2026-12-30 | Milestones are M0 to M6, one PR each: setup, research, Python RAG in Docker, real data and models, fast libraries, Rust, final answer | Follows from the restart and the three versions | Model | Explicit | Accepted |
| D-024 | 2026-12-30 | Lint and strict type checks for Python and Rust, including where the two meet | Keep data types intact | User | Explicit | Accepted |
| D-025 | 2026-12-30 | Four separate subagents: test review, code review, goal drift and testing | Each does one job without being influenced by the others | User | Explicit | Accepted |
| D-026 | 2026-12-30 | The guardrails listed in `milestones/M0.md` are adopted | The user asked Claude to suggest ways to keep bugs out | Model | Explicit | Accepted |
| D-027 | 2026-12-30 | API keys and security information are always encrypted, and never put in the repo | Prevent leaks | User | Explicit | Accepted |
| D-028 | 2026-12-30 | Personal data is removed from PRs. If it is needed, the user must approve that exact item explicitly | Prevent leaks through implied consent | User | Explicit | Accepted |
| D-029 | 2026-12-30 | Tests come before code and cover 100% of a milestone's requirements; a separate subagent checks them | Make sure what was asked for is what gets built | User | Explicit | Accepted |
| D-030 | 2026-12-30 | Before each milestone, the user explains in their own words what it is for and which features it adds. "Approved" is not enough | Make sure both sides understand the same thing | User | Explicit | Accepted |
| D-031 | 2026-12-30 | Every decision is labelled User or Model, and Explicit or Implicit. The model never presents its own decision as the user's. Older entries were relabelled to match | The log must show honestly who decided what | User | Explicit | Accepted |
| D-032 | 2026-12-30 | The goal drift reviewer checks whether Implicit decisions serve the goal | Catch drift that comes from the model's own assumptions | User | Explicit | Accepted |
| D-033 | 2026-12-30 | Create a system prompt that sets up the same guardrails in any project, whatever its tools | The rules made here are generic | User | Explicit | Accepted |
| D-034 | 2026-12-30 | The question and restatement skills are generic and shared by all projects, not kept in this one | Every project should start by reaching the same understanding | User | Explicit | Accepted |
| D-035 | 2026-12-30 | The system prompt is kept with the user's shared skills, not in this repo | It serves other projects, not the Rust question | Model | Implicit | Not confirmed |
| D-036 | 2026-12-30 | Secrets can never be approved for publishing, even encrypted ones | Stricter than the encryption the user asked for; the user agreed when reviewing M0 | Model | Explicit | Accepted |
| D-037 | 2026-12-30 | Milestone acceptance starts with "Accept milestone N" and personal data approval with "I approve publishing" | A hook can recognise these phrases in the user's own message | Model | Explicit | Accepted |
| D-038 | 2026-12-30 | Milestone 0 accepted. In the user's words: "its purpose is to basically set the groundwork for the project [...] to put in the rules and the safety checks before any RAG code is written, so that Claude can build the project [...] and make as fewer mistakes as possible" | Required by D-030 | User | Explicit | Accepted |
| D-039 | 2026-12-30 | The model judged the M0 explanation sufficient by combining it with the user's previous message, which went through the features group by group. What M0 leaves out was only touched on, so the model stated it back | Asking a third time would add little | Model | Implicit | Not confirmed |
| D-040 | 2026-12-30 | M0 is exempt from the milestone and tests-first hooks until it is merged, because those hooks are built during M0. The steps are still followed by hand | The hooks cannot check work done before they existed | Model | Implicit | Not confirmed |
| D-041 | 2026-12-30 | If Claude tries to merge a PR, the user is asked to confirm first | Backs up D-008 | Model | Implicit | Not confirmed |
| D-042 | 2026-12-30 | Names and addresses inside text are found by `code-reviewer` reading every change, not by the scanner | Patterns cannot find them reliably; the approved plan said the same | Model | Explicit | Accepted |
| D-043 | 2026-12-30 | The scanner covers four kinds of ID number: US SSN, Canadian SIN, UK National Insurance and IBAN. Other kinds are not scanned for | "ID numbers" was not defined, and no scanner can cover every country | Model | Implicit | Superseded by D-045 |
| D-044 | 2026-12-30 | Every review keeps in mind what this project is and what data it handles. A separate step judges whether each finding matters here before anything is fixed | 14 test reviews found many generic problems that do not matter to a learning project with public data | User | Explicit | Accepted |
| D-045 | 2026-12-30 | No checks for social security, IBAN or similar numbers | Nobody puts their own in public data, so the checks only take up space | User | Explicit | Accepted |
| D-046 | 2026-12-30 | Phone and card number checks are dropped too. The scanner looks for emails, home folders and author names | Same reason as D-045. This narrows the approved plan, which named phone and card numbers | Model | Implicit | Not confirmed |
| D-047 | 2026-12-30 | The judging step is a fifth agent, `finding-judge`. "What this project handles" in `CLAUDE.md` is what it and the reviewers judge against | Carries out D-044 | Model | Implicit | Not confirmed |
| D-048 | 2026-12-30 | One full review and one check of the fixes. If something important is still open, the user decides | A fresh reviewer always finds something, so rounds need a limit | Model | Implicit | Superseded by D-057 |
| D-049 | 2026-12-30 | Tests for tag messages, separate committers, unusual file types and similar rare cases are removed | They do not fit how this project is used | Model | Implicit | Not confirmed |
| D-050 | 2026-12-30 | The guardrails' own tests run on GitHub for every PR and by hand before a review, not on every commit | They take about 24 minutes on this laptop. Every other check still runs on each commit | Model | Implicit | Not confirmed |
| D-051 | 2026-12-30 | A made-up private key in a test file is replaced in the branch's unpublished commits | The secret scan refuses it in the history too, and there is no approval for secrets | Model | Implicit | Accepted 2026-12-30 |
| D-052 | 2026-12-30 | GitHub runs the checks on Linux, while development is on Windows | Linux runs are faster, and the Docker containers will be Linux too | Model | Implicit | Superseded by D-054 |
| D-053 | 2026-12-30 | The unused `ragas` package is removed from the old code's optional extras | It pulls in `pillow`, whose every version has a known flaw with no fix yet. No code imports it | Model | Implicit | Not confirmed |
| D-054 | 2026-12-30 | GitHub runs every check on both Linux and Windows, and both must pass | The user asked to confirm that the guardrails behave the same on any system. They have only been run on Windows. Both are free for public repos | Model | Implicit | Not confirmed |
| D-055 | 2026-12-30 | The first push that creates `main` on GitHub uses the approvals given for the setup branch. After that, `main` accepts no direct push | The same personal details are in both, and that push could otherwise never be approved | Model | Implicit | Not confirmed |
| D-056 | 2026-12-30 | Of the 14 findings in the M0 reviews, 8 are fixed and 6 are dropped, as `finding-judge` advised | Dropped: a leftover phrase in a reviewer's instructions, approving two items in one message, reading the hook setting, keys from Groq, leftovers of a killed commit, and noise from `git gc` | Model | Implicit | Not confirmed |
| D-057 | 2026-12-30 | Fixes are checked in as many follow-up rounds as needed, as long as each round makes sense for this project | The user objected to the pointless rounds behind the 14 reviews, not to follow-ups. The limit in D-048 was the model's own idea | User | Explicit | Accepted |
| D-058 | 2026-12-30 | An approval also counts when its ID is typed without the hyphen, and Claude is told when an approval was not recorded | The user typed "PII 560333" and nothing said it had not counted. The item is named just as clearly | Model | Implicit | Not confirmed |
| D-059 | 2026-12-30 | An approval counts only when it starts its sentence, after at most a short "yes" or "ok" | Asking about the phrase without a question mark counted as approving. Approval must be explicit (D-028) | Model | Implicit | Superseded by D-060 |
| D-060 | 2026-12-30 | An approval to publish counts only as a message of its own: nothing but the phrase with its IDs and words such as "yes" or "please". A reason or another request in the same message means sending it again | Three rounds of guessing what a sentence means each let another question through. Now unknown wording is refused | Model | Implicit | Not confirmed |

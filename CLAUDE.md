# Python vs Rust RAG

## Goal
Give an honest, public answer to **"Is Rust worth it for a real RAG system?"** "No, just use Python" is a good result. This is a learning project, not a product. The system should look and work like one in production, from adding documents to showing the answer, but it is never put online for users.

The second purpose is to show how well this guardrails-first way of working does. What the research found is in [RESEARCH_REPORT.md](RESEARCH_REPORT.md), and what the guardrails and agents caught, missed and cost is in [METHOD_REPORT.md](METHOD_REPORT.md).

| Topic | Agreed |
|---|---|
| Versions compared | 1) Pure Python, 2) Python with ready-made fast libraries and a vector database, 3) version 2 with custom Rust for the slow parts only. Versions 2 and 3 use the same database |
| Rust must beat | Version 2. The comparison with version 1 is reported as well |
| Verdict on answering | Rust is worth it if full answers take at least 20% less time (10 seconds becomes 8), **or** one machine handles at least twice the users, with no drop in accuracy |
| Verdict on adding documents | Rust is worth it if a daily update takes at least 20% less time, with no drop in accuracy |
| Daily updates | 1% to 5% new documents. Above 5%, the test questions are updated and the answers checked again |
| If the model fails | Try once more, switch to a second local model, then show a clear error |
| Priorities | Accuracy, then speed, then security |
| Fair comparison | Same data, settings, container and free, open model for all three. No paid online models |
| Refusals | Refusing is right if the question is dangerous or the answer is not in the documents. It is wrong if the answer is there. Each case is scored separately |

## What this project handles
Every check and review must fit this list. A risk that cannot occur here is not worth a test, a check or a finding.

| Here | Not here |
|---|---|
| Public datasets such as SciFact, and documents we make up | Customer, medical, financial or government records |
| The user's own details: name, email, GitHub username, home folder path | Other people's phone, card, bank or ID numbers |
| API keys for models and Google Colab | Payments, logins or user accounts |
| Python, Rust, Docker and settings files, on one Windows laptop and GitHub | A public service or a production system |

## Milestones
| ID | Milestone | Done when |
|---|---|---|
| M0 | Project setup | Repo is public, `main` is protected, all guardrails work |
| M1 | Clean slate and new research | Old code and report are gone, the new report has checked sources |
| M2 | Python RAG and scoring, in Docker, with adding documents and a simple web page | Runs in a closed container with correct refusal scoring on a small test set |
| M3 | Guardrails, public data, real models, daily updates and model failures | SciFact baseline saved, using local models or Google Colab. The system keeps working during an update and when a model fails |
| M4 | Ready-made fast libraries version | Same tests pass, results compared |
| M5 | Custom Rust version | Same tests pass, results compared |
| M6 | Security tests and final answer | The final report gives both verdicts |
| M7 | The best pipeline we can build, whether or not Rust won | It beats the best earlier version in accuracy or speed, and is no less secure |

**Update `METHOD_REPORT.md` in every milestone:** each problem, what caught it, what slipped through, and where a hook or agent cost more than it helped. Name the Claude model that did the work.

Each milestone follows the `milestone-start` skill: requirements, the user's acceptance in their own words, tests, test review, code, reviews, pull request.

## Answers
- Be as concise as possible and get to the point.
- Prefer tables and bullet points. Avoid long pages of text.

## Questions
- Asking the user questions is encouraged. Ask rather than guess.
- Before starting a milestone or an unclear task, use the `align-questions` skill, then confirm with `in-your-own-words` (both are shared skills, not in this repo).

## Git
- **Nothing is added to `main` directly. Everything goes through a pull request.** Hooks enforce this; never bypass them.
- Use one branch per milestone, such as `feat/m1-baseline`, and commit at each checkpoint.
- When a milestone is done, push the branch and open its PR without being asked. Use the PR template.
- The user merges PRs. Do not merge one unless they ask.
- In a new clone, run `git config core.hooksPath .githooks`.

## Checkpoints
A checkpoint is a piece of work that can be verified by running it.
- After each one, run the `checkpoint-review` skill before starting the next.
- Run it again before opening a milestone PR.
- `finding-judge` checks every finding against "What this project handles" before anything is fixed.
- One full review, then as many checks of the fixes as are needed. Each check covers only the fixes and has to make sense for this project.
- If the rounds keep finding new problems instead of finishing, stop and fix the cause, as with the 14 test reviews of M0 (D-044).

## Decisions
- Record every decision in `decisions.md` when it is made, whether the user or Claude made it.
- Label each one **User** or **Model** (who came up with it), and **Explicit** (the user asked for it or clearly agreed) or **Implicit** (you assumed it). If unsure, it is Implicit.
- Never present your own decision as the user's. When reporting work, list your implicit decisions separately.
- This includes changes of direction, their cause (such as a limitation), and whether the user accepted them.
- Ask the user before changing direction.
- Do not rewrite old entries. Add a new one and mark the old one as superseded.

## Guardrails
| Rule | Enforced by |
|---|---|
| No project code before the milestone is accepted and its tests are reviewed | `gates.py`, commit hook |
| No secret is committed or pushed. There is no approval for this | commit and push hooks, GitHub |
| API keys are read only through `tools/keystore.py`, and other machines only over `https` | `tools/check.py` |
| Personal data is removed. If it is needed, the user types "I approve publishing" with the item's ID | push hook, `gates.py` |
| Formatting, lint, strict types and tests pass | edit and commit hooks, GitHub |
| A PR opens only after `code-reviewer`, `goal-drift-reviewer` and `tester` pass that exact commit | `gates.py` |
| Changing a guardrail needs the user's OK once M0 is merged | `gates.py` |

- Approvals come only from the user's own typed messages. Never write, infer or simulate one.
- If a hook blocks valid work, say so, then fix the hook and its tests. Never work around it.
- Every fixed bug gets a test. Use the `systematic-debugging` skill.

## Commands
```powershell
uv sync                                             # install the locked packages
uv run --frozen python tools/check.py               # every check
uv run --frozen python tools/check.py --only types  # one check
uv run --frozen pytest tests/hooks tests/tools -n 4 # the guardrails' own tests, slow
```

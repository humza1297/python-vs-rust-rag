# Python vs Rust RAG

## Goal
Measure what changes in **speed, accuracy and security** when the slow parts of a Python RAG system move to Rust. This is a learning and benchmarking project, not a product.

**The comparison must be fair:** same data, settings, models and API for both versions. Only the backend behind `src/rag_sandbox/backends/base.py` changes.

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
| M0 | Project setup | Rules, hooks and review skill work |
| M1 | Trustworthy Python baseline (finishes Phase 2) | Known evaluation gaps are fixed and a baseline is saved |
| M2 | Docker sandbox and model/settings sweep (Phase 3) | Pinned containers, load tests and a sweep report |
| M3 | Rust backend (Phase 4) | Same tests pass on both backends, with a comparison report |
| M4 | Security tests (Phase 5) | Side-by-side security report |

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
- One full review, then one check of the fixes. If something important is still open after that, ask the user instead of starting another round.

## Decisions
- Record every decision in `decisions.md` when it is made, whether the user or Claude made it.
- Label each one **User** or **Model** (who came up with it), and **Explicit** (the user asked for it or clearly agreed) or **Implicit** (you assumed it). If unsure, it is Implicit.
- Never present your own decision as the user's. When reporting work, list your implicit decisions separately.
- This includes changes of direction, their cause (such as a limitation), and whether the user accepted them.
- Ask the user before changing direction.
- Do not rewrite old entries. Add a new one and mark the old one as superseded.

## Commands
```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m rag_sandbox.eval.runner --configs configs/hybrid_rrf.yaml --out results/run.json
```

# Is Rust worth it for a real RAG system?

A RAG system looks up documents and lets a language model answer from them. People often say that Rust is faster than Python. This project measures whether that matters for a whole RAG system, from adding new documents to showing the answer on a web page. "No, just use Python" is a good result.

The system is built to work like one in production, but it is a showcase and is never put online for users.

It has a second purpose: to show how well a guardrails-first way of building software with AI works.

## What is compared
| Version | What it is |
|---|---|
| 1. Python | Plain Python |
| 2. Fast libraries | Python with ready-made libraries that are already fast, and a vector database |
| 3. Custom Rust | Version 2 with our own Rust for the slow parts only, and the same database |

All three use the same free, open model, data and settings, in the same container.

Rust must beat version 2, because most teams already use fast libraries. There are two verdicts, both with no drop in accuracy:

- **Answering:** Rust is worth it if a full answer takes at least 20% less time (10 seconds becomes 8), **or** one machine handles at least twice the users.
- **Adding documents:** Rust is worth it if a daily update takes at least 20% less time.

These marks were set before anything was measured.

## Milestones
| Milestone | What it adds |
|---|---|
| M0 | Guardrails |
| M1 | Research |
| M2 | Python version in Docker, with adding documents and a web page |
| M3 | Real data and models, daily updates, model failures |
| M4 | Fast libraries version |
| M5 | Custom Rust version |
| M6 | Security tests and both verdicts |
| M7 | The best pipeline we can build, whether or not Rust won |

## Where to look
| Document | What it shows |
|---|---|
| [RESEARCH_REPORT.md](RESEARCH_REPORT.md) | Where a RAG system spends its time, and what Rust could save |
| [METHOD_REPORT.md](METHOD_REPORT.md) | What the guardrails and AI reviewers caught, what they missed, and what they cost |
| [decisions.md](decisions.md) | Every decision, why it was made, and whether the user or the model came up with it |
| [milestones/](milestones/) | What each milestone must deliver and how that is proved |
| [CLAUDE.md](CLAUDE.md) | The rules that Claude works by, and what enforces them |

## How it is built
A person sets the direction, accepts each milestone in their own words and merges the pull requests. Claude does the research, tests and code. Hooks, tests and five review agents check its work.

There is no RAG code yet. It starts in milestone 2.

## Run the checks
You need [uv](https://docs.astral.sh/uv/) and [gitleaks](https://github.com/gitleaks/gitleaks).

```powershell
uv sync
git config core.hooksPath .githooks
uv run --frozen python tools/check.py
```

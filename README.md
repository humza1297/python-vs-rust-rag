# Is Rust worth it for a real RAG system?

A RAG system looks up documents and lets a language model answer from them. People often say that Rust is faster than Python. This project measures whether that matters for a whole RAG system. "No, just use Python" is a good result.

It has a second purpose: to show how well a guardrails-first way of building software with AI works.

## What is compared
| Version | What it is |
|---|---|
| 1. Python | Plain Python |
| 2. Fast libraries | Python with ready-made libraries that are already fast |
| 3. Custom Rust | Python with our own Rust for the slow parts only |

All three use the same free, open model, data and settings, in the same container.

**Rust is worth it if** a full answer takes at least 20% less time (10 seconds becomes 8), **or** one machine handles at least twice the users, with no drop in accuracy. This mark was set before anything was measured.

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

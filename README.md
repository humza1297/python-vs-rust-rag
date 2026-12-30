# Python vs. Rust RAG Evaluation & Benchmarking Sandbox

A containerized, config-driven **Production RAG Evaluation & Benchmarking Sandbox** designed to systematically compare **models, RAG settings, and runtimes (Pure Python vs. Python + Rust)** across **retrieval & generation accuracy**, **stage-split latency (pre-processing, model TTFT/decode, post-processing, overall)**, and **OWASP LLM & systems security**.

> **This project is restarting.** Milestone 1 replaces the code and research described below. The new goal is an honest answer to "Is Rust worth it for a real RAG system?"

## How this project is run
A person sets the direction and Claude writes the code, with rules that both must follow.

| Where | What it shows |
|---|---|
| [decisions.md](decisions.md) | Every decision, why it was made, and whether the user or the model came up with it |
| [milestones/](milestones/) | What each milestone must deliver and how that is proved |
| [CLAUDE.md](CLAUDE.md) | The goal, the rules and what enforces them |

After cloning, run `uv sync` and `git config core.hooksPath .githooks`.

---

See [RESEARCH_REPORT.md](RESEARCH_REPORT.md) for the full Phase 1 architecture, latency (Amdahl's Law), accuracy drift, security, and solo-engineer trade-off analysis.

---

## Architecture Overview

```text
YAML Experiment Config (configs/*.yaml)
   │
   ▼
RAGPipeline (FastAPI + StageTimer)
   ├── Pre-processing:  Input Guardrails ─▶ Embedder ─▶ Dense + BM25 ─▶ RRF Fusion ─▶ Reranker ─▶ Prompt Builder
   ├── Model:           LLM Client (Mock / Ollama / OpenAI-compatible) [TTFT + Decode]
   └── Post-processing: Output PII Guardrails ─▶ Citation Extraction & Grounding Check
```

## Revised 4-Phase Roadmap

1. **Phase 2 — Pure Python RAG + Timing & Golden Eval Harness** *(Current)*: Modular FastAPI RAG with pure-Python hot paths, `perf_counter_ns` stage timers, multi-tenant golden QA dataset + BEIR loader, and multi-config sweep CLI.
2. **Phase 3 — Docker Sandbox + Model & Settings Sweep**: Resource-pinned Docker Compose (`--cpuset-cpus`, RAM caps, `internal: true` network), dual-mode LLM gateway, `Locust` load tests, and full model/settings sweep.
3. **Phase 4 — Surgical `PyO3` Rust Acceleration (`Python + Rust Hybrid`)**: Profile Phase 2, offload cleaning/chunking/`Tantivy` BM25/RRF/`regex` guardrails/citation post-processing to `rag_core_rs`, and re-run the exact sandbox suite.
4. **Phase 5 — Security Evaluation Suite**: ReDoS stress tests, indirect prompt injection + `egress-honeypot` checks (`promptfoo`/`garak`/`PyRIT`), multi-tenant ACL probes, and `pip-audit` vs. `cargo-audit`/`cargo-deny`.

---

## Quickstart (Windows PowerShell)

```powershell
# 1. Create virtual environment & install package + dev tools
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2. Run unit & integration tests
.\.venv\Scripts\python.exe -m pytest -v

# 3. Run the multi-config evaluation sweep
.\.venv\Scripts\python.exe -m rag_sandbox.eval.runner `
  --configs configs/baseline_dense.yaml configs/hybrid_rrf.yaml configs/hybrid_rerank_small_chunks.yaml `
  --out results/phase2_baseline_sweep.json

# 4. Start the FastAPI server
.\.venv\Scripts\uvicorn.exe rag_sandbox.api:app --reload --port 8000
```

### Optional: BEIR SciFact Dataset & Live Ollama
```powershell
# Download public BEIR SciFact benchmark into data/beir_scifact/
.\.venv\Scripts\python.exe scripts/download_beir_scifact.py

# Run against local Ollama (requires Ollama running with nomic-embed-text and llama3.2:3b)
.\.venv\Scripts\python.exe -m rag_sandbox.eval.runner --configs configs/ollama_live.yaml --out results/ollama_run.json
```

# Is Rust worth it for a RAG system? What the research says

**Short answer (our guess, to be tested from M2):** probably not, if ready-made fast libraries are used first. The language model takes most of the time, and Rust cannot speed it up.

A RAG system finds documents that fit a question, then a language model writes an answer from them. We compare three versions:

1. **Pure Python:** our own search code in plain Python
2. **Fast libraries:** Python with ready-made fast libraries
3. **Custom Rust:** Python with our own Rust for the slow parts

Rust is worth it if a full answer takes at least 20% less time, or one machine handles at least twice the users, with no drop in accuracy.

| Label | Meaning |
|---|---|
| **Measured** | Someone published a test and how they ran it. We did not repeat it |
| **Company claim** | A company's statement about its own product or a rival's |
| **Our guess** | Our estimate, to be tested |

This report covers only free, open models that people run themselves. Its answer does not apply to paid online models.

## 1. Where does the time go?

Mostly into the model, which first reads the documents and then writes the answer.

| Finding | Time | Label | Source |
|---|---|---|---|
| Finding documents among 9.2 million passages, on two data-centre graphics cards, including embedding the question | under 35 ms | Measured | [RAGMark](https://arxiv.org/html/2609.05760) |
| An 8-billion-parameter model reading and answering, same test, 10 passages | 322 ms + 204 ms | Measured | [RAGMark](https://arxiv.org/html/2609.05760) |
| An 8-billion-parameter model before the first word, with 8,000-token prompts and 8 requests at once | 0.45 seconds on the fastest consumer card tested, 9.7 seconds on the slowest | Measured | [Consumer GPU study](https://arxiv.org/html/2601.09527v1) |

In the first test, finding documents took at most about 6% of the time (our calculation from its numbers).

**The main exception is size.** With 100 million text chunks, searched on a processor and with short prompts, search took about 35% of the wait for the first word (measured, [Shen et al.](https://arxiv.org/html/2412.11854v1); the same paper also gives 45 to 47%). That search already ran on FAISS, a C++ library, so slow Python was not the cause.

## 2. What is slow because of Python?

| Part | What does the work | Can our Rust help? |
|---|---|---|
| Language model | Ollama, outside Python | No |
| Turning text into numbers for search ("embedding") | Ollama, outside Python | No |
| Keyword search in plain Python | Python | **Yes**, but so can a library |
| Search by meaning in plain Python | Python | **Yes**, but so can a library |
| Search with NumPy or FAISS | [Fortran and C++](https://dadops-site.pages.dev/blog/vector-search-benchmarks/index.html) | Hardly |
| Receiving questions and sending answers | Mostly Python | A little |

Python normally runs one piece of Python code at a time. So slow search code also limits how many people one Python process can serve. Rust code can [release that lock](https://pyo3.rs/main/parallelism) while it works.

## 3. Which ready-made libraries should version 2 use?

Two are enough: **BM25S** for keyword search and **NumPy** for search by meaning.

| Test | Plain or older Python library | Fast library | Label | Source |
|---|---|---|---|---|
| Keyword search, 5,183 documents (SciFact) | 48 queries per second | 953 queries per second | Measured | [BM25S paper](https://arxiv.org/html/2407.03618v1) |
| Keyword search, 57,638 documents (FiQA) | 4.5 queries per second | 507 queries per second | Measured | [BM25S paper](https://arxiv.org/html/2407.03618v1) |
| Search by meaning, 100,000 documents, NumPy | not tested | 3.1 ms | Measured, but doubtful | [DadOps blog](https://dadops-site.pages.dev/blog/vector-search-benchmarks/index.html) |

The author of BM25S ran the first two tests, so we will repeat them. The blog used random numbers instead of real documents, and its times look too fast for the small server it names (our guess). We will measure this ourselves. Even at ten times slower, these libraries leave only tens of milliseconds for custom Rust to save (our guess).

Document counts: [SciFact](https://huggingface.co/datasets/allenai/scifact) and [BEIR](https://ar5iv.labs.arxiv.org/html/2104.08663).

**Other choices:** The same blog recommends [FAISS](https://dadops-site.pages.dev/blog/vector-search-benchmarks/index.html) above 50,000 documents. We start with NumPy because even 30 ms would be tiny next to the model's seconds (our guess). [Tantivy](https://github.com/quickwit-oss/tantivy-py) is keyword search written in Rust that Python can call. So teams can often use Rust without writing any.

## 4. What have others measured?

We found no independent test of a complete RAG system in Python against the same one in Rust. These come closest:

| Test | Result | Label | Does it hold up? |
|---|---|---|---|
| [LiteLLM](https://docs.litellm.ai/blog/litellm-rust-launch), a service that passes requests to models | Python adds 7.5 ms per request, Rust 0.05 ms | Company claim | They tested a small Rust version, not the full product |
| [LiteLLM](https://docs.litellm.ai/blog/litellm-rust-launch) under load | Python 453 requests per second, Rust 6,782 | Company claim | Same limit. Even Python's figure is far more than our model can answer |
| [A competitor](https://agentgateway.dev/blog/2026-08-13-benchmarking-agentgateway-vs-litellm-rust-mode/) testing LiteLLM's Rust mode | 984 requests per second | Company claim | Different set-up, and it makes a rival product |
| [Document index](https://hackernoon.com/lite/i-rewrote-a-python-rag-library-in-rust) rewritten in Rust, 1 MB file | Building the index: 4.3 ms became 2.5 ms. Looking up a section: 0.069 ms became 0.022 ms | Measured | By its author. The faster lookup partly comes from a better method. On a small file, Rust was slower |

**The pattern:** Rust can make its own part faster: 1.7 to 3.2 times in the one measured example, and far more in LiteLLM's own claim. But that part is a few milliseconds of an answer that takes seconds (our guess).

### How likely is Rust to pass?

These are our guesses, with the calculation under "Technical details".

| System | Compared with | 20% less waiting | Twice the users |
|---|---|---|---|
| Small: 5,000 documents, 10 people | Pure Python | Uncertain | Unlikely |
| Small: 5,000 documents, 10 people | Fast libraries | Very unlikely | Very unlikely |
| Large: 100,000 documents, 100 people | Pure Python | **Likely** | **Likely** with a stronger graphics card, uncertain on this laptop |
| Large: 100,000 documents, 100 people | Fast libraries | Very unlikely | Very unlikely |

**So the result depends on what Rust is compared with.** On a large system Rust would probably beat pure Python, but the free libraries would too, without anyone writing Rust.

**What could prove us wrong:** a much faster model, no model at all (search only), or heavy extra work on every question.

## 5. How do we keep the comparison fair?

| Risk | What we do |
|---|---|
| A version gets a different model | One Ollama server, with the same model and settings, serves all three |
| Faster search finds different documents | Record which documents each version finds, and explain every difference |
| Accuracy drops unnoticed | Score correct answers, wrong answers and each kind of refusal separately |
| The model's own ups and downs hide small gains | Time each step separately, repeat runs, and report the spread as well as the middle value |
| Background programs disturb a run | Same container limits, a warm-up first, one version at a time, in changing order |
| The model is so slow that every version looks equal | Also test with a stand-in model that always waits the same time. Report this separately, never as the main result |

## 6. What fits this laptop?

The laptop has a graphics card with 8 GB of memory and 16 GB of main memory.

| Job | Choice | Where |
|---|---|---|
| Answering | `qwen3:4b-instruct` (2.5 GB, already installed) | Laptop |
| Embedding | `nomic-embed-text` (0.3 GB, already installed) | Laptop |
| Second opinion on accuracy | `llama3.1:8b` (4.9 GB, a tight fit) | Laptop or Colab |
| First tests (M2) | A small set of made-up documents and questions | Laptop |
| Real data (M3) | [SciFact](https://huggingface.co/datasets/allenai/scifact): 5,183 science abstracts, free for non-commercial use | Laptop |
| Larger models, if needed | Up to about 14 billion parameters | Google Colab |

**Ten people at once is the hard part.** Ollama answers [one request at a time by default](https://github.com/ollama/ollama/blob/main/docs/faq.mdx). We must raise that, and each extra request needs more memory.

Colab's 200 monthly credits are plenty. At one user's rates from March 2026 ([source](https://mccormickml.com/2024/04/23/colab-gpus-features-and-pricing/)), they last about 168 hours on the slowest card (T4) or 37 hours on a fast one (A100, 40 GB). All timing stays on the laptop, because Colab's machines can change between runs.

## Technical details

### The calculation

One question asked alone. Every row is an assumption for M2 to replace. The keyword row is scaled from measured figures.

| Step | Small, pure Python | Small, libraries | Large, pure Python | Large, libraries | Label |
|---|---|---|---|---|---|
| Model: 0.3 s reading, then 200 tokens at 50 per second | 4.3 s | 4.3 s | 4.3 s | 4.3 s | Our guess |
| Embedding the question | 0.02 s | 0.02 s | 0.02 s | 0.02 s | Our guess |
| Keyword search | 0.021 s | 0.001 s | 0.39 s | 0.003 s | Our guess, scaled from the BM25S paper |
| Search by meaning | 0.38 s | 0.001 s | 7.7 s | 0.003 s | Our guess |
| Web handling and building the prompt | 0.01 s | 0.01 s | 0.01 s | 0.01 s | Our guess |
| **Total** | **4.74 s** | **4.33 s** | **12.4 s** | **4.34 s** | Our guess |
| **Part that Rust could remove** | 0.42 s (9%) | 0.012 s (0.3%) | 8.1 s (65%) | 0.016 s (0.4%) | Our guess |

- **Keyword search:** one query takes 1 ÷ 47.6 s in the older library and 1 ÷ 952.9 s in BM25S for the small system. For the large one, 1 ÷ 4.46 s and 1 ÷ 507 s at 57,638 documents, multiplied by 100,000 ÷ 57,638.
- **Search by meaning:** 768 numbers per document at 0.1 microseconds each in plain Python (our guess). For NumPy we use 0.3 ms at 10,000 documents, rounded up to 0.001 s, and 3.1 ms at 100,000 (measured, but doubtful, [DadOps blog](https://dadops-site.pages.dev/blog/vector-search-benchmarks/index.html)). Even at ten times slower (31 ms), Rust could remove about 0.044 s from the large system with libraries, or 1%.
- **20% less waiting, one question alone:** with 4.32 s of model work, the other parts must take at least 1.08 s before removing all of them saves 20%. Only the large pure Python system is above that.
- The older keyword library, `rank-bm25`, uses NumPy itself. Our plain Python version may be slower than this table says.

**20% less waiting with many people.** Everyone asks at the same moment, which is the worst case. The model takes 4.3 s per question. One Python process does the other work, and we assume Rust removes all of it.

| System | Average wait without that work | Saved if searches run in turn | Saved if searches share the time | Label |
|---|---|---|---|---|
| Small, 10 people, pure Python, model answers one at a time | 23.6 s | 2% | 15% | Our guess |
| Small, 10 people, pure Python, model answers two at a time | 12.9 s | 5% | 25% | Our guess |
| Large, 100 people, pure Python, model answers one at a time | 217 s | 47% | 79% | Our guess |
| Large, 100 people, pure Python, model answers two at a time | 110 s | 73% | 88% | Our guess |
| Small or large, libraries, either way | 12.9 to 217 s | under 1% | under 2% | Our guess |

- **In turn:** the model starts on the first question while Python searches for the next.
- **Sharing the time:** all searches run together in one process, so they all finish late. Ten searches of 0.42 s finish after 4.2 s.
- The small pure Python system crosses 20% only in one of these cases, so its verdict is "Uncertain". If people ask at different moments, the saving is closer to that of one question alone.

**Twice the users.** The slowest stage sets the limit:

| Stage | Questions per second | Label |
|---|---|---|
| Laptop model, one request at a time (1 ÷ 4.3 s) | 0.23 | Our guess |
| A 4-billion-parameter model on one cloud card (L4), 10 sessions | 1.33 requests per second, [measured](https://www.gomomento.com/blog/the-concurrency-cliff-is-a-memory-limit/) with longer but mostly cached prompts and answers of only 75 tokens | Measured |
| Our code, small, pure Python (1 ÷ 0.42 s) | 2.4 | Our guess |
| Our code, small, libraries (1 ÷ 0.012 s) | 83 | Our guess |
| Our code, large, pure Python (1 ÷ 8.1 s) | 0.12 | Our guess |
| Our code, large, libraries (1 ÷ 0.016 s) | 62 | Our guess |

- These are for one Python process. Running several raises the limit, at the cost of memory.
- On the small system the model is the limit in every version, so faster code adds almost no users.
- On the large pure Python system our code is the limit. Faster search would take the laptop from 0.12 to 0.23 questions per second, just under double. With a stronger card the gain would be larger, though running several Python processes would shrink it.

### Main conclusions and what they rest on

| Conclusion | Source that is not selling the product |
|---|---|
| The model takes most of the time, except with very many documents | RAGMark and Shen et al., both research papers |
| Ready-made libraries remove most of Python's slowness | BM25S paper (by the library's author, a university researcher). The DadOps blog agrees, but its times are doubtful |
| Custom Rust is unlikely to pass the mark against those libraries | Our guess, from the calculation above |

### Evidence that points the other way

- **Very large collections:** a study of 64 billion passages found that search could take over 80% of the total hardware time (time multiplied by the hardware used, not the user's wait) with an 8-billion-parameter model, short prompts and short answers, falling to about 31% with longer ones (measured in a simulation, [RAGO](https://ar5iv.labs.arxiv.org/html/2503.14649)).
- **Python inside model servers:** the makers of vLLM found that only 38% of its time went to the graphics card's work, on a very fast card (company claim, [vLLM](https://blog.vllm.ai/2024/09/05/perf-update.html)). They reduced this without moving to Rust.
- **Memory:** LiteLLM reports 359 MB for Python and 32 MB for Rust (company claim, [LiteLLM](https://docs.litellm.ai/blog/litellm-rust-launch)). Memory is not part of our mark, but we will record it.

### A cheaper way to save time

Giving the model less to read can save more than faster code. In RAGMark, sorting 10 passages and keeping the best ones cut the model's reading time from 322 ms to 165 ms, and the sorting took 24 ms (measured, [RAGMark](https://arxiv.org/html/2609.05760)). All three versions could do this, so it does not favour Rust.

### Three RAG guardrails for M3

| Guardrail | Suggestion |
|---|---|
| Refuse dangerous questions | Check each question with the small open model Qwen3Guard-Gen-0.6B, while the search runs |
| Block instructions hidden in documents | Mark documents clearly as data, and tell the model never to follow instructions inside them |
| Refuse when the answer is not there | Tell the model to use one fixed refusal sentence, and refuse when the search finds nothing close enough |

| Guardrail | What we know | Label | Source |
|---|---|---|---|
| Dangerous questions | The model rivals guard models over 10 times larger | Company claim | [Qwen3Guard paper](https://arxiv.org/html/2510.14276) |
| Dangerous questions | Adds about 0.1 to 0.2 seconds if run on its own | Our guess | |
| Hidden instructions | A related method, which puts documents in an earlier message, cut successful attacks on Vicuna-7B from 12.4% to 6.2%. It lowers the risk but does not remove it | Measured | [BIPIA](https://arxiv.org/html/2312.14197) |
| Hidden instructions | Adds almost no time | Our guess | |
| Missing answers | Llama-3.1-8B handled 83% of such English questions correctly, but wrongly refused 22% of answerable English ones | Measured | [LIT-RAGBench](https://arxiv.org/html/2603.06198) |
| Missing answers | Adds almost no time | Our guess | |

The wrongly refused questions are why wrong refusals need a score of their own. All three versions get the same guardrails.

## Proposed plan for M2

You can accept or change any row. M2 gets its own requirements and acceptance.

| Part | Proposal |
|---|---|
| Goal | The pure Python version works in a closed container, and its scores can be trusted |
| Models | `qwen3:4b-instruct` for answers and `nomic-embed-text` for embedding, through Ollama on the laptop |
| Data | About 30 made-up documents and 60 questions: 30 with an answer in the documents, 20 without one, 10 dangerous |
| Search | Keyword search and search by meaning, both in plain Python, with their results combined |
| Libraries | FastAPI for the web part. None for search |
| Container | It can reach only the model server, runs without administrator rights, and has fixed processor and memory limits |
| Accuracy measurements | Right documents found, correct answers, and the three refusal scores separately |
| Speed measurements | Time per step and in total, for one person and for 10 at once, plus memory |
| Same-result tests | Fixed questions with saved results, which versions 2 and 3 must match later |
| Left out | Real data and guardrail models (M3), fast libraries (M4), Rust (M5) |

**One decision for you:** should Rust have to beat pure Python, or the fast libraries? We suggest the fast libraries, because a team would try those first. We would report both.

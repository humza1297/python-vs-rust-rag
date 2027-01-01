# Is Rust worth it for a RAG system? What the research says

**Short answer (our guess, to be tested from M2):** probably not, for answering or for adding documents, if fast libraries are used first. The language model takes most of the time, and Rust cannot speed it up.

A RAG system finds documents that fit a question, then a language model writes an answer from them. Ours also takes in new documents daily and shows answers on a web page. We compare three versions:

1. **Pure Python:** our own search code in plain Python
2. **Fast libraries:** Python with ready-made fast libraries and a vector database
3. **Custom Rust:** version 2, with our own Rust for the slow parts

Rust must beat version 2, and we also compare it with version 1. There are two verdicts, both with no drop in accuracy:

- **Answering:** a full answer takes at least 20% less time, or one machine handles at least twice the users.
- **Adding documents:** a daily update takes at least 20% less time.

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

In the first test, finding documents took at most about 6% of the time (our calculation).

**The main exception is size.** With 100 million text chunks, searched on a processor and with short prompts, search took about 35% of the wait for the first word (measured, [Shen et al.](https://arxiv.org/html/2412.11854v1); the same paper also gives 45 to 47%). That search already ran on FAISS, a C++ library, so slow Python was not the cause.

## 2. What is slow because of Python?

| Part | What does the work | Can our Rust help? |
|---|---|---|
| Language model | Ollama, outside Python | No |
| Turning text into numbers for search ("embedding") | Ollama, outside Python | No |
| Keyword search in plain Python | Python | **Yes**, but so can a library |
| Search by meaning in plain Python | Python | **Yes**, but so can a library |
| Search in a vector database | The database, such as [Qdrant, written in Rust](https://github.com/qdrant/qdrant) | No |
| Receiving questions and sending answers | Mostly Python | A little |
| Reading and splitting new documents | Python or a library | A little (section 7) |

Python normally runs one piece of Python code at a time. So slow search code also limits how many people one Python process can serve. Rust code can [release that lock](https://pyo3.rs/main/parallelism) while it works.

## 3. Which ready-made libraries should version 2 use?

Mainly one: **Qdrant**, a free vector database. It does keyword search and search by meaning. It is written in Rust, so we use Rust without writing any.

| Test | Older Python library | Fast library | Label | Source |
|---|---|---|---|---|
| Keyword search, 5,183 documents (SciFact) | 48 queries per second | BM25S: 953 queries per second | Measured | [BM25S paper](https://arxiv.org/html/2407.03618v1) |
| Keyword search, 57,638 documents (FiQA) | 4.5 queries per second | BM25S: 507 queries per second | Measured | [BM25S paper](https://arxiv.org/html/2407.03618v1) |
| Search by meaning, 50,000 documents, one search at a time on a 32-core server | not tested | Qdrant: 377 queries per second | Measured | [AIMultiple](https://aimultiple.com/open-source-vector-databases) |

BM25S's author ran the first two. Document counts: [SciFact](https://huggingface.co/datasets/allenai/scifact) and [BEIR](https://ar5iv.labs.arxiv.org/html/2104.08663). Qdrant says that its keyword search adds 0.6 to 1.5 ms (company claim, [Qdrant](https://qdrant.tech/documentation/search-tuning/hybrid-search/)).

**Why Qdrant:** of the four free databases we compared (see "Technical details"), it is the fastest at single searches by meaning, and [keyword search is built in](https://qdrant.tech/documentation/search-tuning/hybrid-search/). pgvector writes faster and serves many users faster, but lacks the usual keyword ranking (BM25). BM25S computes scores in advance, so every update means a rebuild.

## 4. What have others measured?

We found no independent test of the same complete RAG system in Python and in Rust. These come closest:

| Test | Result | Label | Does it hold up? |
|---|---|---|---|
| [LiteLLM](https://docs.litellm.ai/blog/litellm-rust-launch), a service that passes requests to models | Python adds 7.5 ms per request, Rust 0.05 ms | Company claim | They tested a small Rust version, not the full product |
| [LiteLLM](https://docs.litellm.ai/blog/litellm-rust-launch) under load | Python 453 requests per second, Rust 6,782 | Company claim | Same limit. Even Python's figure is far more than our model can answer |
| [A competitor](https://agentgateway.dev/blog/2026-08-13-benchmarking-agentgateway-vs-litellm-rust-mode/) testing LiteLLM's Rust mode | 984 requests per second | Company claim | Different set-up, and it makes a rival product |
| [Document index](https://hackernoon.com/lite/i-rewrote-a-python-rag-library-in-rust) rewritten in Rust, 1 MB file | Building the index: 4.3 ms became 2.5 ms. Looking up a section: 0.069 ms became 0.022 ms | Measured | By its author. The faster lookup partly comes from a better method. On a small file, Rust was slower |

**The pattern:** Rust can make its own part faster: 1.7 to 3.2 times in the one measured example, and far more in LiteLLM's own claim. But that part is a few milliseconds of an answer that takes seconds (our guess).

### How likely is Rust to pass?

These are our guesses, with the calculation under "Technical details".

| System | Compared with | 20% less waiting | Twice the users | 20% less time to add documents |
|---|---|---|---|---|
| Small: 5,000 documents, 10 people | Pure Python | Uncertain | Unlikely | Very unlikely |
| Small: 5,000 documents, 10 people | Fast libraries | Very unlikely | Very unlikely | Unlikely |
| Large: 100,000 documents, 100 people | Pure Python | **Likely** | **Likely** with a stronger graphics card, uncertain on this laptop | Very unlikely |
| Large: 100,000 documents, 100 people | Fast libraries | Very unlikely | Very unlikely | Unlikely |

**So the result depends on what Rust is compared with.** On a large system Rust would probably beat pure Python, but the free libraries would too, without anyone writing Rust.

**What could prove us wrong:** a much faster model, no model at all (search only), heavy extra work on every question, or documents that are slow to read, such as scans.

## 5. How do we keep the comparison fair?

| Risk | What we do |
|---|---|
| Versions 2 and 3 get different databases | Both use the same Qdrant, with the same settings |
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
| Backup when the main model fails | `llama3.2:3b` ([2.0 GB](https://ollama.com/library/llama3.2)) | Laptop |
| Second opinion on accuracy | `llama3.1:8b` (4.9 GB, a tight fit) | Laptop or Colab |
| First tests (M2) | A small set of made-up documents and questions | Laptop |
| Real data (M3) | [SciFact](https://huggingface.co/datasets/allenai/scifact): 5,183 science abstracts, free for non-commercial use | Laptop |
| Larger models, if needed | Up to about 14 billion parameters | Google Colab |

**Ten people at once is the hard part.** Ollama answers [one request at a time by default](https://github.com/ollama/ollama/blob/main/docs/faq.mdx). We must raise that, and each extra request needs more memory.

Colab's 200 monthly credits are plenty. At one user's rates from March 2026 ([source](https://mccormickml.com/2024/04/23/colab-gpus-features-and-pricing/)), they last about 168 hours on the slowest card (T4) or 37 hours on a fast one (A100, 40 GB). All timing stays on the laptop, because Colab's machines can change between runs.

## 7. How are documents added and kept up to date?

| Step | What does the work | Can our Rust help? |
|---|---|---|
| Finding what changed | Python, by date and size | A little |
| Reading the file | Python for plain text, libraries for PDFs | A little |
| Splitting it into short pieces | Python | A little, but already fast |
| Embedding each piece | Ollama | No |
| Storing it | Qdrant | No |

**For clean text, embedding and storing take nearly all the time (our guess).** On a laptop that did not use its graphics chip, embedding 503 pieces took about 4 minutes, and building the search index took under 1 second (measured, [StrucChunk](https://arxiv.org/html/2610.26313)). Splitting is quick even in Python: 25 MB per second (measured, by the author of a [rival library](https://pypi.org/project/konan/)).

**For scans and complex PDFs, reading takes longest.** In one study it took 10.2 of 11.5 seconds on average, including text recognition and an online AI service that we would not use (measured, [Kuru and Keskin](https://arxiv.org/html/2608.23176)). Our Rust could not speed up those two, and our times would differ.

| Document | What we do |
|---|---|
| New | Split, embed and store it |
| Changed | Store the new pieces, then remove the old ones |
| Deleted | Remove all its pieces by document ID |
| Unchanged | Skip it without reading it. Otherwise Rust's chances rise (see "Technical details") |

**While people ask questions:** in one test, all four databases kept finding at least 96% of the right documents during constant writing, and new ones at once (measured, [AIMultiple](https://aimultiple.com/open-source-vector-databases)). We will check this ourselves.

**Update size:** a normal day adds between 1% and 5%. After a larger one, we update the test questions and check answers and refusals again: some questions without an answer may now have one.

## 8. How does the answer reach the user?

[Ollama sends the answer in small parts](https://github.com/ollama/ollama/blob/main/docs/api.md) as the model writes it. Our server passes each part to one simple web page, which shows the sources first, then the growing answer.

- **Waiting:** the full answer takes just as long, but with fast libraries the first words appear after about half a second instead of four (our guess). Passing parts on adds well under 1% (our guess), so Rust has little to gain here.
- **Safety:** model output can contain harmful code copied from a document. [OWASP advises](https://genai.owasp.org/llm2026/llm102026-improper-output-handling/) encoding the text, a strict content policy for the page, and by default no pictures or link previews from an answer. We show plain text only. Links to sources come from our own data, never from the model.

## 9. What if the model is down or writes gibberish?

| Problem | How we notice |
|---|---|
| Model is down | No connection, an error, or no first word within a time limit |
| Empty answer | Nothing but spaces |
| Endless repetition | Very few different words, and the text shrinks far more than normal when compressed |
| Random characters | Too few real words |

Fluent but wrong answers slip through. The accuracy tests measure them.

**Then, in this order:**

1. **Try once more**, with a different random start.
2. **Switch** to the backup model.
3. **Show a clear error**, with the sources that were found.

If gibberish starts halfway, the page removes the text and says it is retrying.

**LiteLLM or our own switch?** We recommend **our own**. LiteLLM, a popular tool for this, reacts to errors but not to gibberish, requires 23 packages, and had serious security problems in 2026 (see "Technical details").

## Technical details

### The calculation

One question asked alone. Every row is an assumption for M2 to replace. For the libraries, the last row is an upper limit, because our Rust cannot speed up the database.

| Step | Small, pure Python | Small, libraries | Large, pure Python | Large, libraries | Label |
|---|---|---|---|---|---|
| Model: 0.3 s reading, then 200 tokens at 50 per second | 4.3 s | 4.3 s | 4.3 s | 4.3 s | Our guess |
| Embedding the question | 0.02 s | 0.02 s | 0.02 s | 0.02 s | Our guess |
| Keyword search | 0.021 s | 0.003 s | 0.39 s | 0.003 s | Our guess |
| Search by meaning | 0.38 s | 0.003 s | 7.7 s | 0.003 s | Our guess |
| Web handling and building the prompt | 0.01 s | 0.01 s | 0.01 s | 0.01 s | Our guess |
| **Total** | **4.74 s** | **4.34 s** | **12.4 s** | **4.34 s** | Our guess |
| **Part that Rust could remove** | 0.42 s (9%) | 0.016 s (0.4%) | 8.1 s (65%) | 0.016 s (0.4%) | Our guess |

- **Keyword search in pure Python:** one query takes 1 ÷ 47.6 s in the older library for the small system. For the large one, 1 ÷ 4.46 s at 57,638 documents, multiplied by 100,000 ÷ 57,638 (scaled from measured figures, [BM25S paper](https://arxiv.org/html/2407.03618v1)).
- **Search by meaning in pure Python:** 768 numbers per document at 0.1 microseconds each (our guess).
- **Qdrant:** 1 ÷ 377 s, rounded up to 0.003 s (measured at 50,000 documents on a server, [AIMultiple](https://aimultiple.com/open-source-vector-databases)). We use the same figure for its keyword search (our guess). Even at ten times slower, our part would be 0.07 s, or under 2% (our guess).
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

**Adding a daily update.** This is for version 2, with an update of 5%. One short text per document, as in SciFact.

| Step | Small: 250 documents | Large: 5,000 documents | Label |
|---|---|---|---|
| Checking the date and size of every file, 0.01 ms each | 0.05 s | 1.0 s | Our guess |
| Reading clean text, 0.1 ms each | 0.03 s | 0.5 s | Our guess |
| Splitting, 1.5 KB each at 25 MB per second | 0.02 s | 0.3 s | Our guess |
| Embedding, 119 per second | 2.1 s | 42 s | Our guess |
| Storing one by one, 66 per second | 3.8 s | 76 s | Our guess |
| **Total** | **6.0 s** | **120 s** | Our guess |
| **Part that Rust could remove:** checking, reading and splitting | 0.09 s (1.5%) | 1.8 s (1.5%) | Our guess |

- **An update of 1%:** every file is still checked, so Rust's share grows to 4.7% (1.2 of 25 s on the large system, our guess).
- **If every file had to be read,** because date and size cannot be trusted, checking would take 0.1 ms each instead of 0.01 ms. Rust could then remove up to 30% of a 1% update and 8% of a 5% update (our guess). This is why the verdict is "Unlikely" and not "Very unlikely".
- **Embedding:** a similar model embedded 119 film reviews per second on a laptop graphics card with 8 GB (measured, [La Perf](https://bogdanminko.github.io/laperf/results.html)).
- **Storing:** measured one document at a time during searches, on a server with 8 cores ([AIMultiple](https://aimultiple.com/open-source-vector-databases)). Storing many at once should be much faster. Even if it took no time, Rust could save only 4% of a 5% update and 12% of a 1% update (our guess). Only if every file had to be read as well would it reach the mark: about 20% and 55% (our guess).
- **Against pure Python:** version 1 has no database to fill, so it may even be faster at adding documents (our guess).

**Twice the users.** The slowest stage sets the limit:

| Stage | Questions per second | Label |
|---|---|---|
| Laptop model, one request at a time (1 ÷ 4.3 s) | 0.23 | Our guess |
| A 4-billion-parameter model on one cloud card (L4), 10 sessions | 1.33 requests per second, [measured](https://www.gomomento.com/blog/the-concurrency-cliff-is-a-memory-limit/) with longer but mostly cached prompts and answers of only 75 tokens | Measured |
| Our code, small, pure Python (1 ÷ 0.42 s) | 2.4 | Our guess |
| Our code, small, libraries (1 ÷ 0.016 s) | 62 | Our guess |
| Our code, large, pure Python (1 ÷ 8.1 s) | 0.12 | Our guess |
| Our code, large, libraries (1 ÷ 0.016 s) | 62 | Our guess |

- These are for one Python process. Running several raises the limit, at the cost of memory.
- On the small system the model is the limit in every version, so faster code adds almost no users.
- On the large pure Python system our code is the limit. Faster search would take the laptop from 0.12 to 0.23 questions per second, just under double. With a stronger card the gain would be larger, though running several Python processes would shrink it.

### Four free vector databases

All four can run on this laptop. The speeds come from servers: searches with 50,000 documents on 32 cores, writes with 30,000 documents on 8 cores. So only compare them with each other.

| Database | Written in | In Docker | Changes to documents | Searches by meaning per second, one at a time | Single writes per second during searches | Label | Source |
|---|---|---|---|---|---|---|---|
| **Qdrant** | Rust | Own container | [Same ID overwrites](https://qdrant.tech/documentation/concepts/points/). Deleted ones are [hidden, then cleaned up](https://qdrant.tech/documentation/concepts/optimizer/) | 377 | 66 | Measured | [AIMultiple](https://aimultiple.com/open-source-vector-databases) |
| [pgvector](https://github.com/pgvector/pgvector) | C | Postgres container | Normal database commands | 257 | 103 | Measured | [AIMultiple](https://aimultiple.com/open-source-vector-databases) |
| [Chroma](https://github.com/chroma-core/chroma) | Rust and Python | [Own container](https://docs.trychroma.com/guides/deploy/docker) | [Update](https://docs.trychroma.com/docs/collections/update-data) or [delete](https://docs.trychroma.com/docs/collections/delete-data) by ID | 197 | 12 | Measured | [AIMultiple](https://aimultiple.com/open-source-vector-databases) |
| [LanceDB](https://github.com/lancedb/lancedb) | Rust | Inside our own container | Every change makes a new version | 70 | 2.6 | Measured | [AIMultiple](https://aimultiple.com/open-source-vector-databases) |

### LiteLLM or our own switch

| | LiteLLM | Our own switch |
|---|---|---|
| Notices gibberish | No, it [reacts to errors only](https://docs.litellm.ai/docs/router/learn/reliability) | Yes |
| Extra packages | [23 required](https://pypi.org/project/litellm/) | None |
| Known security problems | [Two versions that stole passwords](https://docs.litellm.ai/blog/security-update-march-2026) in March 2026, and [critical flaws in its server](https://github.com/BerriAI/litellm/security/advisories) in December 2026 | None known, but only we test it |
| Best for | Many providers | Two local models |

LiteLLM's server also adds 7.5 ms per request (company claim, [LiteLLM](https://docs.litellm.ai/blog/litellm-rust-launch)). Ours should add almost nothing (our guess).

### Main conclusions and what they rest on

| Conclusion | Source that is not selling the product |
|---|---|
| The model takes most of the time, except with very many documents | RAGMark and Shen et al., both research papers |
| Ready-made libraries remove most of Python's slowness | BM25S paper (by the library's author, a university researcher) for keyword search. For search by meaning, our guess |
| Adding clean text is mostly embedding and storing | StrucChunk paper for embedding. The share of storing is our guess |
| Our own switch suits this project better than LiteLLM | LiteLLM's own pages, which here speak against its use, and our guess |
| Custom Rust is unlikely to pass the mark against those libraries | Our guess, from the calculation above |

### Evidence that points the other way

- **Very large collections:** a study of 64 billion passages found that search could take over 80% of the total hardware time (time multiplied by the hardware used, not the user's wait) with an 8-billion-parameter model, short prompts and short answers, falling to about 31% with longer ones (measured in a simulation, [RAGO](https://ar5iv.labs.arxiv.org/html/2503.14649)).
- **Python inside model servers:** the makers of vLLM found that only 38% of its time went to the graphics card's work, on a very fast card (company claim, [vLLM](https://blog.vllm.ai/2024/09/05/perf-update.html)). They reduced this without moving to Rust.
- **Memory:** LiteLLM reports 359 MB for Python and 32 MB for Rust (company claim, [LiteLLM](https://docs.litellm.ai/blog/litellm-rust-launch)). Memory is not part of our mark, but we will record it.

- **Databases after many changes:** with 10 million documents, a test by one developer found that databases got worse at finding the right ones after 10% had been replaced. An old version of Qdrant could not finish its deletions (measured, [vecops-bench](https://github.com/debu-sinha/vecops-bench)). Our system is at least 100 times smaller, but we will check this after every update.

### A cheaper way to save time

Giving the model less to read can save more than faster code. In RAGMark, sorting 10 passages and keeping the best ones cut the model's reading time from 322 ms to 165 ms, and the sorting took 24 ms (measured, [RAGMark](https://arxiv.org/html/2609.05760)). All three versions could do this, so it does not favour Rust.

### Noticing endless repetition

- **Rule:** under 20% different words, and a compressed size of at most 12% of the original. These limits come from [LoopGuard](https://arxiv.org/html/2604.10044), which checks the last 256 tokens while the model writes. Our answers are about that short, so we must test these limits with examples.
- **How often it happens:** up to about 4% of answers from two reasoning models with 14 and 32 billion parameters, at settings with little randomness and even with a common setting against repetition (measured, [LZ Penalty](https://arxiv.org/html/2504.20131v3)). With prompts made to cause it, a model with 1 billion parameters repeated itself in 95% to 100% of runs (measured, [LoopGuard](https://arxiv.org/html/2604.10044)). We found no figure for normal use of models like ours.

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
| Adding documents | One command reads a folder of text files and handles new, changed and deleted ones. It skips unchanged files by date and size |
| Web page | One simple page that shows the sources, then the answer as it is written, as plain text |
| Data | About 30 made-up documents and 60 questions: 30 with an answer in the documents, 20 without one, 10 dangerous |
| Search | Keyword search and search by meaning, both in plain Python, with their results combined |
| Libraries | FastAPI for the web part. None for search |
| Container | It can reach only the model server, runs without administrator rights, and has fixed processor and memory limits |
| Accuracy measurements | Right documents found, correct answers, and the three refusal scores separately |
| Speed measurements | Time per step and in total, time to the first word, time to add documents, for one person and for 10 at once, plus memory |
| Same-result tests | Fixed questions with saved results, which versions 2 and 3 must match later |
| Left out | Real data, guardrail models, daily updates during use and the backup model (M3), Qdrant and fast libraries (M4), Rust (M5), the improved pipeline (M7) |

**One decision for you, before M3:** SciFact is clean text, but real companies also have PDFs, where reading takes longest. Should M3 include a small set of public PDFs? We suggest yes, measured separately.

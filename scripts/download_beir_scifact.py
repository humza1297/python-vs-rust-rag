"""Download and convert the public BEIR SciFact benchmark into sandbox JSONL format."""

from __future__ import annotations

import argparse
import io
import json
import zipfile
from collections import defaultdict
from pathlib import Path

import httpx

BEIR_SCIFACT_URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip"


def download_and_convert(out_dir: Path, max_queries: int | None = None) -> None:
    """Fetch scifact.zip and emit corpus.jsonl and eval.jsonl matching sandbox schema."""
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Downloading BEIR SciFact from {BEIR_SCIFACT_URL} ...")
    with httpx.Client(timeout=120.0, follow_redirects=True) as client:
        resp = client.get(BEIR_SCIFACT_URL)
        resp.raise_for_status()

    zf = zipfile.ZipFile(io.BytesIO(resp.content))

    # 1. Corpus
    corpus_out = out_dir / "corpus.jsonl"
    doc_count = 0
    with zf.open("scifact/corpus.jsonl") as src, corpus_out.open("w", encoding="utf-8") as dst:
        for raw_line in src:
            rec = json.loads(raw_line)
            doc = {
                "doc_id": str(rec["_id"]),
                "tenant_id": "beir_scifact",
                "title": rec.get("title", ""),
                "text": f"{rec.get('title', '').strip()}\n\n{rec.get('text', '').strip()}".strip(),
                "metadata": {"source": "beir_scifact"},
            }
            dst.write(json.dumps(doc, ensure_ascii=False) + "\n")
            doc_count += 1

    # 2. Qrels (test split)
    qrels: dict[str, list[str]] = defaultdict(list)
    with zf.open("scifact/qrels/test.tsv") as qf:
        header = qf.readline()  # skip header
        _ = header
        for raw_line in qf:
            parts = raw_line.decode("utf-8").strip().split("\t")
            if len(parts) >= 3 and int(parts[2]) > 0:
                qrels[parts[0]].append(parts[1])

    # 3. Queries present in test qrels
    eval_out = out_dir / "eval.jsonl"
    eval_count = 0
    with zf.open("scifact/queries.jsonl") as qsrc, eval_out.open("w", encoding="utf-8") as edst:
        for raw_line in qsrc:
            rec = json.loads(raw_line)
            qid = str(rec["_id"])
            if qid not in qrels:
                continue
            item = {
                "query_id": qid,
                "tenant_id": "beir_scifact",
                "question": rec["text"],
                "relevant_doc_ids": qrels[qid],
                "expected_facts": [],
                "category": "beir_scifact",
            }
            edst.write(json.dumps(item, ensure_ascii=False) + "\n")
            eval_count += 1
            if max_queries is not None and eval_count >= max_queries:
                break

    print(f"Wrote {doc_count} corpus docs to {corpus_out}")
    print(f"Wrote {eval_count} eval queries to {eval_out}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download BEIR SciFact into sandbox JSONL files.")
    parser.add_argument("--out-dir", type=Path, default=Path("data/beir_scifact"))
    parser.add_argument("--max-queries", type=int, default=None)
    args = parser.parse_args()
    download_and_convert(args.out_dir, max_queries=args.max_queries)


if __name__ == "__main__":
    main()

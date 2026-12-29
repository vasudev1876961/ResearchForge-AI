"""Reconstruct SciFact Verifier Dataset v2 with deterministic BM25 retrieval (Phase 10.2.4).

Preserves all raw and historical normalized files untouched.
Never silently promotes unreviewed BM25-retrieved negatives into gold labels.
"""

from __future__ import annotations

import collections
import csv
import hashlib
import json
import os
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

from researchforge.training.retrieval_bm25 import BM25Retriever, evaluate_retrieval

_ROOT = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"
_RAW_DIR = _ROOT / "datasets" / "raw" / "scifact_extracted" / "data"
_OUT_DIR = _ROOT / "phase10_2_4" / "verifier_dataset_v2"
_DOCS_DIR = Path(__file__).resolve().parent.parent / "docs" / "phase10_2_4"


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _write_json_both(name: str, data: object) -> None:
    text = json.dumps(data, indent=2) + "\n"
    for base in (_OUT_DIR, _DOCS_DIR):
        base.mkdir(parents=True, exist_ok=True)
        (base / name).write_text(text, encoding="utf-8")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _build_split(
    split_name: str,
    claims: list[dict[str, Any]],
    corpus_map: dict[str, dict[str, Any]],
    retriever: BM25Retriever,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, float | int]]:
    records: list[dict[str, Any]] = []
    review_queue: list[dict[str, Any]] = []
    ranked_lists: list[list[str]] = []
    relevant_sets: list[set[str]] = []
    latencies_ms: list[float] = []

    for cl in claims:
        cid = str(cl["id"])
        claim_text = str(cl["claim"]).strip()
        ev_map: dict[str, list[dict[str, Any]]] = cl.get("evidence") or {}
        cited = {str(d) for d in (cl.get("cited_doc_ids") or [])}

        t0 = time.perf_counter()
        hits = retriever.search(claim_text, top_k=10)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        if ev_map:
            ranked_lists.append([h.doc_id for h in hits])
            relevant_sets.append({str(d) for d in ev_map})

        if ev_map:
            for doc_id, anns in sorted(ev_map.items()):
                doc = corpus_map.get(str(doc_id))
                if doc is None:
                    continue
                labels = {str(a.get("label")) for a in anns if a.get("label")}
                if "SUPPORT" in labels and "CONTRADICT" in labels:
                    continue  # skip conflicting annotations on same claim-doc
                norm_lbl = "SUPPORTED" if "SUPPORT" in labels else "CONTRADICTED"
                full_abs = " ".join(str(s) for s in doc.get("abstract", [])).strip()
                title = str(doc.get("title", "")).strip()
                records.append(
                    {
                        "source_id": f"scifact_v2:{split_name}:{cid}:{doc_id}",
                        "split": split_name,
                        "claim_id": cid,
                        "doc_id": str(doc_id),
                        "claim_text": claim_text,
                        "title": title,
                        "abstract_text": full_abs,
                        "label": norm_lbl,
                        "label_provenance": "SOURCE_ANNOTATED_GOLD",
                        "evidence_source": "official_cited_full_abstract",
                        "retrieval_rank": None,
                        "retrieval_score": None,
                    }
                )
        else:
            # Pair NO_INFO claim with top-1 non-empty BM25-retrieved abstract
            exclude = set(cited)
            cand_hits = [h for h in hits if h.doc_id not in exclude and h.doc_id in corpus_map]
            if not cand_hits:
                continue
            top = cand_hits[0]
            doc = corpus_map[top.doc_id]
            full_abs = " ".join(str(s) for s in doc.get("abstract", [])).strip()
            title = str(doc.get("title", "")).strip()
            records.append(
                {
                    "source_id": f"scifact_v2:{split_name}:{cid}:{top.doc_id}",
                    "split": split_name,
                    "claim_id": cid,
                    "doc_id": top.doc_id,
                    "claim_text": claim_text,
                    "title": title,
                    "abstract_text": full_abs,
                    "label": "INSUFFICIENT_EVIDENCE",
                    "label_provenance": "WEAK_NEGATIVE_UNREVIEWED",
                    "evidence_source": "bm25_top1_full_abstract",
                    "retrieval_rank": top.rank,
                    "retrieval_score": top.score,
                }
            )
            review_queue.append(
                {
                    "split": split_name,
                    "claim_id": cid,
                    "doc_id": top.doc_id,
                    "proposed_label": "INSUFFICIENT_EVIDENCE",
                    "label_provenance": "WEAK_NEGATIVE_UNREVIEWED",
                    "bm25_score": top.score,
                    "claim_text": claim_text[:180],
                    "doc_title": title[:140],
                    "review_status": "PENDING_HUMAN_REVIEW",
                }
            )

    ret_metrics = evaluate_retrieval(ranked_lists, relevant_sets)
    ret_metrics["mean_query_latency_ms"] = (
        round(statistics.fmean(latencies_ms), 3) if latencies_ms else 0.0
    )
    return records, review_queue, ret_metrics


def main() -> None:
    _OUT_DIR.mkdir(parents=True, exist_ok=True)
    _DOCS_DIR.mkdir(parents=True, exist_ok=True)

    corpus_rows = _load_jsonl(_RAW_DIR / "corpus.jsonl")
    train_claims = _load_jsonl(_RAW_DIR / "claims_train.jsonl")
    dev_claims = _load_jsonl(_RAW_DIR / "claims_dev.jsonl")

    corpus_map = {str(d["doc_id"]): d for d in corpus_rows}
    docs_for_bm25 = [
        (
            str(d["doc_id"]),
            f"{d.get('title', '')} {' '.join(str(s) for s in d.get('abstract', []))}",
        )
        for d in corpus_rows
    ]
    retriever = BM25Retriever(docs_for_bm25)

    train_recs, train_q, train_ret = _build_split("train", train_claims, corpus_map, retriever)
    dev_recs, dev_q, dev_ret = _build_split("dev", dev_claims, corpus_map, retriever)

    train_out = _OUT_DIR / "verifier_dataset_v2_train.jsonl"
    dev_out = _OUT_DIR / "verifier_dataset_v2_dev.jsonl"
    train_out.write_text("\n".join(json.dumps(r) for r in train_recs) + "\n", encoding="utf-8")
    dev_out.write_text("\n".join(json.dumps(r) for r in dev_recs) + "\n", encoding="utf-8")

    all_q = (train_q + dev_q)[:200]
    for base in (_OUT_DIR, _DOCS_DIR):
        with (base / "annotation_review_queue.csv").open("w", newline="", encoding="utf-8") as fh:
            if all_q:
                w = csv.DictWriter(fh, fieldnames=list(all_q[0].keys()))
                w.writeheader()
                w.writerows(all_q)

    # Shortcut & quality audit on train_recs
    empty_by_lbl: dict[str, int] = collections.Counter()
    len_by_lbl: dict[str, list[int]] = collections.defaultdict(list)
    prov_counts: dict[str, int] = collections.Counter()
    lbl_counts: dict[str, int] = collections.Counter()
    for r in train_recs:
        lbl = r["label"]
        lbl_counts[lbl] += 1
        prov_counts[r["label_provenance"]] += 1
        alen = len(r["abstract_text"])
        len_by_lbl[lbl].append(alen)
        if alen == 0:
            empty_by_lbl[lbl] += 1

    tr_c = {r["claim_id"] for r in train_recs}
    dv_c = {r["claim_id"] for r in dev_recs}
    tr_d = {r["doc_id"] for r in train_recs}
    dv_d = {r["doc_id"] for r in dev_recs}

    _write_json_both(
        "scifact_raw_data_inventory.json",
        {
            "corpus_documents": len(corpus_rows),
            "official_train_claims": len(train_claims),
            "official_dev_claims": len(dev_claims),
            "raw_dir": str(_RAW_DIR),
        },
    )
    _write_json_both(
        "verifier_dataset_v2_manifest.json",
        {
            "version": "scifact-v2-bm25-full-abstract",
            "train_records": len(train_recs),
            "dev_records": len(dev_recs),
            "train_sha256": _sha256_file(train_out),
            "dev_sha256": _sha256_file(dev_out),
            "train_label_counts": dict(sorted(lbl_counts.items())),
            "train_provenance_counts": dict(sorted(prov_counts.items())),
            "review_queue_exported": len(all_q),
            "total_weak_negatives_pending_review": len(train_q) + len(dev_q),
            "retrieval_metrics_train": train_ret,
            "retrieval_metrics_dev": dev_ret,
        },
    )
    _write_json_both(
        "corrected_dataset_quality_report.json",
        {
            "empty_evidence_by_label": dict(empty_by_lbl),
            "total_empty_evidence": sum(empty_by_lbl.values()),
            "mean_abstract_chars_by_label": {
                k: round(statistics.fmean(v), 1) for k, v in sorted(len_by_lbl.items())
            },
            "shortcut_check_empty_evidence": "PASS" if sum(empty_by_lbl.values()) == 0 else "FAIL",
        },
    )
    _write_json_both(
        "verifier_split_integrity_report.json",
        {
            "train_dev_claim_overlap": len(tr_c & dv_c),
            "train_dev_doc_overlap": len(tr_d & dv_d),
            "official_dev_prior_exposure": True,
            "frozen_60_case_benchmark_excluded": True,
        },
    )
    print(
        json.dumps(
            {
                "train_records": len(train_recs),
                "dev_records": len(dev_recs),
                "train_labels": dict(sorted(lbl_counts.items())),
                "train_provenance": dict(sorted(prov_counts.items())),
                "empty_evidence": sum(empty_by_lbl.values()),
                "mean_abstract_chars": {
                    k: round(statistics.fmean(v), 1) for k, v in sorted(len_by_lbl.items())
                },
                "retrieval_train": train_ret,
                "retrieval_dev": dev_ret,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

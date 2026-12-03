"""Prefiltered Hybrid Retriever (PostgreSQL pgvector + TSVECTOR RRF & SQLite parity)."""

import json
import math
import re
from collections import Counter
from collections.abc import Sequence

import numpy as np
from sqlalchemy import select, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.db.models import MeetingORM, TranscriptChunkORM
from app.domain.models import RetrievedChunk

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}", re.IGNORECASE)


def _tokenize(value: str) -> list[str]:
    return _TOKEN_RE.findall(value.lower())


def build_pg_hybrid_sql(*, has_meeting_filter: bool, has_speaker_filter: bool) -> str:
    """Build PostgreSQL CTE query filtering metadata BEFORE lexical/vector RRF fusion."""
    predicates: list[str] = []
    if has_meeting_filter:
        predicates.append("c.meeting_id = :meeting_id")
    if has_speaker_filter:
        predicates.append("c.speakers @> CAST(:speaker_json AS jsonb)")

    where_clause = f"WHERE {' AND '.join(predicates)}" if predicates else ""

    return f"""
WITH prefiltered AS (
    SELECT
        c.id AS chunk_id,
        c.meeting_id,
        m.short_code,
        m.title AS meeting_title,
        m.meeting_date,
        c.timestamp_label,
        c.start_sec,
        c.end_sec,
        c.utterance_start_idx,
        c.utterance_end_idx,
        c.speakers,
        c.content,
        c.tsv,
        c.embedding
    FROM transcript_chunks c
    JOIN meetings m ON m.id = c.meeting_id
    {where_clause}
),
q AS (
    SELECT websearch_to_tsquery('english', :query) AS tsq
),
lexical AS (
    SELECT
        p.chunk_id,
        ts_rank_cd(p.tsv, q.tsq) AS bm25_score,
        ROW_NUMBER() OVER (ORDER BY ts_rank_cd(p.tsv, q.tsq) DESC, p.start_sec ASC) AS lex_rank
    FROM prefiltered p, q
    WHERE p.tsv @@ q.tsq
    ORDER BY bm25_score DESC
    LIMIT :candidate_limit
),
vector AS (
    SELECT
        p.chunk_id,
        GREATEST(0.0, 1.0 - (p.embedding <=> CAST(:query_vec AS vector))) AS vector_score,
        ROW_NUMBER() OVER (
            ORDER BY p.embedding <=> CAST(:query_vec AS vector) ASC, p.start_sec ASC
        ) AS vec_rank
    FROM prefiltered p
    WHERE p.embedding IS NOT NULL
    ORDER BY p.embedding <=> CAST(:query_vec AS vector) ASC
    LIMIT :candidate_limit
),
fused AS (
    SELECT
        COALESCE(l.chunk_id, v.chunk_id) AS chunk_id,
        COALESCE(l.bm25_score, 0.0) AS bm25_score,
        COALESCE(v.vector_score, 0.0) AS vector_score,
        (
            COALESCE(1.0 / (:rrf_k + l.lex_rank), 0.0)
            + COALESCE(1.0 / (:rrf_k + v.vec_rank), 0.0)
        ) AS rrf_score
    FROM lexical l
    FULL OUTER JOIN vector v ON l.chunk_id = v.chunk_id
)
SELECT
    p.chunk_id,
    p.meeting_id,
    p.short_code,
    p.meeting_title,
    p.meeting_date,
    p.timestamp_label,
    p.start_sec,
    p.end_sec,
    p.utterance_start_idx,
    p.utterance_end_idx,
    p.speakers,
    p.content,
    f.bm25_score,
    f.vector_score,
    f.rrf_score
FROM fused f
JOIN prefiltered p ON p.chunk_id = f.chunk_id
ORDER BY f.rrf_score DESC, p.meeting_date ASC, p.start_sec ASC
LIMIT :candidate_limit
""".strip()


def compile_pg_hybrid_sql(
    *, has_meeting_filter: bool = True, has_speaker_filter: bool = False
) -> str:
    """Compile SQL string for PostgreSQL dialect inspection in unit tests."""
    stmt = text(
        build_pg_hybrid_sql(
            has_meeting_filter=has_meeting_filter,
            has_speaker_filter=has_speaker_filter,
        )
    )
    return str(stmt.compile(dialect=postgresql.dialect()))


def reciprocal_rank_fusion(
    lexical_ranks: dict[str, int],
    vector_ranks: dict[str, int],
    *,
    rrf_k: int = 60,
) -> dict[str, float]:
    """Compute Reciprocal Rank Fusion scores across lexical and vector rank dicts."""
    all_ids = set(lexical_ranks) | set(vector_ranks)
    scores: dict[str, float] = {}
    for cid in all_ids:
        score = 0.0
        if cid in lexical_ranks:
            score += 1.0 / (rrf_k + lexical_ranks[cid])
        if cid in vector_ranks:
            score += 1.0 / (rrf_k + vector_ranks[cid])
        scores[cid] = score
    return scores


def _bm25_scores(query: str, corpus_texts: Sequence[str]) -> list[float]:
    """Compute Okapi BM25 scores across prefiltered documents (k1=1.5, b=0.75)."""
    query_terms = _tokenize(query)
    if not query_terms or not corpus_texts:
        return [0.0] * len(corpus_texts)

    doc_tokens = [_tokenize(doc) for doc in corpus_texts]
    doc_freqs: Counter[str] = Counter()
    for tokens in doc_tokens:
        doc_freqs.update(set(tokens))

    n_docs = len(doc_tokens)
    avgdl = sum(len(t) for t in doc_tokens) / max(1, n_docs)
    k1 = 1.5
    b = 0.75

    scores: list[float] = []
    unique_query_terms = set(query_terms)
    for tokens in doc_tokens:
        if not tokens:
            scores.append(0.0)
            continue
        tf = Counter(tokens)
        dl = len(tokens)
        doc_score = 0.0
        for term in unique_query_terms:
            df = doc_freqs.get(term, 0)
            if df == 0 or term not in tf:
                continue
            idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
            freq = tf[term]
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            doc_score += idf * ((freq * (k1 + 1.0)) / max(1e-9, denom))
        scores.append(doc_score)
    return scores


def _cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, float(np.dot(a, b) / (norm_a * norm_b)))


class HybridRetriever:
    """Executes prefiltered hybrid retrieval across PostgreSQL pgvector and SQLite fallback."""

    def search(
        self,
        db: Session,
        *,
        query: str,
        query_embedding: Sequence[float],
        meeting_id: str | None = None,
        speaker: str | None = None,
        top_k: int = 6,
        rrf_k: int = 60,
        max_per_meeting: int = 3,
    ) -> list[RetrievedChunk]:
        dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
        candidate_limit = max(top_k * 4, 24)

        if dialect_name == "postgresql":
            raw_candidates = self._search_postgres(
                db,
                query=query,
                query_embedding=query_embedding,
                meeting_id=meeting_id,
                speaker=speaker,
                candidate_limit=candidate_limit,
                rrf_k=rrf_k,
            )
        else:
            raw_candidates = self._search_sqlite(
                db,
                query=query,
                query_embedding=query_embedding,
                meeting_id=meeting_id,
                speaker=speaker,
                rrf_k=rrf_k,
            )

        if not raw_candidates:
            return []

        if meeting_id is None:
            selected = self._apply_meeting_diversity(
                raw_candidates, top_k=top_k, max_per_meeting=max_per_meeting
            )
            # Sort cross-meeting context chronologically so superseded decisions are obvious
            selected.sort(key=lambda c: (c.meeting_date, c.start_sec))
            return selected

        return raw_candidates[:top_k]

    def _apply_meeting_diversity(
        self,
        candidates: list[RetrievedChunk],
        *,
        top_k: int,
        max_per_meeting: int,
    ) -> list[RetrievedChunk]:
        counts: dict[str, int] = {}
        selected: list[RetrievedChunk] = []
        overflow: list[RetrievedChunk] = []

        for chunk in candidates:
            used = counts.get(chunk.meeting_id, 0)
            if used < max_per_meeting:
                selected.append(chunk)
                counts[chunk.meeting_id] = used + 1
                if len(selected) >= top_k:
                    break
            else:
                overflow.append(chunk)

        if len(selected) < top_k and overflow:
            for chunk in overflow:
                selected.append(chunk)
                if len(selected) >= top_k:
                    break

        return selected

    def _search_postgres(
        self,
        db: Session,
        *,
        query: str,
        query_embedding: Sequence[float],
        meeting_id: str | None,
        speaker: str | None,
        candidate_limit: int,
        rrf_k: int,
    ) -> list[RetrievedChunk]:
        sql = build_pg_hybrid_sql(
            has_meeting_filter=meeting_id is not None,
            has_speaker_filter=bool(speaker),
        )
        vec_literal = "[" + ",".join(f"{float(v):.8f}" for v in query_embedding) + "]"
        params: dict[str, object] = {
            "query": query,
            "query_vec": vec_literal,
            "rrf_k": rrf_k,
            "candidate_limit": candidate_limit,
        }
        if meeting_id is not None:
            params["meeting_id"] = meeting_id
        if speaker:
            params["speaker_json"] = json.dumps([speaker])

        rows = db.execute(text(sql), params).mappings().all()
        results: list[RetrievedChunk] = []
        for row in rows:
            speakers_val = row["speakers"]
            if isinstance(speakers_val, str):
                speakers_val = json.loads(speakers_val)
            results.append(
                RetrievedChunk(
                    chunk_id=str(row["chunk_id"]),
                    meeting_id=str(row["meeting_id"]),
                    short_code=str(row["short_code"]),
                    meeting_title=str(row["meeting_title"]),
                    meeting_date=str(row["meeting_date"]),
                    timestamp_label=str(row["timestamp_label"]),
                    start_sec=int(row["start_sec"]),
                    end_sec=int(row["end_sec"]),
                    utterance_start_idx=int(row["utterance_start_idx"]),
                    utterance_end_idx=int(row["utterance_end_idx"]),
                    speakers=list(speakers_val or []),
                    bm25_score=round(float(row["bm25_score"]), 4),
                    vector_score=round(float(row["vector_score"]), 4),
                    rrf_score=round(float(row["rrf_score"]), 6),
                    excerpt=str(row["content"]),
                )
            )
        return results

    def _search_sqlite(
        self,
        db: Session,
        *,
        query: str,
        query_embedding: Sequence[float],
        meeting_id: str | None,
        speaker: str | None,
        rrf_k: int,
    ) -> list[RetrievedChunk]:
        stmt = select(TranscriptChunkORM, MeetingORM).join(
            MeetingORM, TranscriptChunkORM.meeting_id == MeetingORM.id
        )
        if meeting_id is not None:
            stmt = stmt.where(TranscriptChunkORM.meeting_id == meeting_id)

        rows = db.execute(stmt).all()
        prefiltered: list[tuple[TranscriptChunkORM, MeetingORM]] = []
        speaker_norm = speaker.strip().lower() if speaker else None
        for chunk_orm, meeting_orm in rows:
            if speaker_norm:
                chunk_speakers = [s.lower() for s in (chunk_orm.speakers or [])]
                if speaker_norm not in chunk_speakers:
                    continue
            prefiltered.append((chunk_orm, meeting_orm))

        if not prefiltered:
            return []

        bm25_raw = _bm25_scores(query, [c.embedded_text for c, _ in prefiltered])
        vec_scores = [
            _cosine_similarity(query_embedding, c.embedding or []) for c, _ in prefiltered
        ]

        lex_pairs = sorted(
            [
                (prefiltered[i][0].id, bm25_raw[i], prefiltered[i][0].start_sec)
                for i in range(len(prefiltered))
                if bm25_raw[i] > 0.0
            ],
            key=lambda item: (-item[1], item[2]),
        )
        vec_pairs = sorted(
            [
                (prefiltered[i][0].id, vec_scores[i], prefiltered[i][0].start_sec)
                for i in range(len(prefiltered))
            ],
            key=lambda item: (-item[1], item[2]),
        )

        lex_ranks = {cid: idx + 1 for idx, (cid, _, _) in enumerate(lex_pairs)}
        vec_ranks = {cid: idx + 1 for idx, (cid, _, _) in enumerate(vec_pairs)}
        rrf_scores = reciprocal_rank_fusion(lex_ranks, vec_ranks, rrf_k=rrf_k)

        scored: list[RetrievedChunk] = []
        for idx, (chunk_orm, meeting_orm) in enumerate(prefiltered):
            scored.append(
                RetrievedChunk(
                    chunk_id=chunk_orm.id,
                    meeting_id=chunk_orm.meeting_id,
                    short_code=meeting_orm.short_code,
                    meeting_title=meeting_orm.title,
                    meeting_date=meeting_orm.meeting_date,
                    timestamp_label=chunk_orm.timestamp_label,
                    start_sec=chunk_orm.start_sec,
                    end_sec=chunk_orm.end_sec,
                    utterance_start_idx=chunk_orm.utterance_start_idx,
                    utterance_end_idx=chunk_orm.utterance_end_idx,
                    speakers=list(chunk_orm.speakers or []),
                    bm25_score=round(float(bm25_raw[idx]), 4),
                    vector_score=round(float(vec_scores[idx]), 4),
                    rrf_score=round(float(rrf_scores.get(chunk_orm.id, 0.0)), 6),
                    excerpt=chunk_orm.content,
                )
            )

        scored.sort(key=lambda c: (-c.rrf_score, -c.vector_score, c.meeting_date, c.start_sec))
        return scored

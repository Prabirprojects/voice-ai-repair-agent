"""LangChain-compatible RAG retriever over the HomeCare FAQ and standard price list.

Design guarantee:
- Answers ONLY from facts present in `data/faq_and_prices.md`.
- Detects unknown/open-ended repair cost questions (e.g., "How much will the repair cost?",
  PCB/compressor quotes) and explicitly reports `found=False, needs_human=True` so the
  agent never hallucinates a price.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import Field

from src.config import FAQ_PATH
from src.schemas import RAGAnswer

STOP_WORDS = {
    "the", "is", "are", "a", "an", "to", "for", "of", "in", "on", "at", "my",
    "will", "be", "it", "this", "that", "and", "or", "with", "do", "you", "have",
    "can", "me", "please", "what", "how", "much", "does", "there", "if",
}

UNKNOWN_PRICE_TRIGGERS = (
    "repair cost",
    "total cost",
    "exact cost",
    "pcb",
    "motherboard",
    "compressor",
    "motor rewind",
    "kitna kharcha",
    "kitne paise",
    "exact price",
)

SPECIFIC_KNOWN_PRICES = (
    "inspection",
    "visiting",
    "visit fee",
    "general service",
    "general servicing",
    "gas refill",
    "drain cleaning",
    "gasket",
    "door switch",
    "warranty",
    "cancel",
    "reschedule",
    "hours",
    "timing",
    "slot",
    "language",
    "hindi",
    "area",
    "burning",
    "smoke",
    "spark",
)


def _tokenize(text: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if t not in STOP_WORDS and len(t) > 1]


def load_faq_documents(faq_path: Path = FAQ_PATH) -> List[Document]:
    """Split markdown FAQ into section-level LangChain Document chunks."""
    text = faq_path.read_text(encoding="utf-8")
    sections = re.split(r"\n##\s+", text)
    docs: List[Document] = []
    for block in sections:
        block = block.strip()
        if not block or block.startswith("# HomeCare"):
            continue
        lines = block.splitlines()
        title = lines[0].strip()
        body = "\n".join(line.strip("- ").strip() for line in lines[1:] if line.strip())
        if "NOT Covered" in title:
            continue
        docs.append(Document(page_content=body, metadata={"section": title}))
    return docs


class FAQKeywordTFIDFRetriever(BaseRetriever):
    """Lightweight offline LangChain BaseRetriever using cosine TF-IDF similarity."""

    documents: List[Document] = Field(default_factory=list)
    k: int = 2

    def _score_docs(self, query: str) -> List[Tuple[Document, float]]:
        q_tokens = _tokenize(query)
        if not q_tokens or not self.documents:
            return []
        doc_tokens_list = [_tokenize(f"{d.metadata.get('section', '')} {d.page_content}") for d in self.documents]
        n_docs = len(self.documents)
        df: Counter[str] = Counter()
        for dt in doc_tokens_list:
            for tok in set(dt):
                df[tok] += 1

        def tfidf_vec(tokens: List[str]) -> Dict[str, float]:
            tf = Counter(tokens)
            return {
                tok: (count / max(len(tokens), 1)) * (math.log((n_docs + 1) / (df[tok] + 1)) + 1.0)
                for tok, count in tf.items()
            }

        qv = tfidf_vec(q_tokens)
        q_norm = math.sqrt(sum(v * v for v in qv.values())) or 1.0
        scored: List[Tuple[Document, float]] = []
        for doc, dt in zip(self.documents, doc_tokens_list):
            dv = tfidf_vec(dt)
            d_norm = math.sqrt(sum(v * v for v in dv.values())) or 1.0
            dot = sum(val * dv.get(tok, 0.0) for tok, val in qv.items())
            scored.append((doc, dot / (q_norm * d_norm)))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[: self.k]

    def _get_relevant_documents(self, query: str, *, run_manager: CallbackManagerForRetrieverRun) -> List[Document]:
        return [doc for doc, _ in self._score_docs(query)]


class RepairFAQRAG:
    """Grounded FAQ/price-list Q&A service returning RAGAnswer with escalation on miss."""

    def __init__(self, faq_path: Path = FAQ_PATH, threshold: float = 0.22) -> None:
        self.documents = load_faq_documents(faq_path)
        self.retriever = FAQKeywordTFIDFRetriever(documents=self.documents, k=2)
        self.threshold = threshold

    def answer(self, query: str) -> RAGAnswer:
        q_low = query.lower()

        # Guardrail: open-ended/unlisted repair cost inquiries MUST escalate honestly.
        has_unknown_price_term = any(t in q_low for t in UNKNOWN_PRICE_TRIGGERS)
        has_specific_known_term = any(t in q_low for t in SPECIFIC_KNOWN_PRICES)
        if has_unknown_price_term and not has_specific_known_term:
            return RAGAnswer(
                query=query,
                found=False,
                answer=(
                    "I do not have the exact repair cost for that issue in my FAQ or standard price list. "
                    "I will pass your question to a human specialist who can confirm the estimate for you."
                ),
                matched_section=None,
                score=0.0,
                needs_human=True,
            )

        scored = self.retriever._score_docs(query)
        if not scored or scored[0][1] < self.threshold:
            return RAGAnswer(
                query=query,
                found=False,
                answer=(
                    "I don't have that exact answer in our FAQ and price list. "
                    "I am passing this to a human agent who will call you back shortly."
                ),
                matched_section=None,
                score=round(scored[0][1], 3) if scored else 0.0,
                needs_human=True,
            )

        best_doc, score = scored[0]
        section = best_doc.metadata.get("section", "FAQ")
        return RAGAnswer(
            query=query,
            found=True,
            answer=best_doc.page_content,
            matched_section=section,
            score=round(score, 3),
            needs_human=False,
        )

"""RAG: answers customer questions only from data/faq.json.

1. Retrieve: find the closest FAQ entry with multilingual embeddings.
2. Check: too far away, or an entry marked "known": false, means we do not know.
3. Generate: with an AI model, write the answer in the customer's language from that entry only.
"""
from dataclasses import dataclass

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.vectorstores import InMemoryVectorStore
from langsmith import traceable

MIN_SCORE = 0.45  # chosen from the questions in tests/test_faq.py

PROMPT = ChatPromptTemplate.from_messages([
    ("system", "Answer the customer in one or two short sentences. Write in the same language and script as the "
               "customer's message: Hindi in Devanagari gets Hindi in Devanagari, and so on. Use only this text and add "
               "no other facts or prices:\n{context}"),
    ("human", "Customer's message: {said}"),
])


@dataclass
class FaqAnswer:
    found: bool
    text: str
    source: str | None
    score: float


class LocalEmbeddings(Embeddings):
    """Runs on this computer, understands Hindi and English, needs no API key."""

    def __init__(self, name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"):
        from fastembed import TextEmbedding
        self._model = TextEmbedding(name)

    def embed_documents(self, texts): return [v.tolist() for v in self._model.embed(texts)]
    def embed_query(self, text): return self.embed_documents([text])[0]


class Faq:
    def __init__(self, entries, embeddings, model=None):
        self._store = InMemoryVectorStore(embeddings)
        self._store.add_documents([Document(q, metadata=e) for e in entries for q in e["questions"]])
        self._writer = PROMPT | model if model else None

    @traceable(run_type="retriever", name="faq_lookup")
    def _closest(self, question):
        return self._store.similarity_search_with_score(question, k=1)[0]

    def answer(self, question, said=None) -> FaqAnswer:
        """question is used for the search; said is the customer's own words, used to pick the language."""
        doc, score = self._closest(question)
        entry = doc.metadata
        if score < MIN_SCORE:
            return FaqAnswer(False, "I do not have that information.", None, score)
        if not entry["known"]:
            return FaqAnswer(False, entry["answer"], entry["id"], score)
        text = entry["answer"]
        if self._writer:
            text = self._writer.invoke({"context": text, "said": said or question}).text
        return FaqAnswer(True, text, entry["id"], score)

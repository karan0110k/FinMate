import numpy as np

from config import EMBEDDING_MODEL
from services.groq_client import chat_completion

_model = None


def _get_model():
    # Imported lazily: sentence-transformers/torch are slow to load and not
    # needed until the first chat request.
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model


def _expense_to_text(expense):
    return (
        f"On {expense['date']}, spent {expense['amount']} on {expense['category']}: "
        f"{expense['description']}"
    )


def _top_k_relevant(question, expenses, k=8):
    if not expenses:
        return []

    model = _get_model()
    texts = [_expense_to_text(e) for e in expenses]

    corpus_embeddings = model.encode(texts, normalize_embeddings=True)
    query_embedding = model.encode([question], normalize_embeddings=True)[0]

    scores = corpus_embeddings @ query_embedding
    top_indices = np.argsort(scores)[::-1][:k]

    return [texts[i] for i in top_indices]


def answer_question(question, expenses):
    """Retrieval-augmented answer: embed + rank expenses by relevance, then
    ask the Groq LLM to answer using only that retrieved context."""
    relevant = _top_k_relevant(question, expenses)

    if not relevant:
        context = "No expenses recorded yet."
    else:
        context = "\n".join(f"- {line}" for line in relevant)

    system_prompt = (
        "You are a personal finance assistant. Answer the user's question using "
        "ONLY the expense records provided below as context. If the answer can't "
        "be determined from them, say so honestly. Keep answers concise.\n\n"
        f"Expense records:\n{context}"
    )

    return chat_completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question},
        ],
        temperature=0.3,
    )

"""
Embedding model wrapper - one place all embedding calls go through, so the
model choice/dimension is changed in exactly one spot if it ever needs to.

Model: OpenAI text-embedding-3-small, 1536 dimensions - MUST match
models.EMBEDDING_DIM (the pgvector column size). Reuses the existing OpenAI
provider already used for classification/summary, no new provider.
"""

from openai import OpenAI

from config import OPENAI_API_KEY

EMBEDDING_MODEL = "text-embedding-3-small"

client = OpenAI(api_key=OPENAI_API_KEY)


def embed_text(text: str) -> list[float]:
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=text)
    return response.data[0].embedding

import asyncio
import logging
from typing import Optional


logger = logging.getLogger(__name__)
EXPECTED_EMBEDDING_DIMENSIONS = 768


async def embed_text(text: str, config) -> Optional[list[float]]:
    if not text or not text.strip():
        return None

    try:
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
    except Exception:
        logger.warning("Google embeddings package unavailable; skipping semantic resolution.")
        return None

    keys = [key for key in getattr(config, "gemini_api_keys", []) if key]
    model = getattr(config, "embedding_model", None)
    if not keys or not model:
        return None

    try:
        try:
            embeddings = GoogleGenerativeAIEmbeddings(
                model=model,
                google_api_key=keys[0],
                output_dimensionality=EXPECTED_EMBEDDING_DIMENSIONS,
            )
        except TypeError:
            embeddings = GoogleGenerativeAIEmbeddings(model=model, google_api_key=keys[0])

        if hasattr(embeddings, "aembed_query"):
            vector = await embeddings.aembed_query(text)
        else:
            vector = await asyncio.to_thread(embeddings.embed_query, text)

        if len(vector) != EXPECTED_EMBEDDING_DIMENSIONS:
            logger.warning(
                "Embedding dimension mismatch: model %s returned %s dimensions, expected %s.",
                model,
                len(vector),
                EXPECTED_EMBEDDING_DIMENSIONS,
            )
            return None
        return [float(value) for value in vector]
    except Exception:
        logger.warning("Embedding request failed safely; semantic resolution skipped.")
        return None

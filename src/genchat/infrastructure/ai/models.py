# src/genchat/infrastructure/ai/models.py

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from genchat.config import Settings


def create_generative_model(settings: Settings) -> ChatOpenAI:
    """Создаёт клиент генеративной/Vision модели через corporate vLLM endpoint."""
    return ChatOpenAI(
        base_url=settings.llm_generative_url,
        api_key=settings.llm_api_key,
        model=settings.llm_generative_model,
        temperature=settings.llm_temperature,
        max_tokens=8192,
        timeout=180.0,
        streaming=True,
    )


def create_embedding_model(settings: Settings) -> OpenAIEmbeddings:
    """Создаёт клиент модели эмбеддингов (Qwen3-Embedding-8B) через vLLM."""
    return OpenAIEmbeddings(
        base_url=settings.llm_embedding_url,
        api_key=settings.llm_embedding_api_key,
        model=settings.llm_embedding_model,
        timeout=120.0,
        check_embedding_ctx_length=False,
    )

from functools import lru_cache
from langchain_groq import ChatGroq
from app.config import Config, get_config

@lru_cache(maxsize=8)
def _build_llm(api_key: str, model: str, temperature: float,
              timeout: float, max_retries: int) -> ChatGroq:

    return ChatGroq(
        model=model,
        temperature=temperature,
        api_key=api_key,
        timeout=timeout,
        max_retries=max_retries,
    )


def get_llm(model: str | None = None, temperature: float = 0.0) -> ChatGroq:

    api_key = get_config("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY is not configured.")

    resolved_model = model or get_config("GROQ_MODEL", Config.GROQ_MODEL)
    timeout = float(get_config("LLM_TIMEOUT_SECONDS", Config.LLM_TIMEOUT_SECONDS))
    max_retries = int(get_config("LLM_MAX_RETRIES", Config.LLM_MAX_RETRIES))

    return _build_llm(
        api_key=api_key,
        model=resolved_model,
        temperature=temperature,
        timeout=timeout,
        max_retries=max_retries,
    )
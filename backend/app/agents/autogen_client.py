import os
from dotenv import load_dotenv
from autogen_ext.models.openai import OpenAIChatCompletionClient

load_dotenv()


def model_supports_function_calling() -> bool:
    value = (
        os.getenv("MODEL_FUNCTION_CALLING")
        or os.getenv("OPENAI_FUNCTION_CALLING")
        or os.getenv("AZURE_OPENAI_FUNCTION_CALLING")
        or os.getenv("GROQ_FUNCTION_CALLING")
        or "false"
    )
    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_model_client() -> OpenAIChatCompletionClient:
    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    azure_deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT") or os.getenv("AZURE_OPENAI_MODEL")
    azure_api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")

    api_key = (
        os.getenv("MODEL_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or os.getenv("AZURE_OPENAI_API_KEY")
        or os.getenv("GROQ_API_KEY")
    )
    model = (
        os.getenv("MODEL_NAME")
        or os.getenv("OPENAI_MODEL")
        or os.getenv("AZURE_OPENAI_MODEL")
        or os.getenv("GROQ_MODEL")
        or "gpt-4o-mini"
    )
    base_url = (
        os.getenv("MODEL_BASE_URL")
        or os.getenv("OPENAI_BASE_URL")
        or os.getenv("AZURE_OPENAI_BASE_URL")
        or os.getenv("GROQ_BASE_URL")
    )

    # Allow Azure OpenAI configuration through endpoint + deployment env vars so
    # switching providers later only requires .env changes.
    if not base_url and azure_endpoint and azure_deployment:
        base_url = (
            f"{azure_endpoint.rstrip('/')}/openai/deployments/"
            f"{azure_deployment}?api-version={azure_api_version}"
        )

    if not base_url:
        base_url = "https://api.openai.com/v1"

    if not api_key:
        raise ValueError(
            "Set MODEL_API_KEY, OPENAI_API_KEY, AZURE_OPENAI_API_KEY, or GROQ_API_KEY in .env"
        )

    model_info = {
        "vision": False,
        "function_calling": model_supports_function_calling(),
        "json_output": False,
        "family": "unknown",
        "structured_output": False,
    }

    return OpenAIChatCompletionClient(
        model=model,
        api_key=api_key,
        base_url=base_url,
        model_info=model_info,
        temperature=0.2,
    )

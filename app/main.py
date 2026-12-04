import urllib.error

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from integration.ollama_client import MODEL_NAME, request_json


app = FastAPI(title="TelecomOps AI Agent")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    model: str
    response: str


def generate_response(message: str) -> str:
    if not message.strip():
        raise ValueError("Message must not be blank")

    prompt = (
        "You are TelecomOps AI, a helpful telecom operations assistant. "
        "Answer the user's message clearly. Do not claim to have performed "
        "actions or accessed operational data unless it is provided.\n\n"
        f"User: {message.strip()}\n"
        "Assistant:"
    )

    result = request_json(
        "/api/generate",
        payload={
            "model": MODEL_NAME,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "options": {
                "temperature": 0.2,
                "num_predict": 256,
            },
        },
        timeout=120,
    )

    response = result.get("response")

    if not isinstance(response, str) or not response.strip():
        raise RuntimeError("Ollama returned an empty response")

    return response.strip()


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    if not request.message.strip():
        raise HTTPException(
            status_code=422,
            detail="Message must not be blank",
        )

    try:
        response = generate_response(request.message)
    except (
        urllib.error.URLError,
        TimeoutError,
        ValueError,
        RuntimeError,
    ) as error:
        raise HTTPException(
            status_code=502,
            detail=f"Ollama request failed: {error}",
        ) from error

    return ChatResponse(
        model=MODEL_NAME,
        response=response,
    )

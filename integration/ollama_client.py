
import json
import os
import sys
import urllib.error
import urllib.request


MODEL_NAME = "Qwen3:1.7B"

OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL",
    "http://127.0.0.1:11434"
).rstrip("/")


def request_json(path, payload=None, timeout=15):
    """Send an HTTP request to Ollama and return JSON."""

    url = f"{OLLAMA_BASE_URL}{path}"

    if payload is None:
        request = urllib.request.Request(
            url,
            method="GET",
        )
    else:
        body = json.dumps(payload).encode("utf-8")

        request = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
            },
            method="POST",
        )

    with urllib.request.urlopen(
        request,
        timeout=timeout,
    ) as response:
        return json.load(response)


def check_model():
    """Verify that the required model is available."""

    result = request_json("/api/tags")

    names = [
        model["name"]
        for model in result.get("models", [])
    ]

    print("Models available:", names)

    if MODEL_NAME not in names:
        raise RuntimeError(
            f"Required model not found: {MODEL_NAME}"
        )

    print("Model verification: PASSED")


def test_inference():
    """Request a short, read-only telecom diagnosis."""

    payload = {
        "model": MODEL_NAME,
        "prompt": (
            "You are a telecom NOC assistant. "
            "A simulated cell site reports POWER_FAILURE "
            "and is OFFLINE. "
            "Give two safe diagnostic checks. "
            "Do not claim to have executed any action."
        ),
        "stream": False,
        "think": False,
        "options": {
            "num_predict": 120,
            "temperature": 0
        },
    }

    result = request_json(
        "/api/generate",
        payload=payload,
        timeout=120,
    )

    answer = result.get("response", "").strip()

    if not answer:
        raise RuntimeError(
            "Ollama returned no final response text"
        )

    print("\n=== OLLAMA TELECOM ANALYSIS ===")
    print(answer)


def main():
    try:
        print("Ollama endpoint:", OLLAMA_BASE_URL)

        check_model()
        test_inference()

        print("\nOllama connectivity and inference: PASSED")

    except (
        urllib.error.URLError,
        TimeoutError,
        ValueError,
        RuntimeError,
    ) as error:
        print(
            f"Ollama test failed: {error}",
            file=sys.stderr,
        )
        raise SystemExit(1)


if __name__ == "__main__":
    main()

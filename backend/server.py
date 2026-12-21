import json
import os
import socket
from http import HTTPStatus
from pathlib import Path
from socketserver import ThreadingMixIn
from typing import Callable, Protocol, runtime_checkable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from wsgiref.simple_server import WSGIServer, make_server


ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
MAX_BODY_BYTES = 64_000
MAX_MESSAGES = 12
MAX_MESSAGE_LENGTH = 4_000
MAX_TOTAL_MESSAGE_LENGTH = 16_000
SYSTEM_INSTRUCTION = (
    "You are a supportive career guidance assistant. Give practical, clear, "
    "non-judgmental suggestions. Ask a brief clarifying question when needed. "
    "Do not guarantee employment, salary, or outcomes; encourage users to "
    "verify important decisions with qualified people and reliable sources."
)
STATIC_FILES = {
    "/": (FRONTEND / "index.html", "text/html; charset=utf-8"),
    "/app.js": (FRONTEND / "app.js", "text/javascript; charset=utf-8"),
    "/styles.css": (FRONTEND / "styles.css", "text/css; charset=utf-8"),
}
StartResponse = Callable[[str, list[tuple[str, str]]], object]


@runtime_checkable
class RequestInput(Protocol):
    def read(self, size: int = -1) -> bytes: ...


class ChatError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        name, separator, value = line.partition("=")
        name = name.strip()
        if not separator or not name.isidentifier():
            raise ValueError(f"Invalid environment entry on line {line_number}.")

        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(name, value)


def validate_messages(payload: object) -> list[dict[str, object]]:
    if not isinstance(payload, dict):
        raise ChatError(400, "The request body must be a JSON object.")

    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ChatError(400, "Add a message before sending.")
    if len(messages) > MAX_MESSAGES:
        raise ChatError(400, "The conversation is too long. Start a new chat.")

    contents: list[dict[str, object]] = []
    total_length = 0
    for message in messages:
        if not isinstance(message, dict):
            raise ChatError(400, "Each conversation message must be an object.")

        role = message.get("role")
        text = message.get("text")
        if role not in ("user", "assistant") or not isinstance(text, str):
            raise ChatError(400, "Conversation messages have an invalid format.")

        text = text.strip()
        if not text:
            raise ChatError(400, "Messages cannot be empty.")
        if len(text) > MAX_MESSAGE_LENGTH:
            raise ChatError(400, "A message is too long.")

        total_length += len(text)
        if total_length > MAX_TOTAL_MESSAGE_LENGTH:
            raise ChatError(400, "The conversation is too long. Start a new chat.")

        contents.append(
            {
                "role": "model" if role == "assistant" else "user",
                "parts": [{"text": text}],
            }
        )

    if messages[-1].get("role") != "user":
        raise ChatError(400, "Send a new message to continue the conversation.")

    return contents


def get_gemini_reply(contents: list[dict[str, object]]) -> str:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ChatError(
            503,
            "Set GEMINI_API_KEY in backend/.env, then restart the server.",
        )

    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    endpoint = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{quote(model, safe='')}:generateContent?{urlencode({'key': api_key})}"
    )
    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 800},
    }
    request = Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=30) as response:
            response_body = response.read(1_000_000)
    except HTTPError as error:
        if error.code == 429:
            raise ChatError(
                429, "Gemini is rate-limiting requests. Please wait and try again."
            ) from None
        raise ChatError(
            502,
            f"Gemini returned HTTP {error.code}. Check your API key, model, and quota.",
        ) from None
    except (TimeoutError, socket.timeout):
        raise ChatError(504, "Gemini took too long to respond. Please try again.") from None
    except URLError:
        raise ChatError(
            502, "Could not reach Gemini. Check your internet connection and try again."
        ) from None

    try:
        result = json.loads(response_body)
        parts = result["candidates"][0]["content"]["parts"]
        reply = "\n".join(
            part["text"]
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ).strip()
    except (json.JSONDecodeError, KeyError, IndexError, TypeError, UnicodeDecodeError):
        raise ChatError(502, "Gemini returned an unreadable response.") from None

    if not reply:
        raise ChatError(
            502, "Gemini did not return a response. Please rephrase and try again."
        )
    return reply


def json_response(
    start_response: StartResponse, status: int, payload: dict[str, str]
) -> list[bytes]:
    body = json.dumps(payload).encode("utf-8")
    headers = [
        ("Content-Type", "application/json; charset=utf-8"),
        ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
    ]
    start_response(f"{status} {HTTPStatus(status).phrase}", headers)
    return [body]


def application(
    environ: dict[str, object], start_response: StartResponse
) -> list[bytes]:
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "/")

    if method == "GET":
        static_file = STATIC_FILES.get(str(path))
        if static_file is None:
            return json_response(start_response, 404, {"error": "Not found."})
        file_path, content_type = static_file
        body = file_path.read_bytes()
        headers = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            ("X-Content-Type-Options", "nosniff"),
            ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'"),
            ("Referrer-Policy", "no-referrer"),
        ]
        start_response("200 OK", headers)
        return [body]

    if method != "POST" or path != "/api/chat":
        return json_response(start_response, 404, {"error": "Not found."})

    try:
        content_length_value = environ.get("CONTENT_LENGTH", "0")
        if not isinstance(content_length_value, str):
            raise ValueError
        content_length = int(content_length_value)
    except (TypeError, ValueError):
        return json_response(start_response, 400, {"error": "Invalid request size."})

    if content_length <= 0:
        return json_response(start_response, 400, {"error": "Request body is empty."})
    if content_length > MAX_BODY_BYTES:
        return json_response(start_response, 413, {"error": "Request body is too large."})

    request_stream = environ.get("wsgi.input")
    if not isinstance(request_stream, RequestInput):
        return json_response(start_response, 400, {"error": "Invalid request body."})

    try:
        request_body = request_stream.read(content_length).decode("utf-8")
        payload = json.loads(request_body)
        contents = validate_messages(payload)
        reply = get_gemini_reply(contents)
    except UnicodeDecodeError:
        return json_response(start_response, 400, {"error": "Request must use UTF-8."})
    except json.JSONDecodeError:
        return json_response(start_response, 400, {"error": "Request body must be valid JSON."})
    except ChatError as error:
        return json_response(start_response, error.status, {"error": error.message})

    return json_response(start_response, 200, {"reply": reply})


def main() -> None:
    load_env_file(Path(__file__).with_name(".env"))

    host = os.environ.get("HOST", "127.0.0.1")
    try:
        port = int(os.environ.get("PORT", "8000"))
    except ValueError as error:
        raise SystemExit("PORT must be a number between 1 and 65535.") from error
    if not 1 <= port <= 65535:
        raise SystemExit("PORT must be a number between 1 and 65535.")

    with make_server(
        host, port, application, server_class=ThreadedWSGIServer
    ) as server:
        print(f"Career Guidance Chatbot running at http://{host}:{port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")


if __name__ == "__main__":
    main()

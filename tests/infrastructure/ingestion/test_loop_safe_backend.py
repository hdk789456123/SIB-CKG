"""A real localhost keep-alive connection must not outlive its asyncio loop."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from backend.infrastructure.ai.model_usage import capture_model_usage
from backend.infrastructure.ingestion.llm_extraction.client import OpenAICompatibleBackend
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.tools.graph_tool import run_sync


def test_text2cypher_client_lifecycle_across_successive_and_nested_event_loops():
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        calls = 0

        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            type(self).calls += 1
            body = json.dumps(
                {
                    "id": "fixture",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "fixture",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": '{"cypher":null}'},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5},
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        backend = OpenAICompatibleBackend(
            ExtractionSettings(
                _env_file=None,
                api_key="fixture",
                base_url=f"http://127.0.0.1:{server.server_port}/v1",
                model="fixture",
                request_timeout_s=3,
            ),
            usage_component="text2cypher",
            request_scoped_client=True,
        )

        async def nested_call():
            return run_sync(backend.complete([{"role": "user", "content": "fixture"}]))

        with capture_model_usage() as ledger:
            for i in range(6):
                result = (
                    run_sync(backend.complete([{"role": "user", "content": "fixture"}]))
                    if i % 2 == 0
                    else asyncio.run(nested_call())
                )
                assert result[0] == '{"cypher":null}'
        assert Handler.calls == 6
        assert ledger.summary()["invocations"] == 6
        assert ledger.summary()["failed_or_pending"] == 0
        assert ledger.summary()["total_tokens"] == 30
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

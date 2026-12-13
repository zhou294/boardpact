"""Offline test for the optional OpenAI-compatible model client."""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from boardpact.model import chat


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        response = {
            "choices": [
                {
                    "message": {
                        "content": "1. 先修复 PIN_RESERVED；2. 再修复 I2C 地址；"
                        f"收到模型 {body.get('model')} 的请求"
                    }
                }
            ]
        }
        data = json.dumps(response, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        return


class ModelTests(unittest.TestCase):
    def test_openai_compatible_chat(self):
        server = HTTPServer(("127.0.0.1", 0), _Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            answer = chat(
                prompt="test",
                base_url=f"http://127.0.0.1:{server.server_port}/v1",
                api_key="test-key",
                model="test-model",
            )
        finally:
            server.shutdown()
            thread.join(timeout=2)
        self.assertIn("PIN_RESERVED", answer)
        self.assertIn("test-model", answer)


if __name__ == "__main__":
    unittest.main()

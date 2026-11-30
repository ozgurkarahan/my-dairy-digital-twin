"""Small standard-library MCP stdio client; no SDK, model, HTTP or agent."""

import json
from pathlib import Path
import queue
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

ROOT = _support.ROOT
# Where the server's stderr logs go; the caller sets it to its group's output folder.
LOGS = _support.OUT_ROOT / "mcp-client"


class Client:
    def __init__(self, command=None, log="server-stderr.log"):
        LOGS.mkdir(parents=True, exist_ok=True)
        self.stderr = (LOGS / log).open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            command or [sys.executable, "-B", str(_support.MCP_SCRIPT)],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr,
            text=True, encoding="utf-8", bufsize=1)
        self.messages = queue.Queue()
        self.counter = 0
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        self.initialized = self.request("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "stage6-stdlib", "version": "1"},
        })
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _read(self):
        for line in self.process.stdout:
            try:
                self.messages.put(json.loads(line))
            except json.JSONDecodeError as exc:
                self.messages.put(exc)
        self.messages.put(EOFError("MCP stdout closed; inspect server-stderr.log."))

    def send(self, message):
        self.process.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
        self.process.stdin.flush()

    def request(self, method, params=None):
        self.counter += 1
        request_id = self.counter
        self.send({"jsonrpc": "2.0", "id": request_id, "method": method,
                   "params": params or {}})
        while True:
            message = self.messages.get(timeout=120)
            if isinstance(message, Exception):
                raise message
            if message.get("id") != request_id:
                continue
            if "error" in message:
                raise RuntimeError(message["error"])
            return message["result"]

    def call(self, name, **arguments):
        result = self.request("tools/call", {"name": name, "arguments": arguments})
        payload = result["structuredContent"]
        assert payload == json.loads(result["content"][0]["text"])
        return result.get("isError", False), payload

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=10)
            raise AssertionError("MCP server did not stop on stdin EOF.")
        finally:
            self.process.stdout.close()
            self.stderr.close()
            self.reader.join(timeout=5)
        assert self.process.returncode == 0, self.process.returncode


if __name__ == "__main__":
    client = Client()
    try:
        tools = client.request("tools/list")["tools"]
        print("Initialized:", client.initialized["serverInfo"])
        print("Reading tools:", len(tools))
        error, answer = client.call("twin_alarms", db="A", as_of="2026-11-03T15:35")
        assert not error
        print("A alarms:", sum(r["classification"] == "alarm" for r in answer["data"]))
        error, answer = client.call(
            "twin_select", db="A", as_of="2026-11-03T15:35",
            sql="SELECT lot_id FROM trk_lots ORDER BY lot_id", limit=2)
        assert not error and answer["mark"] == "not checked"
        print("Exploration:", json.dumps(answer, sort_keys=True))
    finally:
        client.close()
    print("PASS stdio initialize, tools/list, tools/call, EOF shutdown")

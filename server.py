from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import requests

PORT = 5566
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")    

MT5_DIR = "C:/Users/Administrator/AppData/Roaming/MetaQuotes/Terminal/EA9866A9B8C9474FBA22450D91DF2763/MQL5/Files"
CONTROL_FILE = MT5_DIR + "/control.json"
STATUS_FILE = MT5_DIR + "/status.json"
ACCOUNT_FILE = MT5_DIR + "/account.json"
POSITIONS_FILE = MT5_DIR + "/positions.json"
ORDERS_FILE = MT5_DIR + "/orders.json"


def read_json_file(path):
    if not os.path.exists(path):
        return None

    # try utf-8 first
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        pass

    # try utf-16 next
    try:
        with open(path, "r", encoding="utf-16") as f:
            return json.load(f)
    except Exception as e:
        return {
            "error": "failed_to_read_file",
            "path": path,
            "details": str(e)
        }

def write_control(payload):
    os.makedirs(MT5_DIR, exist_ok=True)
    with open(CONTROL_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f)


def get_ai_decision(account, positions):
    try:
        url = "https://api.openai.com/v1/chat/completions"

        headers = {
            "Authorization": f"Bearer {OPENAI_API_KEY}",
            "Content-Type": "application/json"
        }

        prompt = f"""
You are an autonomous multi-market trading AI.

Your job is to decide the next best action from live account data and current open positions.

Trading behavior rules:
- Do not use a fixed symbol
- Do not use a fixed lot size
- You may choose from multiple symbols and opportunities
- Focus on short, high-quality opportunities
- If a trade is losing and conditions are weak, prefer closing quickly
- Do not hold losing trades for long
- Only hold longer when conviction is very strong
- If account is small, start with very small lot sizes like 0.001 or 0.01
- Increase lot size only if account balance, margin, and trade quality justify it
- Avoid opening too many trades at once
- Avoid overexposure on one symbol
- Prefer capital protection first
- Return only one best next action for now
- Return ONLY valid JSON, no explanation text

Symbols you may choose from if available:
BTCUSDm, XAUUSDm, EURUSDm, GBPUSDm, NAS100m

Account:
{json.dumps(account)}

Open Positions:
{json.dumps(positions)}

Return ONLY one JSON object in one of these formats:
{{"action":"buy","symbol":"BTCUSDm","lot":0.01}}
{{"action":"sell","symbol":"XAUUSDm","lot":0.01}}
{{"action":"close","symbol":"BTCUSDm"}}
{{"action":"hold"}}
"""

        body = {
            "model": "gpt-4.1",
            "messages": [
                {"role": "user", "content": prompt}
            ]
        }

        res = requests.post(url, headers=headers, json=body, timeout=30)
        data = res.json()

        print("OPENAI RESPONSE:", data)

        if "choices" not in data:
            return {"error": data}

        content = data["choices"][0]["message"]["content"].strip()

        try:
            return json.loads(content)
        except Exception as e:
            return {
                "error": "invalid_json_from_ai",
                "raw": content,
                "details": str(e)
            }

    except Exception as e:
        return {"error": str(e)}


class Handler(BaseHTTPRequestHandler):
    def _set_headers(self, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_OPTIONS(self):
        self._set_headers(200)

    def do_GET(self):
        if self.path == "/ping":
            self._set_headers()
            self.wfile.write(json.dumps({"status": "alive"}).encode())

        elif self.path == "/state":
            data = read_json_file(STATUS_FILE)
            self._set_headers()
            self.wfile.write(json.dumps(data or {}).encode())

        elif self.path == "/account":
            data = read_json_file(ACCOUNT_FILE)
            self._set_headers()
            self.wfile.write(json.dumps(data or {}).encode())

        elif self.path == "/positions":
            data = read_json_file(POSITIONS_FILE)
            self._set_headers()
            self.wfile.write(json.dumps(data or {}).encode())

        elif self.path == "/orders":
            data = read_json_file(ORDERS_FILE)
            self._set_headers()
            self.wfile.write(json.dumps(data or {}).encode())

        elif self.path == "/pause-all":
            write_control({"action": "pause_all"})
            self._set_headers()
            self.wfile.write(json.dumps({
                "status": "sent",
                "command": "pause_all"
            }).encode())

        elif self.path == "/run-all":
            write_control({"action": "resume"})
            self._set_headers()
            self.wfile.write(json.dumps({
                "status": "sent",
                "command": "resume"
            }).encode())

        elif self.path == "/stop-all":
            write_control({"action": "stop_all"})
            self._set_headers()
            self.wfile.write(json.dumps({
                "status": "sent",
                "command": "stop_all"
            }).encode())

        elif self.path == "/emergency-stop":
            write_control({"action": "stop_all", "emergency": True})
            self._set_headers()
            self.wfile.write(json.dumps({
                "status": "sent",
                "command": "emergency_stop"
            }).encode())

        elif self.path == "/ai/decision":
            account = read_json_file(ACCOUNT_FILE)
            positions = read_json_file(POSITIONS_FILE)
            decision = get_ai_decision(account, positions)
            self._set_headers()
            self.wfile.write(json.dumps(decision).encode())

        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({
                "error": "not found",
                "path": self.path
            }).encode())

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else ""

        try:
            payload = json.loads(body) if body else {}
        except Exception:
            self._set_headers(400)
            self.wfile.write(json.dumps({
                "error": "invalid json"
            }).encode())
            return

        if self.path == "/trade":
            action = payload.get("action")

            if action not in ["buy", "sell", "pause_all", "resume", "stop_all", "close", "hold"]:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "error": "invalid action"
                }).encode())
                return

            write_control(payload)
            self._set_headers()
            self.wfile.write(json.dumps({
                "status": "sent",
                "payload": payload
            }).encode())

        elif self.path == "/pause-all":
            write_control({"action": "pause_all"})
            self._set_headers()
            self.wfile.write(json.dumps({
                "status": "sent",
                "command": "pause_all"
            }).encode())

        elif self.path == "/run-all":
            write_control({"action": "resume"})
            self._set_headers()
            self.wfile.write(json.dumps({
                "status": "sent",
                "command": "resume"
            }).encode())

        elif self.path == "/stop-all":
            write_control({"action": "stop_all"})
            self._set_headers()
            self.wfile.write(json.dumps({
                "status": "sent",
                "command": "stop_all"
            }).encode())

        elif self.path == "/emergency-stop":
            write_control({"action": "stop_all", "emergency": True})
            self._set_headers()
            self.wfile.write(json.dumps({
                "status": "sent",
                "command": "emergency_stop"
            }).encode())

        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({
                "error": "not found",
                "path": self.path
            }).encode())


def run():
    server = HTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Server running on port {PORT}")
    print(f"Control file: {CONTROL_FILE}")
    server.serve_forever()


if __name__ == "__main__":
    run()
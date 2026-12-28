#!/usr/bin/python3
"""Throwaway: run JavaScript in the browser's page. Usage: devtools.py <address> <javascript>"""
import base64, json, os, socket, struct, sys
NAME = "\0chrome_devtools_remote"
def connect():
    s = socket.socket(socket.AF_UNIX); s.settimeout(20); s.connect(NAME); return s
def pages():
    s = connect(); s.sendall(b"GET /json/list HTTP/1.1\r\nHost: localhost\r\n\r\n"); data = b""
    while b"\r\n\r\n" not in data: data += s.recv(65536)
    head, body = data.split(b"\r\n\r\n", 1)
    size = int(next(l.split(b":")[1] for l in head.split(b"\r\n") if l.lower().startswith(b"content-length")))
    while len(body) < size: body += s.recv(65536)
    return json.loads(body)
class Page:
    def __init__(self, path):
        self.s = connect(); self.n = 0
        self.s.sendall(f"GET {path} HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        head = b""
        while not head.endswith(b"\r\n\r\n"): head += self.s.recv(1)
    def read(self, n):
        data = b""
        while len(data) < n:
            part = self.s.recv(n - len(data))
            if not part: raise EOFError
            data += part
        return data
    def call(self, method, **params):
        self.n += 1; data = json.dumps({"id": self.n, "method": method, "params": params}).encode()
        size = bytes((0x80 | len(data),)) if len(data) < 126 else b"\xfe" + struct.pack(">H", len(data))
        self.s.sendall(b"\x81" + size + bytes(4) + data)
        while True:
            message = b""
            while True:
                a, b = self.read(2); b &= 127
                if b == 126: b, = struct.unpack(">H", self.read(2))
                elif b == 127: b, = struct.unpack(">Q", self.read(8))
                message += self.read(b)
                if a & 0x80: break
            if a & 15 == 1 and (m := json.loads(message)).get("id") == self.n: return m
found = [p for p in pages() if p.get("type") == "page"]
print([(p["url"], p["title"]) for p in found])
page = next((p for p in found if sys.argv[1] in p["url"]), None)
if not page: sys.exit("no such page")
answer = Page("/devtools/page/" + page["id"]).call("Runtime.evaluate", expression=sys.argv[2], userGesture=True, returnByValue=True)
print(json.dumps(answer.get("result", answer))[:3000])

"""A stand-in for Telegram, both ends, for the two-way tests.

`FakeTelegram` is a small HTTP server that answers the Bot API's `sendMessage` the way Telegram
does (a message id per message) and keeps what it was sent. `Phone` plays the person's phone: it
builds the updates the bot would receive (a plain message, a reply to a message, a tap on a
button) and collects what the bot writes back.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

TOKEN = "123456789:" + "T" * 35          # the shape of a bot token, and not one
CHAT = "777000"
OWNER = 42                                  # the one allowlisted user in these tests


class FakeTelegram:
    def __init__(self):
        self.messages: list[dict] = []
        self.fail_with: int | None = None
        self._next_id = 1000
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # noqa: D401 - quiet
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                method = self.path.rsplit("/", 1)[-1]
                if outer.fail_with:
                    body = json.dumps({"ok": False, "description": "Bad Request: test failure"}).encode()
                    self.send_response(outer.fail_with)
                elif f"/bot{TOKEN}/" not in self.path:
                    body = json.dumps({"ok": False, "description": "Unauthorized"}).encode()
                    self.send_response(401)
                else:
                    outer._next_id += 1
                    payload["message_id"] = outer._next_id
                    payload["method"] = method
                    outer.messages.append(payload)
                    body = json.dumps({"ok": True, "result": {"message_id": outer._next_id,
                                                              "chat": {"id": int(CHAT)}}}).encode()
                    self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    @property
    def last(self) -> dict:
        return self.messages[-1]

    def texts(self) -> list[str]:
        return [m["text"] for m in self.messages]


class Phone:
    """The person's side of the chat."""

    def __init__(self, user_id: int = OWNER, username: str | None = "owner", chat_id: int = int(CHAT)):
        self.user = SimpleNamespace(id=user_id, username=username)
        self.chat_id = chat_id
        self.replies: list[str] = []
        self.reply_kwargs: list[dict] = []
        self.button_toasts: list[str] = []
        self._next = 5000

    async def _reply_text(self, text, **kw):
        self._next += 1
        self.replies.append(text)
        self.reply_kwargs.append(kw)
        return SimpleNamespace(message_id=self._next)

    def message(self, text: str, reply_to: int | None = None):
        """An update for a typed message (or a command), optionally as a reply to a message id."""
        msg = SimpleNamespace(
            text=text, chat_id=self.chat_id, reply_text=self._reply_text,
            reply_to_message=None if reply_to is None else SimpleNamespace(message_id=reply_to),
        )
        return SimpleNamespace(message=msg, effective_user=self.user, callback_query=None,
                               effective_chat=SimpleNamespace(id=self.chat_id))

    def tap(self, data: str):
        """An update for a tap on an inline button carrying this callback data."""
        async def _answer(text="", **kw):
            self.button_toasts.append(text)

        async def _edit(**kw):
            return None

        message = SimpleNamespace(chat_id=self.chat_id, reply_text=self._reply_text)
        query = SimpleNamespace(data=data, answer=_answer, edit_message_reply_markup=_edit, message=message)
        return SimpleNamespace(message=None, effective_user=self.user, callback_query=query,
                               effective_chat=SimpleNamespace(id=self.chat_id))

    @property
    def last(self) -> str:
        return self.replies[-1]

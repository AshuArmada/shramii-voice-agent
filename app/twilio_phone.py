"""A real phone line through Twilio, with the same five methods as ScriptedPhone.

Twilio asks this program what to do next by sending web requests. Each request waits here until the agent has
something to say, and the reply tells Twilio what to speak and whether to wait for a key or for speech.
"""
import queue
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from twilio.twiml.voice_response import VoiceResponse

VOICE = "Polly.Aditi"  # speaks both Indian English and Hindi
ANSWER_WAIT = 75  # Twilio rings for up to 60 seconds; a trial account may not change that


class TwilioPhone:
    def __init__(self, client, to, from_, public_url, port=8080, patience=2.5):
        # Twilio trial accounts wait 5 seconds for an answer, so after `patience` seconds we ask it to hold.
        self.client, self.to, self.from_, self.public_url, self.patience = client, to, from_, public_url.rstrip("/"), patience
        self.token, self.live, self.pending = None, False, []
        self._server = ThreadingHTTPServer(("127.0.0.1", port), self._handler())
        self.port = self._server.server_port
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    # ---- the five methods the agents use ----
    def dial(self) -> bool:
        self.from_customer, self.to_customer = queue.Queue(), queue.Queue()
        self.token, self.pending = secrets.token_urlsafe(24), []  # a new secret address for every call
        self.client.calls.create(to=self.to, from_=self.from_, url=self._url("answer"),
                                 status_callback=self._url("ended"))
        self.live = self._wait_for_customer(ANSWER_WAIT)[0] == "answer"
        return self.live

    def say(self, text): self.pending.append(text)

    def press(self) -> str | None:
        return self._ask(input="dtmf", num_digits=1, timeout=8).get("Digits")

    def listen(self) -> str | None:
        return self._ask(input="speech", timeout=8, speech_timeout="2", language="multi",
                         speech_model="deepgram_nova-3").get("SpeechResult")

    def hang_up(self):
        if self.live:
            self.to_customer.put(self.speak(self.pending))  # nothing follows, so Twilio ends the call
            while self.live:
                self._wait_for_customer(45)

    # ---- how it works ----
    def speak(self, texts, **gather) -> str:
        response = VoiceResponse()
        inside = response.gather(action=self._url("input"), action_on_empty_result=True, **gather) if gather else response
        for text in texts:
            inside.say(text, voice=VOICE, language="hi-IN" if re.search("[\u0900-\u097f]", text) else "en-IN")
        return str(response)

    def _ask(self, **gather) -> dict:
        texts, self.pending = self.pending, []
        if not self.live:
            return {}
        self.to_customer.put(self.speak(texts, **gather))
        return self._wait_for_customer(90)[1]

    def _wait_for_customer(self, seconds):
        try:
            step, data = self.from_customer.get(timeout=seconds)
        except queue.Empty:
            step, data = "ended", {}
        if step == "ended":
            self.live = False
        return step, data

    def _url(self, step): return f"{self.public_url}/{self.token}/{step}"

    def _reply(self, step, data) -> str:
        if step != "hold":
            self.from_customer.put((step, data))
        if step == "ended":
            return ""
        try:
            return self.to_customer.get(timeout=self.patience)
        except queue.Empty:
            hold = VoiceResponse()
            hold.pause(length=1)
            hold.redirect(self._url("hold"))
            return str(hold)

    def _handler(phone):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                token, _, step = self.path.strip("/").partition("/")
                known = phone.token and secrets.compare_digest(token.encode(), phone.token.encode())
                if not known or step not in ("answer", "input", "hold", "ended"):
                    return self.send_error(404)
                body = self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 100_000)).decode()
                reply = phone._reply(step, {k: v[0] for k, v in parse_qs(body).items()}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/xml; charset=utf-8")
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

            def log_message(self, *args): pass  # the address holds the secret, so do not print it
        return Handler

    def close(self):
        self._server.shutdown()
        self._server.server_close()

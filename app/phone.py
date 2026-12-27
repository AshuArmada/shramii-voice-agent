"""The phone line. Swap in a Twilio or Exotel class with the same five methods to make real calls."""


class ScriptedPhone:
    """Plays a mock customer: whether they answer, which keys they press and what they say."""

    def __init__(self, script):
        self._answers, self._keys, self._replies = (iter(script[k]) for k in ("answers", "keys", "replies"))
        self.said = []

    def dial(self) -> bool: return next(self._answers, False)
    def say(self, text): self.said.append(text)
    def press(self) -> str | None: return next(self._keys, None)
    def listen(self) -> str | None: return next(self._replies, None)
    def hang_up(self): pass


class ConsolePhone:
    """You play the customer in the terminal."""

    def dial(self) -> bool: return input("  Phone rings. Answer? (y/n) ").strip().lower() == "y"
    def say(self, text): print(f"  Agent: {text}")
    def press(self) -> str | None: return input("  Key: ").strip() or None
    def listen(self) -> str | None: return input("  You: ").strip() or None
    def hang_up(self): print("  (call ends)")

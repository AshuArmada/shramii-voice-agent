"""Builds the parts from the settings in .env."""
import json
import os
import sys
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain_core.runnables import RunnableLambda

from app.faq import Faq, LocalEmbeddings
from app.storage import DatabaseStore, MemoryStore
from app.understanding import build_ai_reader, offline_reader

DATA = Path(__file__).parent.parent / "data"


def load(name): return json.loads((DATA / name).read_text(encoding="utf-8"))


def use_settings(env=os.environ):
    """A blank key means: work without that service."""
    if env.get("MODEL", "").startswith("google_genai:") and not env.get("GOOGLE_API_KEY"):
        env["MODEL"] = ""
    if not env.get("LANGSMITH_API_KEY"):
        env["LANGSMITH_TRACING"] = "false"


def choose_model(env=os.environ, offline=False, local=False):
    """Which model reads the replies: None means the offline word rules."""
    if offline:
        return None
    if local:
        return env.get("LOCAL_MODEL") or sys.exit("Set LOCAL_MODEL in .env, for example ollama:llama3.2:3b")
    return env.get("MODEL") or None


def make_model(name):
    # Gemini uses its own fixed settings; a local model is steadier at temperature 0.
    return init_chat_model(name, temperature=0) if name.startswith("ollama:") else init_chat_model(name)


TWILIO = ("TWILIO_ACCOUNT_SID", "TWILIO_API_KEY", "TWILIO_API_SECRET", "TWILIO_FROM", "MY_PHONE", "PUBLIC_URL")


def twilio_settings(env=os.environ) -> dict:
    missing = [name for name in TWILIO if not env.get(name)]
    if missing:
        sys.exit(f"Add these to .env first: {', '.join(missing)}")
    return {name: env[name] for name in TWILIO}


def build_twilio_phone():
    from twilio.rest import Client

    from app.twilio_phone import TwilioPhone
    s = twilio_settings()
    client = Client(s["TWILIO_API_KEY"], s["TWILIO_API_SECRET"], s["TWILIO_ACCOUNT_SID"])
    return TwilioPhone(client, to=s["MY_PHONE"], from_=s["TWILIO_FROM"], public_url=s["PUBLIC_URL"])


def build_understanding(offline=False, local=False, break_model=False):
    """Returns (reader, faq, label). break_model makes every read fail, to show the failure path in LangSmith."""
    name = choose_model(offline=offline, local=local)
    model = make_model(name) if name else None
    reader = build_ai_reader(model) if model else offline_reader
    if break_model:
        def fail(_): raise RuntimeError("Simulated model outage")
        reader = RunnableLambda(fail, name="broken_reader")
    return reader, Faq(load("faq.json"), LocalEmbeddings(), model), name or "offline word rules"


def build_store(use_databases):
    data = load("mock_data.json")
    if not use_databases:
        return MemoryStore(data)
    store = DatabaseStore(os.environ["POSTGRES_URL"], os.environ["MONGO_URL"])
    store.reset(data)
    return store

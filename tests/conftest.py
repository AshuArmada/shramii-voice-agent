import os
import json
from pathlib import Path

import pytest

os.environ["LANGSMITH_TRACING"] = "false"  # tests never send traces

from app.storage import MemoryStore

DATA = json.loads((Path(__file__).parent.parent / "data/mock_data.json").read_text(encoding="utf-8"))


@pytest.fixture
def data():
    return json.loads(json.dumps(DATA))


@pytest.fixture
def store(data):
    return MemoryStore(data)


@pytest.fixture(scope="session")
def faq():
    from app.faq import Faq, LocalEmbeddings
    return Faq(json.loads((Path(__file__).parent.parent / "data/faq.json").read_text(encoding="utf-8")), LocalEmbeddings())

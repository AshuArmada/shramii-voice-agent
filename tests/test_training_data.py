import json
import re
from pathlib import Path

from app.understanding import CustomerReply

ROWS = [json.loads(line) for line in (Path(__file__).parent.parent / "data/finetune.jsonl").read_text(encoding="utf-8").splitlines()]


def test_ten_examples_match_the_json_format():
    assert len(ROWS) == 10
    for row in ROWS:
        assert [m["role"] for m in row["messages"]] == ["system", "user", "assistant"]
        answer = json.loads(row["messages"][2]["content"])
        assert set(answer) == set(CustomerReply.model_fields)
        CustomerReply.model_validate(answer)


def test_examples_cover_hindi_and_english():
    hindi = [bool(re.search("[\u0900-\u097f]", r["messages"][1]["content"])) for r in ROWS]
    assert 3 <= sum(hindi) <= 7

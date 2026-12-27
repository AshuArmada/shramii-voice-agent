"""Checks the real AI model. Skipped until MODEL and its key are in .env.

To check the local model instead, set TEST_LOCAL=1 before running pytest.
"""
import os

import pytest
from dotenv import load_dotenv

load_dotenv()
LOCAL = os.getenv("TEST_LOCAL") == "1"
pytestmark = pytest.mark.skipif(not (LOCAL or (os.getenv("MODEL") and os.getenv("GOOGLE_API_KEY"))), reason="no AI model key in .env")


@pytest.fixture(scope="module")
def read():
    from app.setup import build_understanding
    reader = build_understanding(local=LOCAL)[0]
    return lambda text: reader.invoke({"asked": "What is the problem, a landmark and a time that suits you?", "reply": text})


def test_hindi_details(read):
    r = read("फ्रिज ठंडा नहीं कर रहा, शिव मंदिर के पास, 11 से 1 बजे ठीक है")
    assert r.intent == "details" and r.preferred_slots == ["11-13"] and r.appliance_problem and r.landmark


def test_vague_time_gives_both_afternoon_slots(read):
    assert read("Come sometime after lunch, maybe").preferred_slots == ["14-16", "16-18"]


def test_does_not_invent_details(read):
    r = read("hmm ok")
    assert r.appliance_problem is None and r.landmark is None and r.preferred_slots == []


def test_hinglish_question(read):
    r = read("repair ka kitna paisa lagega?")
    assert r.intent == "question" and r.question_in_english


def test_unusual_danger_words(read):
    assert read("plug ke paas se ajeeb si gandh aur chingari nikal rahi hai").urgent


def test_hindi_question_gets_a_hindi_answer():
    """Searched in English, answered in the customer's language, with the fact unchanged."""
    from app.setup import build_understanding
    faq = build_understanding(local=LOCAL)[1]
    a = faq.answer("Is there a warranty on the repair?", said="क्या रिपेयर पर वारंटी मिलती है?")
    assert "90" in a.text and any("\u0900" <= c <= "\u097f" for c in a.text)

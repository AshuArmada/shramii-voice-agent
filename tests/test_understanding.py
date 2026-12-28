"""The offline reader must turn Hindi and English replies into the same JSON shape as the AI model."""
import pytest

from app.understanding import is_danger, is_stop_request, read_offline


def test_reads_hindi_details():
    r = read_offline("फ्रिज ठंडा नहीं कर रहा, शिव मंदिर के पास, 11 बजे ठीक है")
    assert "ठंडा नहीं" in r.appliance_problem
    assert "शिव मंदिर" in r.landmark
    assert r.preferred_slots == ["11-13"]


def test_reads_english_details():
    r = read_offline("Come 4 to 6 pm. Washing machine is leaking, near City Mall")
    assert r.appliance_problem == "Washing machine is leaking"
    assert r.landmark == "near City Mall"
    assert r.preferred_slots == ["16-18"]


@pytest.mark.parametrize("text,slots", [
    ("9 to 11 is ok", ["09-11"]),
    ("Can you come 11 to 1?", ["11-13"]),
    ("2 to 4 is fine", ["14-16"]),
    ("shaam ko aana", ["16-18"]),
    ("Come sometime after lunch, maybe", ["14-16", "16-18"]),
    ("दोपहर के बाद आना", ["14-16", "16-18"]),
    ("near Sector 17 market", []),
])
def test_reads_slots(text, slots):
    assert read_offline(text).preferred_slots == slots


@pytest.mark.parametrize("text,intent", [
    ("Actually, I will not be home", "not_home"),
    ("मैं घर पर नहीं रहूंगा", "not_home"),
    ("How much will the repair cost?", "question"),
    ("Please cancel the visit", "cancel"),
    ("hmm ok", "unclear"),
])
def test_reads_intent(text, intent):
    assert read_offline(text).intent == intent


def test_asking_for_a_slot_is_not_a_faq_question():
    assert read_offline("Can you come 11 to 1? AC not cooling").intent == "details"


@pytest.mark.parametrize("text", ["There is a burning smell", "जलने की बदबू आ रही है", "machine se dhuan aa raha hai", "it gave me an electric shock", "plug se chingari nikal rahi hai"])
def test_danger_words_are_caught(text):
    assert is_danger(text)


def test_normal_problem_is_not_danger():
    assert not is_danger("fridge is not cooling")


@pytest.mark.parametrize("text", ["Do not call me again", "don't call me", "मुझे दोबारा फोन मत करना", "dobara call mat karna"])
def test_stop_requests_are_caught(text):
    assert is_stop_request(text)


def test_offline_reader_understands_times_spoken_as_words():
    assert read_offline("two to four is ok").preferred_slots == ["14-16"]
    assert read_offline("do se chaar baje").preferred_slots == ["14-16"]

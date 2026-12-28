"""A model can make things up. Code keeps only what the customer really said."""
from app.understanding import CustomerReply, check_reply


def test_invented_landmark_and_slot_are_dropped():
    r = check_reply("hmm ok", CustomerReply(intent="details", appliance_problem="broken", landmark="apartment", preferred_slots=["09-11"]))
    assert (r.appliance_problem, r.landmark, r.preferred_slots) == (None, None, [])
    assert r.intent == "unclear"


def test_real_details_are_kept():
    said = CustomerReply(intent="details", appliance_problem="Washing machine leaking", landmark="near City Mall", preferred_slots=["16-18"])
    assert check_reply("Come 4 to 6 pm. Washing machine is leaking, near City Mall", said) == said


def test_hindi_details_are_kept():
    said = CustomerReply(intent="details", appliance_problem="फ्रिज ठंडा नहीं कर रहा", landmark="शिव मंदिर के पास", preferred_slots=["11-13"])
    assert check_reply("फ्रिज ठंडा नहीं कर रहा, शिव मंदिर के पास, 11 बजे ठीक है", said) == said


def test_time_words_without_numbers_count_as_a_time():
    for text in ("sometime after lunch", "shaam ko aana", "दोपहर के बाद", "any time is fine"):
        assert check_reply(text, CustomerReply(intent="details", preferred_slots=["16-18"])).preferred_slots, text


def test_other_intents_are_not_changed():
    assert check_reply("I will be out", CustomerReply(intent="not_home", landmark="office")).intent == "not_home"


def slots(text, model_said):
    return check_reply(text, CustomerReply(intent="details", preferred_slots=model_said)).preferred_slots


def test_an_exact_time_from_the_customer_beats_the_model():
    assert slots("2 to 4 is ok", ["16-18"]) == ["14-16"]
    assert slots("2 se 4 baje", ["09-11", "14-16"]) == ["14-16"]
    assert slots("2 to 4 is fine. TV has no picture", []) == ["14-16"]
    assert slots("not 2 to 4, come 4 to 6", ["14-16"]) == ["16-18"]


def test_numbers_that_are_not_a_wanted_time_are_left_to_the_model():
    assert slots("not 2 to 4 please", ["16-18"]) == ["16-18"]
    assert slots("it broke 2 to 4 days ago", []) == []


def test_a_vague_time_is_never_narrowed_to_one_slot():
    assert slots("sometime after lunch", ["16-18"]) == ["14-16", "16-18"]
    assert slots("it stopped yesterday morning", []) == []


def test_times_spoken_as_words_count_like_digits():
    for text in ("two to four is ok", "Two pm to four pm", "do se chaar baje", "दो से चार बजे ठीक है", "2 to four"):
        assert slots(text, ["16-18"]) == ["14-16"], text
    assert slots("eleven to one", []) == ["11-13"]
    assert slots("not two to four, come four to six", ["14-16"]) == ["16-18"]


def test_a_single_spoken_time_keeps_the_models_slot():
    for text in ("three pm", "after five", "between four and six"):
        assert slots(text, ["16-18"]) == ["16-18"], text


def test_number_words_that_are_not_times_do_not_let_a_made_up_slot_in():
    for text in ("okay, one minute", "the old one", "please do it", "I have two TVs"):
        assert slots(text, ["09-11"]) == [], text

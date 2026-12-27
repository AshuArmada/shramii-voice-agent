"""The eight cases from the assignment, plus the edge cases around them."""
import pytest
from langchain_core.runnables import RunnableLambda

from app.graph import run_day
from app.phone import ScriptedPhone
from app.understanding import offline_reader


@pytest.fixture
def call(store, faq):
    """Call one customer with a scripted conversation and return the decision about them."""
    def _call(customer_id, keys=(), replies=(), answers=(True,), reader=offline_reader):
        phone = ScriptedPhone({"answers": list(answers), "keys": list(keys), "replies": list(replies)})
        visits = [v for v in store.visits() if v["customer_id"] == customer_id]
        run_day(store, {customer_id: phone}, reader, faq, visits)
        _call.phone = phone
        return next(d for d in store.decisions if d["customer_id"] == customer_id)
    return _call


def slot_of(store, customer_id):
    return next((r["slot"] for r in store.schedule() if r["customer_id"] == customer_id), None)


# Case 1
def test_wrong_key_repeats_the_menu_then_accepts_a_good_key(store, call):
    d = call("C02", keys=["7", "2"])
    assert d["action"] == "cancelled"
    assert [r["result"] for r in store.call_responses("C02")] == ["wrong_key", "cancel"]


def test_two_wrong_keys_go_to_a_human(store, call):
    assert call("C02", keys=["7", "7"])["action"] == "human"
    assert "colleague" in call.phone.said[-1]  # the customer is told what happens next
    assert slot_of(store, "C02") == "11-13"  # held until a person has spoken to the customer


# Case 2
def test_no_answer_is_saved_retried_and_sent_to_a_human(store, call):
    d = call("C03", answers=[False, False])
    assert d["action"] == "human"
    assert [r["result"] for r in store.call_responses("C03")] == ["no_answer", "no_answer"]


def test_answering_the_second_call_continues_normally(call):
    assert call("C10", answers=[False, True], keys=["2"])["action"] == "cancelled"


# Case 3
def test_not_home_after_confirming_moves_the_visit(store, call):
    d = call("C04", keys=["1"], replies=["Actually, I will not be home",
                                         "Come 4 to 6 pm. Washing machine is leaking, near City Mall"])
    assert d["action"] == "moved"
    assert slot_of(store, "C04") == "16-18"


def test_not_home_then_silence_frees_the_slot(store, call):
    assert call("C04", keys=["1"], replies=["Actually, I will not be home"])["action"] == "human"
    assert slot_of(store, "C04") is None


# Case 4
def test_vague_time_gets_exact_options(store, call):
    d = call("C05", keys=["3"], replies=["Come sometime after lunch, maybe", "2 to 4 is fine. TV has no picture, near Rose Garden"])
    assert "2 PM to 4 PM" in call.phone.said[-2] and "4 PM to 6 PM" in call.phone.said[-2]
    assert d["action"] == "moved" and slot_of(store, "C05") == "14-16"


def test_staying_vague_goes_to_a_human(call):
    assert call("C05", keys=["3"], replies=["Come sometime after lunch, maybe"] * 6)["action"] == "human"


# Case 5
def test_full_slot_offers_free_slots(store, call):
    d = call("C10", keys=["3"], replies=["Can you come 11 to 1? AC not cooling, near Sector 17 market", "2 to 4 is ok"])
    assert "full" in call.phone.said[-2]
    assert d["action"] == "moved" and slot_of(store, "C10") == "14-16"


# Case 6
def test_burning_smell_is_urgent_and_tells_customer_to_switch_off(store, call):
    d = call("C07", keys=["1"], replies=["There is a burning smell from the microwave"])
    assert d["action"] == "human" and d["urgent"]
    assert "switch" in call.phone.said[-1].lower()


def test_danger_is_caught_even_when_the_model_fails(call):
    def broken(_): raise RuntimeError("model is down")
    d = call("C07", keys=["1"], replies=["There is a burning smell"], reader=RunnableLambda(broken))
    assert d["urgent"]


# Case 7
def test_unknown_price_is_admitted_and_sent_to_a_human(call):
    d = call("C08", keys=["1"], replies=["How much will the repair cost?"])
    assert d["action"] == "human"
    assert "not known" in " ".join(call.phone.said)


def test_known_question_is_answered_and_the_call_goes_on(call):
    d = call("C08", keys=["1"], replies=["Is there any warranty?", "Fridge not cooling, near City Mall"])
    assert "90-day" in " ".join(call.phone.said)
    assert d["action"] == "confirmed"


# Case 8
def test_do_not_call_is_remembered_and_respected(store, call):
    d = call("C09", keys=["1"], replies=["Do not call me again"])
    assert d["action"] == "human" and store.is_do_not_call("C09")
    store.decisions.clear()
    call("C09", keys=["1"])
    assert call.phone.said == []  # the second time we never dial


# Other rules
def test_several_missing_details_read_as_one_clear_question(call):
    call("C04", keys=["1"], replies=["Actually, I will not be home"])
    assert call.phone.said[-1] == ("Tomorrow we have 9 AM to 11 AM, 2 PM to 4 PM or 4 PM to 6 PM. Please tell me which time suits "
                                   "you, what is wrong with the appliance and a landmark near your address.")


def test_hindi_reply_confirms_the_visit(store, call):
    d = call("C01", keys=["1"], replies=["फ्रिज ठंडा नहीं कर रहा, शिव मंदिर के पास, 11 बजे ठीक है"])
    assert d["action"] == "confirmed" and slot_of(store, "C01") == "11-13"
    assert store.transcripts[0]["extracted"][0]["landmark"] == "शिव मंदिर के पास"


def test_saying_yes_accepts_a_single_offer(store, call):
    store.reserve("W01", "16-18", "waitlist", "fills the last evening place")
    d = call("C05", keys=["3"], replies=["Come after lunch", "yes ok. TV has no picture, near Rose Garden"])
    assert d["action"] == "moved" and slot_of(store, "C05") == "14-16"


def test_model_failure_goes_to_a_human(call):
    def broken(_): raise RuntimeError("model is down")
    d = call("C01", keys=["1"], replies=["Fridge not cooling"], reader=RunnableLambda(broken))
    assert d["action"] == "human" and "could not read" in d["reason"]


def test_wanting_another_day_frees_the_slot(store, call):
    assert call("C04", keys=["3"], replies=["day after tomorrow please"])["action"] == "human"
    assert slot_of(store, "C04") is None


def test_full_day(store, faq, data):
    phones = {c: ScriptedPhone(s) for c, s in data["call_scripts"].items()}
    run_day(store, phones, offline_reader, faq)
    actions = {d["customer_id"]: d["action"] for d in store.decisions}
    assert actions == {"C01": "confirmed", "C02": "human", "C03": "human", "C04": "moved", "C05": "moved", "C06": "moved",
                       "C07": "human", "C08": "human", "C09": "human", "C10": "cancelled",
                       "W01": "waitlist", "W02": "not_placed", "W03": "waitlist", "W04": "waitlist"}
    assert all(d["reason"] and "\n" not in d["reason"] for d in store.decisions)
    places = [(r["technician_id"], r["slot"]) for r in store.schedule()]
    assert len(places) == len(set(places)) == 12


def test_ai_reader_translation_is_used_for_the_faq_search(call, faq):
    """The local search is weak on Hindi typed in English letters, so the AI model also gives the question in English."""
    from app.understanding import CustomerReply
    question = "paise kaise dene honge"
    assert not faq.answer(question).found  # the search alone cannot answer this

    def translate(x):
        if x["reply"] == question:
            return CustomerReply(intent="question", question_in_english="How can I pay?")
        return CustomerReply(intent="details", appliance_problem="thanda nahi karta", landmark="City Mall ke paas")
    d = call("C08", keys=["1"], replies=[question, "thanda nahi karta, City Mall ke paas"], reader=RunnableLambda(translate))
    assert "UPI" in " ".join(call.phone.said) and d["action"] == "confirmed"


def test_faq_gets_the_customers_own_words_so_it_can_answer_in_their_language(store):
    from app.faq import FaqAnswer
    from app.understanding import CustomerReply

    class RecordingFaq:
        def answer(self, question, said=None):
            self.got = (question, said)
            return FaqAnswer(False, "I do not have that information.", None, 0.0)
    faq = RecordingFaq()
    reader = RunnableLambda(lambda x: CustomerReply(intent="question", question_in_english="Is there a warranty?"))
    phone = ScriptedPhone({"answers": [True], "keys": ["1"], "replies": ["वारंटी है?"]})
    run_day(store, {"C08": phone}, reader, faq, [v for v in store.visits() if v["customer_id"] == "C08"])
    assert faq.got == ("Is there a warranty?", "वारंटी है?")


def test_a_slot_the_model_made_up_is_never_booked(store, call):
    from app.understanding import CustomerReply
    reader = RunnableLambda(lambda x: CustomerReply(intent="details", landmark="apartment", appliance_problem="broken", preferred_slots=["14-16"]))
    assert call("C04", keys=["1"], replies=["hmm ok"] * 6, reader=reader)["action"] == "human"
    assert slot_of(store, "C04") == "09-11"

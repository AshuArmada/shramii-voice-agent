"""Plays the part of Twilio with real local web requests. No call is made and nothing leaves this computer."""
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import pytest

from app.graph import run_day
from app.setup import twilio_settings
from app.twilio_phone import TwilioPhone
from app.understanding import offline_reader


class FakeTwilio:
    """Stands in for the Twilio client: 'calls' the customer, then sends the same web requests Twilio would."""

    def __init__(self, keys=(), speech=(), status="completed"):
        self.keys, self.speech, self.status = iter(keys), iter(speech), status
        self.calls, self.heard, self.created = self, [], []

    def create(self, **kw):
        self.created.append(kw)
        threading.Thread(target=self._talk, args=(kw,), daemon=True).start()

    def post(self, url, **data):
        url = url.replace("https://example.test", f"http://127.0.0.1:{self.port}")
        with urllib.request.urlopen(url, urllib.parse.urlencode(data).encode(), timeout=10) as r:
            return r.read().decode()

    def _talk(self, kw):
        if self.status == "completed":
            xml = self.post(kw["url"])
            while xml:
                root = ET.fromstring(xml)
                self.heard += [s.text for s in root.iter("Say")]
                gather, redirect = root.find("Gather"), root.find("Redirect")
                if gather is not None and gather.get("input") == "dtmf":
                    key = next(self.keys, "")
                    xml = self.post(gather.get("action"), **({"Digits": key} if key else {}))
                elif gather is not None:
                    text = next(self.speech, "")
                    xml = self.post(gather.get("action"), **({"SpeechResult": text} if text else {}))
                else:
                    xml = self.post(redirect.text) if redirect is not None else None
        self.post(kw["status_callback"], CallStatus=self.status)


@pytest.fixture
def make_phone():
    phones = []

    def make(twilio, **kw):
        phone = TwilioPhone(twilio, to="+910000000001", from_="+10000000002", public_url="https://example.test", port=0, **kw)
        twilio.port = phone.port
        phones.append(phone)
        return phone
    yield make
    for p in phones:
        p.close()


def call_c04(store, faq, phone, reader=offline_reader):
    visits = [v for v in store.visits() if v["customer_id"] == "C04"]
    return run_day(store, {"C04": phone}, reader, faq, visits)["outcomes"][0]


def test_a_whole_call_changes_the_visit(store, faq, make_phone):
    twilio = FakeTwilio(keys=["1"], speech=["Actually, I will not be home", "Come 4 to 6 pm. Washing machine is leaking, near City Mall"])
    outcome = call_c04(store, faq, make_phone(twilio))
    assert outcome["action"] == "moved"
    assert "Press 1 to confirm" in twilio.heard[0] and "4 PM to 6 PM" in twilio.heard[-1]
    assert twilio.created[0]["to"] == "+910000000001"


def test_no_answer_is_tried_twice_then_goes_to_a_human(store, faq, make_phone):
    twilio = FakeTwilio(status="no-answer")
    assert call_c04(store, faq, make_phone(twilio))["action"] == "human"
    assert len(twilio.created) == 2


def test_customer_who_says_nothing_goes_to_a_human(store, faq, make_phone):
    assert call_c04(store, faq, make_phone(FakeTwilio(keys=["1"])))["action"] == "human"


def test_a_slow_model_does_not_break_twilios_time_limit(make_phone):
    twilio = FakeTwilio(keys=["1"])
    phone = make_phone(twilio, patience=0.2)
    assert phone.dial()
    time.sleep(0.5)  # longer than Twilio may be kept waiting: it is asked to hold, then comes back
    phone.say("Hello")
    assert phone.press() == "1" and twilio.heard == ["Hello"]
    phone.hang_up()


def test_strangers_cannot_reach_the_call(make_phone):
    twilio = FakeTwilio()
    make_phone(twilio)
    with pytest.raises(urllib.error.HTTPError) as e:
        twilio.post("https://example.test/guess/input", Digits="2")
    assert e.value.code == 404


def test_hindi_is_spoken_as_hindi(make_phone):
    twilio = FakeTwilio(keys=["1"])
    phone = make_phone(twilio)
    xml = phone.speak(["हाँ, 90 दिन की वारंटी है", "Thank you"])
    assert 'language="hi-IN"' in xml and 'language="en-IN"' in xml


def test_missing_settings_are_named():
    with pytest.raises(SystemExit, match="TWILIO_ACCOUNT_SID.*PUBLIC_URL"):
        twilio_settings({"TWILIO_API_KEY": "SKx", "TWILIO_API_SECRET": "x", "TWILIO_FROM": "+1", "MY_PHONE": "+91"})

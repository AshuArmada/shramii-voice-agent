import pytest


@pytest.mark.parametrize("question,source", [
    ("Do you give any warranty?", "warranty"),
    ("Can I pay by UPI?", "payment"),
    ("क्या रिपेयर पर वारंटी है?", "warranty"),
    ("warranty hai kya repair pe?", "warranty"),
    ("What is the inspection charge?", "visit-charge"),
])
def test_answers_known_questions(faq, question, source):
    a = faq.answer(question)
    assert a.found and a.source == source


@pytest.mark.parametrize("question", ["How much will the repair cost?", "ठीक करने में कितने पैसे लगेंगे?", "kitna paisa lagega?"])
def test_repair_cost_is_not_known(faq, question):
    assert not faq.answer(question).found


@pytest.mark.parametrize("question", ["Do you also sell second-hand cars?", "Who won the cricket match?", "Is the technician vaccinated?", "क्या आप पुरानी कार बेचते हैं?"])
def test_unrelated_question_is_not_answered(faq, question):
    assert not faq.answer(question).found

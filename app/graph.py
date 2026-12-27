"""The agent graph.

next_customer -> calling_agent -> detail_agent <-> faq_agent
                      |                |              |
                      +------> human_handoff <--------+
                                       |
                                  save_call -> next_customer ... -> decision_agent

The AI model only reads what the customer said. Plain code makes every decision, so each one can be tested.
"""
import logging
import operator
import re
from copy import deepcopy
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from app.understanding import check_reply, is_danger, is_stop_request

log = logging.getLogger(__name__)
MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
SPOKEN = {"09-11": "9 AM to 11 AM", "11-13": "11 AM to 1 PM", "14-16": "2 PM to 4 PM", "16-18": "4 PM to 6 PM"}
YES = re.compile(r"\b(yes|ok|okay|sure|fine|haan|theek)\b|हाँ|हां|ठीक", re.I)
MAX_DIALS = 2
MAX_KEYS = 2
MAX_TURNS = 4


class State(TypedDict):
    queue: list[dict]                               # visits still to call
    call: dict                                      # the call in progress
    outcomes: Annotated[list[dict], operator.add]   # one per finished call


def join(items, word):
    """a, b and c"""
    return f" {word} ".join(filter(None, [", ".join(items[:-1]), *items[-1:]]))


def spoken(slots): return join([SPOKEN[s] for s in slots], "or")


def nearest(slots, wanted, order):
    return sorted(slots, key=lambda s: abs(order.index(s) - order.index(wanted)))


def build_graph(store, phones, read, faq):
    read = read.with_retry(stop_after_attempt=2, wait_exponential_jitter=False)

    def say(call, text):
        phones[call["customer_id"]].say(text)
        call["transcript"].append({"speaker": "agent", "text": text})

    def finish(call, action, reason, urgent=False):
        call.update(action=action, reason=reason, urgent=urgent)
        return {"call": call}

    def booked_slot(customer_id):
        return next((r["slot"] for r in store.schedule() if r["customer_id"] == customer_id), None)

    # ---- nodes ----
    def next_customer(state: State):
        if not state["queue"]:
            return {"call": {}}
        visit, *rest = state["queue"]
        return {"queue": rest, "call": {
            "customer_id": visit["customer_id"], "visit_id": visit["id"], "original_slot": visit["slot"],
            "transcript": [], "responses": [], "extracted": [], "turns": 0, "problem": None, "landmark": None,
            "needs_slot": False, "offered": [], "ask": None, "question": None, "action": None, "reason": None, "urgent": False}}

    def calling_agent(state: State):
        call = deepcopy(state["call"])
        phone, cid = phones[call["customer_id"]], call["customer_id"]
        if store.is_do_not_call(cid):
            return finish(call, "human", "Customer asked us not to call, so we did not dial")

        def record(attempt, key, result): call["responses"].append({"attempt": attempt, "key": key, "result": result})

        for attempt in range(1, MAX_DIALS + 1):
            if phone.dial():
                break
            record(attempt, None, "no_answer")
        else:
            return finish(call, "human", f"No answer after {MAX_DIALS} calls; slot held")

        for _ in range(MAX_KEYS):
            say(call, MENU)
            key = phone.press()
            call["transcript"].append({"speaker": "customer", "text": f"[key {key}]"})
            result = {"1": "confirm", "2": "cancel", "3": "reschedule"}.get(key, "wrong_key")
            record(attempt, key, result)
            if result != "wrong_key":
                break
            say(call, "Sorry, that is not a valid choice.")
        else:
            say(call, "A colleague will call you to confirm the visit.")
            return finish(call, "human", f"Wrong key {MAX_KEYS} times; slot held")

        if result == "cancel":
            store.release(cid)
            say(call, "Your visit is cancelled. Thank you for telling us.")
            return finish(call, "cancelled", f"Pressed 2; {call['original_slot']} is free again")
        if result == "confirm":
            call["ask"] = ("Thank you. Please tell me the problem with the appliance, a landmark near your address and the time "
                           f"that suits you. You are booked for {SPOKEN[call['original_slot']]}.")
        else:
            call["needs_slot"] = True
            call["ask"] = (f"Sure. Tomorrow we have {spoken(store.free_slots()) or 'no free time'}. Which time suits you? "
                           "Please also tell me the problem and a landmark near your address.")
        return {"call": call}

    def detail_agent(state: State):
        """One question and one reply. The graph comes back here until nothing is missing."""
        call = deepcopy(state["call"])
        cid = call["customer_id"]
        if call["turns"] >= MAX_TURNS:
            return finish(call, "human", f"Details still unclear after {MAX_TURNS} questions")
        call["turns"] += 1
        asked = call["ask"]
        say(call, asked)
        reply = phones[cid].listen()
        if reply is None:
            return finish(call, "human", "Customer stopped replying before the details were complete")
        call["transcript"].append({"speaker": "customer", "text": reply})

        # Safety and consent first. These do not wait for the model.
        if is_stop_request(reply):
            store.set_do_not_call(cid)
            say(call, "Understood. We will not call you again.")
            return finish(call, "human", "Asked not to be called again; a person must decide about the visit")
        if is_danger(reply):
            return danger(call)
        try:
            r = check_reply(reply, read.invoke({"asked": asked, "reply": reply}))
        except Exception:
            log.exception("reader failed for %s", cid)
            say(call, "Sorry, I could not follow that. A colleague will contact you.")
            return finish(call, "human", "System could not read the reply")
        call["extracted"].append(r.model_dump())
        if r.urgent:
            return danger(call)

        call["problem"] = call["problem"] or r.appliance_problem
        call["landmark"] = call["landmark"] or r.landmark
        if r.intent == "cancel":
            store.release(cid)
            say(call, "Your visit is cancelled. Thank you for telling us.")
            return finish(call, "cancelled", f"Cancelled during the call; {call['original_slot']} is free again")
        if r.intent == "other_day":
            store.release(cid)
            say(call, "A colleague will contact you to fix another day.")
            return finish(call, "human", "Wants another day; tomorrow's slot is free again")
        if r.intent == "question":
            call["question"] = r.question_in_english or reply
            return {"call": call}
        if r.intent == "not_home":
            store.release(cid)  # the latest message wins over the key press
            call["needs_slot"] = True

        note = choose_slot(call, r.preferred_slots, reply)
        return ask_or_complete(call, note)

    def danger(call):
        say(call, "Please switch the appliance off and unplug it if that is safe, and keep away from it. "
                  "A colleague will contact you urgently.")
        return finish(call, "human", "Possible safety risk reported by the customer", urgent=True)

    def choose_slot(call, wanted, reply):
        """Book the requested slot if possible. Returns a sentence for the customer when it is not settled yet."""
        cid, current = call["customer_id"], booked_slot(call["customer_id"])
        if not wanted and len(call["offered"]) == 1 and YES.search(reply):
            wanted = call["offered"]
        if not call["needs_slot"] and (not wanted or current in wanted):
            return ""  # keeps the confirmed time
        call["needs_slot"] = True
        if len(wanted) == 1 and store.reserve(cid, wanted[0], "confirmed", f"Customer asked for {wanted[0]}"):
            call["needs_slot"], call["offered"] = False, []
            return ""
        free = store.free_slots()
        if not free:
            return "Sorry, there is no free time tomorrow."
        if not wanted:
            call["offered"] = free
            return f"Tomorrow we have {spoken(free)}."
        options = [s for s in wanted if s in free]
        call["offered"] = options or nearest(free, wanted[0], store.slots)[:2]
        prefix = "" if options else f"Sorry, {spoken(wanted)} is full. "
        return f"{prefix}We can come {spoken(call['offered'])}."

    def ask_or_complete(call, note=""):
        missing = [text for needed, text in ((call["needs_slot"], "which time suits you"),
                                             (not call["problem"], "what is wrong with the appliance"),
                                             (not call["landmark"], "a landmark near your address")) if needed]
        if missing:
            call["ask"] = f"{note} Please tell me {join(missing, 'and')}.".strip()
            return {"call": call}
        cid, slot = call["customer_id"], booked_slot(call["customer_id"])
        say(call, f"Thank you. Your visit is booked for tomorrow, {SPOKEN[slot]}.")
        if slot == call["original_slot"]:
            action, reason = "confirmed", f"Confirmed with full details; keeps {slot}"
        else:
            action, reason = "moved", f"Moved from {call['original_slot']} to {slot} at the customer's request"
        store.reserve(cid, slot, "confirmed", reason)
        return finish(call, action, reason)

    def faq_agent(state: State):
        call = deepcopy(state["call"])
        question, call["question"] = call["question"], None
        try:
            answer = faq.answer(question, said=call["transcript"][-1]["text"])
        except Exception:
            log.exception("FAQ failed for %s", call["customer_id"])
            say(call, "Sorry, I cannot check that now. A colleague will contact you.")
            return finish(call, "human", "FAQ system failed; a person must answer the customer")
        if not answer.found:
            say(call, f"{answer.text} I will ask a colleague to contact you about it.")
            return finish(call, "human", f"Question the FAQ cannot answer: \"{' '.join(question.split())}\"")
        say(call, answer.text)
        return ask_or_complete(call)

    def human_handoff(state: State):
        """Hold the slot, if the customer still has one, so nobody else gets it before a person decides."""
        call = state["call"]
        if slot := booked_slot(call["customer_id"]):
            store.reserve(call["customer_id"], slot, "on_hold", f"Human check: {call['reason']}")
        return {}

    def save_call(state: State):
        call = state["call"]
        phones[call["customer_id"]].hang_up()
        store.save_call(call)
        keep = ("customer_id", "visit_id", "action", "reason", "urgent", "problem", "landmark")
        return {"outcomes": [{k: call[k] for k in keep}]}

    def decision_agent(state: State):
        """Close the day: log each outcome, then offer free slots to the waiting list in order."""
        for outcome in state["outcomes"]:
            store.log_decision(outcome)
        for person in store.waiting_list():
            cid, wanted = person["customer_id"], person["preferred_slots"]
            slot = next((s for s in wanted if store.reserve(
                cid, s, "waitlist", f"Number {person['position']} on the waiting list; {s} was free and suits them")), None)
            if slot:
                action, reason = "waitlist", f"Number {person['position']} on the waiting list; gets free slot {slot}"
            else:
                action, reason = "not_placed", f"No free slot in {' or '.join(wanted)}; stays on the waiting list"
            store.log_decision({"customer_id": cid, "action": action, "reason": reason, "urgent": False})
        return {}

    # ---- routes ----
    def after_next(state): return "calling_agent" if state["call"] else "decision_agent"

    def route(state):
        call = state["call"]
        if call["action"]:
            return "human_handoff" if call["action"] == "human" else "save_call"
        return "faq_agent" if call["question"] else "detail_agent"

    g = StateGraph(State)
    for node in (next_customer, calling_agent, detail_agent, faq_agent, human_handoff, save_call, decision_agent):
        g.add_node(node.__name__, node)
    g.add_edge(START, "next_customer")
    g.add_conditional_edges("next_customer", after_next, ["calling_agent", "decision_agent"])
    for node in ("calling_agent", "detail_agent", "faq_agent"):
        g.add_conditional_edges(node, route, ["detail_agent", "faq_agent", "human_handoff", "save_call"])
    g.add_edge("human_handoff", "save_call")
    g.add_edge("save_call", "next_customer")
    g.add_edge("decision_agent", END)
    return g.compile()


def run_day(store, phones, read, faq, visits=None, name="confirm_visits"):
    visits = store.visits() if visits is None else visits
    return build_graph(store, phones, read, faq).invoke(
        {"queue": visits, "call": {}, "outcomes": []}, {"recursion_limit": 500, "run_name": name})

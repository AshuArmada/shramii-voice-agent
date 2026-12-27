"""Rules every store must follow. Run against memory and against the real databases."""


class StoreContract:
    def test_starts_with_ten_booked_visits(self, store):
        assert len(store.visits()) == 10
        assert len(store.schedule()) == 10

    def test_lists_free_slots(self, store):
        assert store.free_slots() == ["14-16", "16-18"]

    def test_full_slot_cannot_be_reserved_and_old_booking_stays(self, store):
        assert store.reserve("C06", "11-13", "confirmed", "asked for it") is None
        assert next(r for r in store.schedule() if r["customer_id"] == "C06")["slot"] == "14-16"

    def test_moving_a_customer_frees_the_old_slot(self, store):
        assert store.reserve("C04", "16-18", "confirmed", "moved") == "T3"
        row = next(r for r in store.schedule() if r["customer_id"] == "C04")
        assert (row["slot"], row["technician_id"]) == ("16-18", "T3")
        assert "09-11" in store.free_slots()

    def test_same_technician_slot_is_never_booked_twice(self, store):
        assert store.reserve("W01", "14-16", "waitlist", "first") == "T3"
        assert store.reserve("W02", "14-16", "waitlist", "second") is None
        taken = [(r["technician_id"], r["slot"]) for r in store.schedule()]
        assert len(taken) == len(set(taken))

    def test_release_removes_the_booking(self, store):
        store.release("C10")
        assert "C10" not in [r["customer_id"] for r in store.schedule()]

    def test_saves_every_key_press(self, store):
        store.save_call({"visit_id": "V02", "customer_id": "C02", "transcript": [], "extracted": [],
                         "responses": [{"attempt": 1, "key": "7", "result": "wrong_key"}, {"attempt": 1, "key": None, "result": "no_answer"}]})
        assert [r["result"] for r in store.call_responses("C02")] == ["wrong_key", "no_answer"]

    def test_finds_cases_sent_to_a_human(self, store):
        store.log_decision({"customer_id": "C07", "action": "human", "reason": "burning smell", "urgent": True})
        store.log_decision({"customer_id": "C01", "action": "confirmed", "reason": "pressed 1", "urgent": False})
        assert [c["customer_id"] for c in store.human_cases()] == ["C07"]

    def test_remembers_do_not_call(self, store):
        assert not store.is_do_not_call("C09")
        store.set_do_not_call("C09")
        assert store.is_do_not_call("C09")

"""Where the agents keep their data.

MemoryStore: used by tests and the no-setup demo.
DatabaseStore: PostgreSQL for bookings, MongoDB for transcripts and decision logs.
Both follow the same rules (tests/store_contract.py).
"""
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from pymongo import MongoClient

SQL = Path(__file__).parent.parent / "sql"


class MemoryStore:
    def __init__(self, data: dict):
        self.slots, self.technicians = data["slots"], data["technicians"]
        self._visits, self._waiting = data["visits"], data["waiting_list"]
        self._names = {p["customer_id"]: p["name"] for p in self._visits + self._waiting}
        self._bookings = {v["customer_id"]: {"technician_id": v["technician_id"], "slot": v["slot"],
                                             "status": "booked", "reason": "Original booking"} for v in self._visits}
        self._responses, self.transcripts, self.decisions, self._do_not_call = [], [], [], set()

    def visits(self): return list(self._visits)
    def waiting_list(self): return sorted(self._waiting, key=lambda w: w["position"])

    def _free_technician(self, slot):
        busy = {b["technician_id"] for b in self._bookings.values() if b["slot"] == slot}
        return next((t["id"] for t in self.technicians if t["id"] not in busy), None)

    def free_slots(self): return [s for s in self.slots if self._free_technician(s)]

    def reserve(self, customer_id, slot, status, reason):
        """Book or move a customer. Returns the technician, or None if the slot is full."""
        now = self._bookings.get(customer_id)
        technician = now["technician_id"] if now and now["slot"] == slot else self._free_technician(slot)
        if technician:
            self._bookings[customer_id] = {"technician_id": technician, "slot": slot, "status": status, "reason": reason}
        return technician

    def release(self, customer_id): self._bookings.pop(customer_id, None)

    def schedule(self):
        names = {t["id"]: t["name"] for t in self.technicians}
        rows = [{**b, "customer_id": c, "customer": self._names[c], "technician": names[b["technician_id"]]}
                for c, b in self._bookings.items()]
        return sorted(rows, key=lambda r: (r["technician"], r["slot"]))

    def save_call(self, call):
        self._responses += [{**r, "customer_id": call["customer_id"]} for r in call["responses"]]
        self.transcripts.append({k: call[k] for k in ("customer_id", "visit_id", "transcript", "extracted")})

    def call_responses(self, customer_id): return [r for r in self._responses if r["customer_id"] == customer_id]
    def log_decision(self, decision): self.decisions.append(dict(decision))
    def human_cases(self): return [d for d in self.decisions if d["action"] == "human"]
    def set_do_not_call(self, customer_id): self._do_not_call.add(customer_id)
    def is_do_not_call(self, customer_id): return customer_id in self._do_not_call


class DatabaseStore:
    def __init__(self, postgres_url, mongo_url, mongo_db="visits"):
        self.pg = psycopg.connect(postgres_url, autocommit=True, row_factory=dict_row, connect_timeout=3)
        self.mongo_client = MongoClient(mongo_url, serverSelectionTimeoutMS=3000)
        self.mongo_client.admin.command("ping")
        self.mongo = self.mongo_client[mongo_db]
        self.slots = ["09-11", "11-13", "14-16", "16-18"]

    def close(self):
        self.pg.close()
        self.mongo_client.close()

    def reset(self, data):
        """Load the mock data into empty tables."""
        self.visit_date = data["visit_date"]
        self.mongo.transcripts.drop()
        self.mongo.decisions.drop()
        with self.pg.transaction(), self.pg.cursor() as cur:
            cur.execute((SQL / "schema.sql").read_text(encoding="utf-8"))
            cur.executemany("INSERT INTO customers (id, name, phone) VALUES (%(customer_id)s, %(name)s, %(phone)s)",
                            data["visits"] + data["waiting_list"])
            cur.executemany("INSERT INTO technicians VALUES (%(id)s, %(name)s)", data["technicians"])
            visits = [{**v, "date": self.visit_date} for v in data["visits"]]
            cur.executemany("INSERT INTO visits VALUES (%(id)s, %(customer_id)s, %(date)s, %(technician_id)s, %(slot)s)", visits)
            cur.executemany("INSERT INTO waiting_list VALUES (%(position)s, %(customer_id)s, %(preferred_slots)s)", data["waiting_list"])
            cur.executemany("INSERT INTO schedule (technician_id, visit_date, slot, customer_id, status, reason) VALUES "
                            "(%(technician_id)s, %(date)s, %(slot)s, %(customer_id)s, 'booked', 'Original booking')", visits)

    def _rows(self, sql, **params): return self.pg.execute(sql, params).fetchall()

    def visits(self):
        return self._rows("SELECT v.*, c.name FROM visits v JOIN customers c ON c.id = v.customer_id ORDER BY v.id")

    def waiting_list(self):
        return self._rows("SELECT w.*, c.name FROM waiting_list w JOIN customers c ON c.id = w.customer_id ORDER BY position")

    def _date(self):
        return self._rows("SELECT max(visit_date) AS d FROM visits")[0]["d"]

    def free_slots(self):
        total = self._rows("SELECT count(*) AS n FROM technicians")[0]["n"]
        booked = {r["slot"]: r["n"] for r in self._rows(
            "SELECT slot, count(*) AS n FROM schedule WHERE visit_date = %(d)s GROUP BY slot", d=self._date())}
        return [s for s in self.slots if booked.get(s, 0) < total]

    def reserve(self, customer_id, slot, status, reason):
        """Try each technician. The UNIQUE rule in PostgreSQL decides, so two callers can never share a slot."""
        date = self._date()
        values = dict(c=customer_id, slot=slot, status=status, reason=reason, d=date)
        same = self._rows("UPDATE schedule SET status = %(status)s, reason = %(reason)s WHERE customer_id = %(c)s "
                          "AND visit_date = %(d)s AND slot = %(slot)s RETURNING technician_id", **values)
        if same:
            return same[0]["technician_id"]
        for tech in self._rows("SELECT id FROM technicians ORDER BY id"):
            try:
                self._rows("INSERT INTO schedule (technician_id, visit_date, slot, customer_id, status, reason) "
                           "VALUES (%(t)s, %(d)s, %(slot)s, %(c)s, %(status)s, %(reason)s) "
                           "ON CONFLICT (customer_id, visit_date) DO UPDATE SET technician_id = EXCLUDED.technician_id, "
                           "slot = EXCLUDED.slot, status = EXCLUDED.status, reason = EXCLUDED.reason RETURNING id",
                           t=tech["id"], **values)
                return tech["id"]
            except psycopg.errors.UniqueViolation:
                continue  # this technician is busy in that slot
        return None

    def release(self, customer_id):
        self.pg.execute("DELETE FROM schedule WHERE customer_id = %s AND visit_date = %s", (customer_id, self._date()))

    def schedule(self):
        rows = self._rows("SELECT s.technician_id, t.name AS technician, s.slot, s.customer_id, c.name AS customer, s.status, "
                          "s.reason FROM schedule s JOIN technicians t ON t.id = s.technician_id "
                          "JOIN customers c ON c.id = s.customer_id WHERE s.visit_date = %(d)s ORDER BY t.name, s.slot", d=self._date())
        return rows

    def save_call(self, call):
        with self.pg.cursor() as cur:
            cur.executemany("INSERT INTO call_responses (visit_id, customer_id, attempt, key_pressed, result) "
                            "VALUES (%(visit_id)s, %(customer_id)s, %(attempt)s, %(key)s, %(result)s)",
                            [{**r, "visit_id": call["visit_id"], "customer_id": call["customer_id"]} for r in call["responses"]])
        self.mongo.transcripts.insert_one({"customer_id": call["customer_id"], "visit_id": call["visit_id"],
                                           "transcript": call["transcript"], "extracted": call["extracted"],
                                           "saved_at": datetime.now(timezone.utc)})

    def call_responses(self, customer_id):
        return self._rows("SELECT attempt, key_pressed AS key, result FROM call_responses WHERE customer_id = %(c)s ORDER BY id", c=customer_id)

    def log_decision(self, decision):
        self.mongo.decisions.insert_one({**decision, "saved_at": datetime.now(timezone.utc)})

    def human_cases(self):
        return list(self.mongo.decisions.find({"action": "human"}, {"_id": 0}))

    def set_do_not_call(self, customer_id):
        self.pg.execute("UPDATE customers SET do_not_call = true WHERE id = %s", (customer_id,))

    def is_do_not_call(self, customer_id):
        return self._rows("SELECT do_not_call FROM customers WHERE id = %(c)s", c=customer_id)[0]["do_not_call"]

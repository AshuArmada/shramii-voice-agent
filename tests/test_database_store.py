"""Same rules, on real PostgreSQL and MongoDB. Start them with: docker compose up -d"""
import threading

import psycopg
import pytest

from app.storage import DatabaseStore
from tests.store_contract import StoreContract

PG = "postgresql://agent:agent@127.0.0.1:5433/visits_test"
MONGO = "mongodb://127.0.0.1:27018"


@pytest.fixture
def store(data):
    try:
        s = DatabaseStore(PG, MONGO, mongo_db="visits_test")
    except Exception as e:
        pytest.skip(f"databases are not running: {type(e).__name__}")
    s.reset(data)
    yield s
    s.close()


class TestDatabaseStore(StoreContract):
    def test_postgres_itself_rejects_a_double_booking(self, store):
        with pytest.raises(psycopg.errors.UniqueViolation):
            store.pg.execute("INSERT INTO schedule (technician_id, visit_date, slot, customer_id, status, reason) "
                             "VALUES ('T1', '2026-12-29', '11-13', 'W01', 'confirmed', 'forced')")

    def test_two_callers_racing_for_the_last_place(self, store, data):
        """T3 is the only technician free at 14-16. Two connections ask at the same moment."""
        other = DatabaseStore(PG, MONGO, mongo_db="visits_test")
        gate, got = threading.Barrier(2), {}

        def ask(s, customer):
            gate.wait()
            got[customer] = s.reserve(customer, "14-16", "waitlist", "race")

        threads = [threading.Thread(target=ask, args=a) for a in ((store, "W01"), (other, "W02"))]
        [t.start() for t in threads]
        [t.join() for t in threads]
        other.close()
        assert set(got.values()) == {None, "T3"}

-- PostgreSQL: facts that must stay correct and linked to each other.
DROP TABLE IF EXISTS schedule, call_responses, waiting_list, visits, technicians, customers;

CREATE TABLE customers (
    id          text PRIMARY KEY,
    name        text NOT NULL,
    phone       text NOT NULL,
    do_not_call boolean NOT NULL DEFAULT false
);

CREATE TABLE technicians (
    id   text PRIMARY KEY,
    name text NOT NULL
);

-- The original booking. It never changes, so we can always see what moved.
CREATE TABLE visits (
    id            text PRIMARY KEY,
    customer_id   text NOT NULL REFERENCES customers,
    visit_date    date NOT NULL,
    technician_id text NOT NULL REFERENCES technicians,
    slot          text NOT NULL
);

CREATE TABLE waiting_list (
    position        int PRIMARY KEY,
    customer_id     text NOT NULL UNIQUE REFERENCES customers,
    preferred_slots text[] NOT NULL
);

-- One row for each key press, wrong key or unanswered call.
CREATE TABLE call_responses (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visit_id    text NOT NULL REFERENCES visits,
    customer_id text NOT NULL REFERENCES customers,
    attempt     int NOT NULL,
    key_pressed text,
    result      text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- The live schedule for the day.
CREATE TABLE schedule (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    technician_id text NOT NULL REFERENCES technicians,
    visit_date    date NOT NULL,
    slot          text NOT NULL CHECK (slot IN ('09-11', '11-13', '14-16', '16-18')),
    customer_id   text NOT NULL REFERENCES customers,
    status        text NOT NULL CHECK (status IN ('booked', 'confirmed', 'on_hold', 'waitlist')),
    reason        text NOT NULL,
    UNIQUE (technician_id, visit_date, slot),  -- a technician slot cannot be booked twice
    UNIQUE (customer_id, visit_date)           -- a customer has one visit a day
);

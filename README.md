# Repair visit confirmation agent

Three agents call tomorrow's customers, confirm or move each visit, collect details and build the technicians' schedule. The calls are a text simulation with mock data. I built it with help from AI coding tools.

## How it works

```mermaid
flowchart TD
    A[Next customer] --> B[1. Calling agent<br/>press 1, 2 or 3]
    B -->|1 or 3| C[2. Detail agent<br/>asks until nothing is missing]
    C -->|question| D[FAQ agent<br/>RAG]
    D -->|answered| C
    B -->|no answer, wrong key twice| H[Human handoff<br/>slot is held]
    C -->|unclear, urgent, do not call| H
    D -->|answer not in FAQ| H
    B -->|2: cancel| S[Save call]
    C -->|details complete| S
    H --> S
    S -->|more customers| A
    S -->|all called| E[3. Decision agent<br/>waiting list and schedule]
```

**The AI model only reads what the customer said. Plain code makes every decision.** This makes each decision testable and easy to explain. Danger words and "do not call me" are checked in code before the model runs, so they still work if the model is down.

| Tool | Where it is used |
|---|---|
| LangGraph | `app/graph.py`: shared state, conditional routes, human handoff |
| LangChain | `app/understanding.py`: prompt, chat model and structured output. `app/faq.py`: vector search and answer prompt |
| RAG | `app/faq.py`: finds the closest entry in `data/faq.json`. A weak match, or an entry marked `"known": false`, goes to a human |
| LangSmith | Records every run when the key is set in `.env` |

## Setup

Needs Python 3.12 and Docker.

```
python -m venv .venv
.venv\Scripts\activate            (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
docker compose up -d
copy .env.example .env            (Mac/Linux: cp .env.example .env), then add your keys
```

LangSmith accounts belong to a region. If the key is refused, change `LANGSMITH_ENDPOINT` in `.env`.

Without `MODEL` in `.env`, or with `--offline`, replies are read by simple word rules, so everything runs without a key. The first run downloads a small multilingual search model.

### Local model (optional)

Replies can be read by a model on your own computer, so customer words are not sent to Google. Install [Ollama](https://ollama.com), then:

```
ollama pull llama3.2:3b
python -m app.main --local
```

`LOCAL_MODEL` in `.env` picks another Ollama model. For full privacy also set `LANGSMITH_TRACING=false`, because traces are sent to LangSmith.

| Checked with | 8 test cases | 6 harder language checks |
|---|---|---|
| Gemini 3.5 Flash-Lite | 8 of 8 | 6 of 6 |
| Llama 3.2 3B, local | 8 of 8 ([results](docs/test_results_local.md)) | 3 of 6 |

The small model is weaker on Hinglish questions and on unusual descriptions of danger, so Gemini is the default.

### Real phone call (optional)

`--call` rings your own phone through Twilio. It always calls `MY_PHONE`, never a mock customer.

1. Fill in the Twilio lines in `.env`. A trial account can only call verified numbers in your sign-up country.
2. Twilio must be able to reach this program. Start a tunnel and copy its `https://` address into `PUBLIC_URL`. It changes every time, and a new one can take a minute to work:

```
cloudflared tunnel --url http://127.0.0.1:8080
```

3. In a second terminal: `python -m app.main --only C04 --call`

Every call uses a new secret web address, and any other address is refused. What you say is sent to Twilio, the AI model and LangSmith.

## Run

```
python -m app.main --db                       10 calls, PostgreSQL and MongoDB
python -m app.main --only C04 --talk          you play the customer
python -m app.main --only C01 --break-model   failure path: the model is down
python -m app.cases                           8 test cases, writes docs/test_results.md (add --local or --offline)
python -m pytest                              all tests
```

## Which data goes where

| Database | Data | Why |
|---|---|---|
| PostgreSQL | Customers, visits, technicians, waiting list, key presses, schedule | These records are linked and must be correct. The database itself can refuse a bad booking. |
| MongoDB | Transcripts, extracted JSON, decision logs | Each call has a different length and shape, and is written once and read as a whole. |

**No double booking:** `schedule` has `UNIQUE (technician_id, visit_date, slot)`. If two calls ask for the last place at the same moment, PostgreSQL accepts one and refuses the other. `tests/test_database_store.py` tests exactly that.

Tomorrow's schedule by technician (also in `sql/tomorrow_schedule.sql`):

```
docker compose exec postgres psql -U agent -d visits -c "SELECT t.name AS technician, s.slot, c.name AS customer, s.status FROM schedule s JOIN technicians t ON t.id = s.technician_id JOIN customers c ON c.id = s.customer_id WHERE s.visit_date = '2026-12-29' ORDER BY t.name, s.slot;"
```

One saved call, and the cases sent to a human:

```
docker compose exec mongo mongosh visits --quiet --eval "db.transcripts.findOne({customer_id: 'C04'})"
docker compose exec mongo mongosh visits --quiet --eval "db.decisions.find({action: 'human'})"
```

## Choices I made

- **Code checks what the model read.** Details the customer never said are dropped, and a plainly stated time ("2 to 4") wins over the model.
- **A human case keeps its slot.** The visit is marked `on_hold` so nobody else gets it before a person decides. If the customer said they will not be home or want another day, the slot is freed.
- **"Do not call me again" does not cancel the visit.** It stops all calls, and a person decides about the visit.
- **The latest message wins.** Pressing 1 and then saying "I will not be home" frees the slot.
- **Waiting list customers are placed in order**, only in a slot that suits them. They still need their own confirmation call.

## Limits

- Calls are simulated unless `--call` is used. The Twilio line has automatic tests with simulated Twilio requests, and one real call was checked by hand. It handles one call at a time.
- The local search is weak on Hindi typed in English letters. The AI model translates the question first; in offline mode such questions may go to a human.
- FAQ answers follow the customer's language, but the agent's own fixed sentences are in English only.
- Technicians are treated as equal: skills and travel time are not considered.

More: [test results](docs/test_results.md), [integration design](docs/integration.md), [10 training examples](data/finetune.jsonl)

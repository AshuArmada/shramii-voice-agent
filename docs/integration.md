# Integration design

How the agent would plug into an existing booking platform. Design only, not built.

```mermaid
flowchart LR
    P[Booking platform] -->|1. visits.ready webhook| G[Agent API]
    G --> Q[Call queue]
    Q --> W[Agent workers<br/>LangGraph]
    W <-->|2. calls, key presses, speech| T[Twilio or Exotel]
    W <--> PG[(PostgreSQL)]
    W --> M[(MongoDB)]
    W -->|3. update visit| P
    W -->|4. human case| D[Support desk]
```

## APIs and webhooks

| Direction | Endpoint | Purpose |
|---|---|---|
| Platform to agent | `POST /webhooks/visits-ready` | Tomorrow's visits are final; queue the calls |
| Platform to agent | `POST /webhooks/visit-changed` | A visit was changed elsewhere; stop or update its call |
| Phone provider to agent | `POST /webhooks/call-status` | Answered, no answer, busy or failed |
| Phone provider to agent | `POST /webhooks/call-input` | Key pressed or speech text |
| Agent to platform | `PATCH /visits/{id}` | Confirmed, moved or cancelled, with the reason |
| Agent to support desk | `POST /cases` | Human case with transcript link and an urgent flag |

Every webhook is signed and carries an `event_id`.

## Database tables

Existing design: `customers`, `technicians`, `visits`, `waiting_list`, `call_responses`, `schedule`. Two more are needed:

- `webhook_events (event_id PRIMARY KEY, received_at)`: the same event is never handled twice.
- `outbox (id, target, payload, status, attempts)`: updates for the platform, saved in the same transaction as the schedule change.

## When something fails

| Failure | What happens |
|---|---|
| Webhook arrives twice | `event_id` already exists, so it is ignored |
| Platform is down | The update waits in `outbox` and is retried with longer gaps; an alert is raised after 5 tries |
| Two calls want one slot | PostgreSQL accepts one; the other customer is offered another slot |
| AI model is slow or down | One retry, then a human; danger words are still caught in code |
| Phone provider fails | Retry later within calling hours, then a human |
| MongoDB is down | The booking is kept in PostgreSQL; the transcript is retried from the queue |
| Worker stops during a call | The queue gives the job to another worker, which checks `call_responses` before dialling again |

**Privacy:** get consent for recording, call only in allowed hours, check `do_not_call` before every call, and delete transcripts after a fixed period.

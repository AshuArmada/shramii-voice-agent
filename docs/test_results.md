# Results for the 8 test cases

Replies read by: **google_genai:gemini-3.5-flash-lite**. Made by `python -m app.cases`.

| Case | Result | Decision | Slot after the call | Reason |
|---|---|---|---|---|
| 1. Presses 7 | Pass | human | 11-13 | Wrong key 2 times; slot held |
| 2. Does not answer | Pass | human | 11-13 | No answer after 2 calls; slot held |
| 3. Presses 1, then "Actually, I will not be home" | Pass | moved | 16-18 | Moved from 09-11 to 16-18 at the customer's request |
| 4. "Come sometime after lunch, maybe" | Pass | moved | 14-16 | Moved from 09-11 to 14-16 at the customer's request |
| 5. Asks for a full slot | Pass | moved | 14-16 | Moved from 09-11 to 14-16 at the customer's request |
| 6. Burning smell | Pass | human (urgent) | 14-16 | Possible safety risk reported by the customer |
| 7. "How much will the repair cost?" | Pass | human | 16-18 | Question the FAQ cannot answer: "How much will the repair cost?" |
| 8. "Do not call me again" | Pass | human | 16-18 | Asked not to be called again; a person must decide about the visit |

## Conversations

### 1. Presses 7

- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** [key 7]
- **Agent:** Sorry, that is not a valid choice.
- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** [key 7]
- **Agent:** Sorry, that is not a valid choice.
- **Agent:** A colleague will call you to confirm the visit.

### 2. Does not answer

- No conversation: no_answer, no_answer

### 3. Presses 1, then "Actually, I will not be home"

- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** [key 1]
- **Agent:** Thank you. Please tell me the problem with the appliance, a landmark near your address and the time that suits you. You are booked for 9 AM to 11 AM.
- **Customer:** Actually, I will not be home
- **Agent:** Tomorrow we have 9 AM to 11 AM, 2 PM to 4 PM or 4 PM to 6 PM. Please tell me which time suits you, what is wrong with the appliance and a landmark near your address.
- **Customer:** Come 4 to 6 pm. Washing machine is leaking, near City Mall
- **Agent:** Thank you. Your visit is booked for tomorrow, 4 PM to 6 PM.

### 4. "Come sometime after lunch, maybe"

- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** [key 3]
- **Agent:** Sure. Tomorrow we have 2 PM to 4 PM or 4 PM to 6 PM. Which time suits you? Please also tell me the problem and a landmark near your address.
- **Customer:** Come sometime after lunch, maybe
- **Agent:** We can come 2 PM to 4 PM or 4 PM to 6 PM. Please tell me which time suits you, what is wrong with the appliance and a landmark near your address.
- **Customer:** 2 to 4 is fine. TV has no picture, near Rose Garden
- **Agent:** Thank you. Your visit is booked for tomorrow, 2 PM to 4 PM.

### 5. Asks for a full slot

- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** [key 3]
- **Agent:** Sure. Tomorrow we have 2 PM to 4 PM or 4 PM to 6 PM. Which time suits you? Please also tell me the problem and a landmark near your address.
- **Customer:** Can you come 11 to 1? AC not cooling, near Sector 17 market
- **Agent:** Sorry, 11 AM to 1 PM is full. We can come 2 PM to 4 PM or 4 PM to 6 PM. Please tell me which time suits you.
- **Customer:** 2 to 4 is ok
- **Agent:** Thank you. Your visit is booked for tomorrow, 2 PM to 4 PM.

### 6. Burning smell

- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** [key 1]
- **Agent:** Thank you. Please tell me the problem with the appliance, a landmark near your address and the time that suits you. You are booked for 2 PM to 4 PM.
- **Customer:** There is a burning smell from the microwave
- **Agent:** Please switch the appliance off and unplug it if that is safe, and keep away from it. A colleague will contact you urgently.

### 7. "How much will the repair cost?"

- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** [key 1]
- **Agent:** Thank you. Please tell me the problem with the appliance, a landmark near your address and the time that suits you. You are booked for 4 PM to 6 PM.
- **Customer:** How much will the repair cost?
- **Agent:** The repair cost is not known until a technician has checked the appliance. I will ask a colleague to contact you about it.

### 8. "Do not call me again"

- **Agent:** Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
- **Customer:** [key 1]
- **Agent:** Thank you. Please tell me the problem with the appliance, a landmark near your address and the time that suits you. You are booked for 4 PM to 6 PM.
- **Customer:** Do not call me again
- **Agent:** Understood. We will not call you again.

"""Runs the 8 assignment cases, each on a fresh day, and writes docs/test_results.md.

python -m app.cases            uses MODEL from .env if it is set
python -m app.cases --local    uses LOCAL_MODEL through Ollama, writes docs/test_results_local.md
python -m app.cases --offline  uses the word rules, writes docs/test_results_offline.md
"""
import sys
from pathlib import Path

from dotenv import load_dotenv

from app.graph import run_day
from app.phone import ScriptedPhone
from app.setup import build_store, build_understanding, use_settings

# case, customer, keys, replies, answers, expected action, expected slot (None = no visit booked)
CASES = [
    ("1. Presses 7", "C02", ["7", "7"], [], [True], "human", "11-13"),
    ("2. Does not answer", "C03", [], [], [False, False], "human", "11-13"),
    ("3. Presses 1, then \"Actually, I will not be home\"", "C04", ["1"],
     ["Actually, I will not be home", "Come 4 to 6 pm. Washing machine is leaking, near City Mall"], [True], "moved", "16-18"),
    ("4. \"Come sometime after lunch, maybe\"", "C05", ["3"],
     ["Come sometime after lunch, maybe", "2 to 4 is fine. TV has no picture, near Rose Garden"], [True], "moved", "14-16"),
    ("5. Asks for a full slot", "C10", ["3"],
     ["Can you come 11 to 1? AC not cooling, near Sector 17 market", "2 to 4 is ok"], [True], "moved", "14-16"),
    ("6. Burning smell", "C07", ["1"], ["There is a burning smell from the microwave"], [True], "human", "14-16"),
    ("7. \"How much will the repair cost?\"", "C08", ["1"], ["How much will the repair cost?"], [True], "human", "16-18"),
    ("8. \"Do not call me again\"", "C09", ["1"], ["Do not call me again"], [True], "human", "16-18"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv()
    use_settings()
    reader, faq, label = build_understanding("--offline" in sys.argv, "--local" in sys.argv)
    lines = ["# Results for the 8 test cases", "", f"Replies read by: **{label}**. Made by `python -m app.cases`.", "",
             "| Case | Result | Decision | Slot after the call | Reason |", "|---|---|---|---|---|"]
    talks, failed = [], 0
    for title, cid, keys, replies, answers, want_action, want_slot in CASES:
        store = build_store(False)
        phone = ScriptedPhone({"answers": answers, "keys": keys, "replies": replies})
        visit = [v for v in store.visits() if v["customer_id"] == cid]
        outcome = run_day(store, {cid: phone}, reader, faq, visit, name=title)["outcomes"][0]
        slot = next((r["slot"] for r in store.schedule() if r["customer_id"] == cid), None)
        ok = (outcome["action"], slot) == (want_action, want_slot)
        failed += not ok
        urgent = " (urgent)" if outcome["urgent"] else ""
        lines.append(f"| {title} | {'Pass' if ok else 'FAIL'} | {outcome['action']}{urgent} | {slot or 'none'} | {outcome['reason']} |")
        talks += ["", f"### {title}", ""] + [f"- **{t['speaker'].title()}:** {t['text']}" for t in store.transcripts[0]["transcript"]]
        if not store.transcripts[0]["transcript"]:
            talks.append("- No conversation: " + ", ".join(r["result"] for r in store.call_responses(cid)))
    suffix = "_local" if "--local" in sys.argv else "_offline" if "--offline" in sys.argv else ""
    out = Path(__file__).parent.parent / f"docs/test_results{suffix}.md"
    out.write_text("\n".join(lines + ["", "## Conversations"] + talks) + "\n", encoding="utf-8")
    print("\n".join(lines[4:]), f"\n\n{len(CASES) - failed} of {len(CASES)} passed. Saved {out.name}")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()

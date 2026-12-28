"""Run the demo.

python -m app.main                     all 10 calls, data kept in memory
python -m app.main --db                same, with PostgreSQL and MongoDB
python -m app.main --only C04          one customer
python -m app.main --only C04 --talk   you play the customer
python -m app.main --only C04 --call   a real Twilio call, always to MY_PHONE in .env
python -m app.main --local             read replies with LOCAL_MODEL on this computer (Ollama)
python -m app.main --only C01 --break-model   show what happens when the AI model is down
"""
import argparse
import sys

from dotenv import load_dotenv
from langchain_core.tracers.langchain import wait_for_all_tracers
from twilio.base.exceptions import TwilioException

from app.graph import run_day
from app.phone import ConsolePhone, ScriptedPhone
from app.setup import build_store, build_twilio_phone, build_understanding, load, use_settings


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", action="store_true")
    ap.add_argument("--only", metavar="CUSTOMER")
    ap.add_argument("--talk", action="store_true")
    ap.add_argument("--call", action="store_true", help="ring MY_PHONE through Twilio")
    ap.add_argument("--local", action="store_true", help="use LOCAL_MODEL through Ollama")
    ap.add_argument("--offline", action="store_true", help="ignore MODEL and use the word rules")
    ap.add_argument("--break-model", action="store_true")
    args = ap.parse_args()
    if (args.talk or args.call) and not args.only:
        ap.error("--talk and --call need --only")
    load_dotenv()
    use_settings()

    reader, faq, label = build_understanding(args.offline, args.local, args.break_model)
    store = build_store(args.db)
    print(f"Reader: {label} | Storage: {'PostgreSQL + MongoDB' if args.db else 'memory'}\n")
    visits = [v for v in store.visits() if args.only in (None, v["customer_id"])]
    if not visits:
        ap.error(f"no customer {args.only}")
    scripts = load("mock_data.json")["call_scripts"]
    if args.call:
        phones = {v["customer_id"]: build_twilio_phone() for v in visits}
        print("Calling your phone. Press keys and speak as the customer.\n")
    else:
        phones = {v["customer_id"]: ConsolePhone() if args.talk else
                  ScriptedPhone(scripts[v["customer_id"]]) for v in visits}
    try:
        result = run_day(store, phones, reader, faq, visits, name="broken_model_run" if args.break_model else "confirm_visits")
    except TwilioException as e:
        sys.exit(f"Twilio refused the call: {getattr(e, 'msg', e)}")
    wait_for_all_tracers()  # finish sending LangSmith traces before the program ends

    print("CALLS")
    for o in result["outcomes"]:
        print(f"  {o['customer_id']}  {o['action']:<10} {'URGENT ' if o['urgent'] else ''}{o['reason']}")
    print("\nTOMORROW BY TECHNICIAN")
    for r in store.schedule():
        print(f"  {r['technician']:<7} {r['slot']}  {r['customer']:<9} {r['status']:<10} {r['reason']}")
    print("\nSENT TO A HUMAN (urgent first)")
    for c in sorted(store.human_cases(), key=lambda c: not c["urgent"]):
        print(f"  {'!' if c['urgent'] else ' '} {c['customer_id']}  {c['reason']}")


if __name__ == "__main__":
    main()

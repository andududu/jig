"""Run one Panda job with the chatbot and print the conversation."""
import argparse

from .run import run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", default="tray", nargs="?")
    parser.add_argument("--photo", action="store_true")
    parser.add_argument("--shift", type=int, default=60)
    args = parser.parse_args()
    result = run(dict(body="panda", brain="chat_photo" if args.photo else "chat",
                      task=args.task, settings={"shift": args.shift}), record=False)
    for title, body in result["notes"]:
        print(f"\n{title}\n{body if not body.startswith('data:image/') else '[picture]'}")
    print("Passed" if result["passed"] else "Failed", result["why"])
    raise SystemExit(int(not result["passed"]))

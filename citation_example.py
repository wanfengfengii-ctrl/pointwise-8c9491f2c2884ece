"""Run the ordinary requests that prepare two same-word citation sources."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from desk.http import _demo_request as request_step
from desk.http import main as desk_main
from desk.http import running_service


SAMPLE = Path(__file__).resolve().parent / "samples" / "citation-requests.json"


def proof_words(bundle):
    return [
        (word["occurrence_id"], word["text"], word["source"]["start_ms"], word["source"]["end_ms"])
        for segment in bundle["manuscript"]["segments"]
        for word in segment["words"]
    ]


def play_steps(origin, steps):
    results = {}
    for step in steps:
        result = request_step(origin, step)
        results[step["name"]] = result
        print(json.dumps({"step": step["name"], "result": result}, ensure_ascii=False))
    first = results["first"]
    both = results["both"]
    if proof_words(first) != [("1:1", "桥", 0, 4)]:
        raise RuntimeError("首稿校样应只含 0–4 毫秒的桥")
    if proof_words(both) != [("1:1", "桥", 0, 4), ("2:1", "桥", 4, 8)]:
        raise RuntimeError("次稿校样的两处同字应各有原出现和原声")
    if first["bundle_id"] == both["bundle_id"] or results["receipt"] != first:
        raise RuntimeError("两份校样须独立归档，首稿须可按原件号复领")
    if results["receive"]["bundle_id"] != first["bundle_id"]:
        raise RuntimeError("晚班签收应指向首稿的那一件")


def main(argv=None):
    parser = argparse.ArgumentParser(description="口述史馆同字引文样例")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("example")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", required=True, choices=["127.0.0.1"])
    serve.add_argument("--port", required=True, type=int)
    args = parser.parse_args(argv)
    if args.command == "serve":
        return desk_main(["serve", "--port", str(args.port)])
    steps = json.loads(SAMPLE.read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="oral-citation-") as folder:
        with running_service(Path(folder) / "desk.sqlite3") as origin:
            play_steps(origin, steps)


if __name__ == "__main__":
    main()

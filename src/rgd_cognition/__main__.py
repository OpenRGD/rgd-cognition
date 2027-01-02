"""On-demand offline Foundation and opt-in grounded knowledge entry point."""
from __future__ import annotations
import argparse
import json
import sys
from . import __version__
from .demo import run_replay
from .local_session import LocalSession, add_context_arguments
from .profile_awareness import TOPICS


def main(argv=None) -> int:
    argsv = list(sys.argv[1:] if argv is None else argv)
    # Lazy dispatch: Foundation and status never load knowledge or a provider.
    if argsv[:1] == ["knowledge"]:
        from cog_interactive_playground import main as knowledge_main
        return knowledge_main(argsv[1:])
    if argsv[:1] == ["profile"]:
        from .rgd_context import main as profile_main
        return profile_main(argsv[1:])
    parser = argparse.ArgumentParser(description="COG local read-only candidate; NOT a robot deployment")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="synthetic replay; no real sensors or LLM")
    demo.add_argument("--events", type=int, default=1000)
    status = sub.add_parser("status", help="local runtime/context status; no provider")
    add_context_arguments(status)
    sub.add_parser("knowledge", help="existing reviewed static knowledge playground")
    sub.add_parser("profile", help="existing Core-backed local source inspection")
    chat = sub.add_parser("converse", help="local conversation over the supplied profile; no Qdrant or provider")
    add_context_arguments(chat)
    chat.add_argument("--language", choices=("it", "en"), default="it")
    chat.add_argument("--diagnostics", action="store_true", help="show current reply and evidence receipts")
    self_view = sub.add_parser("self-knowledge", help="local profile declarations and limits")
    add_context_arguments(self_view)
    self_view.add_argument("--topic", choices=TOPICS, default="all")
    self_view.add_argument("--language", choices=("it", "en"), default="it")
    self_view.add_argument("--json", action="store_true", help="local evidence and source commitments")
    args = parser.parse_args(argsv)
    if args.command == "converse":
        from .conversation import Conversation, run_dialogue
        try:
            with LocalSession.from_args(args) as runtime:
                run_dialogue(Conversation(runtime, args.language), diagnostics=args.diagnostics)
            return 0
        except (ValueError, RuntimeError, TypeError, OSError):
            print(json.dumps({"status": "HOLD", "reason": "LOCAL_CONVERSATION_UNAVAILABLE"}))
            return 2
    if args.command == "self-knowledge":
        try:
            with LocalSession.from_args(args) as runtime:
                result = runtime.self_knowledge(args.topic, args.language)
                print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else result["text"])
            return 0
        except ValueError:
            print(json.dumps({"status": "HOLD", "reason": "LOCAL_PROFILE_UNAVAILABLE"}))
            return 2
    if args.command == "status":
        try:
            with LocalSession.from_args(args) as runtime:
                print(json.dumps(runtime.status(), ensure_ascii=False, indent=2))
            return 0
        except ValueError:
            print(json.dumps({"status": "HOLD", "reason": "LOCAL_CONTEXT_UNAVAILABLE"}))
            return 2
    if not 1 <= args.events <= 10000:
        parser.error("--events must be between 1 and 10000")
    print(json.dumps(run_replay(args.events), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

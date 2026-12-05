"""Command line entry point.

  python -m support_agent serve              # review console on http://127.0.0.1:8000
  python -m support_agent process [--all|ID] # run the agent from the terminal
  python -m support_agent mcp                # MCP server over stdio (used by .mcp.json)
  python -m support_agent reset              # restore the demo inbox
"""

from __future__ import annotations

import argparse
import json
import logging


def main() -> None:
    parser = argparse.ArgumentParser(prog="support_agent")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    proc = sub.add_parser("process")
    proc.add_argument("ticket", nargs="?", help="Ticket id, e.g. T-101 (default: all new tickets)")
    sub.add_parser("mcp")
    sub.add_parser("reset")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if args.cmd == "serve":
        import uvicorn

        from .web import create_app

        uvicorn.run(create_app(), host=args.host, port=args.port)
    elif args.cmd == "mcp":
        from .mcp_server import main as mcp_main

        mcp_main()
    elif args.cmd == "reset":
        from .config import get_settings
        from .state import TicketStore

        TicketStore(get_settings().state_dir).reset()
        print("Demo inbox restored.")
    elif args.cmd == "process":
        from .config import get_settings
        from .pipeline import Pipeline

        pipe = Pipeline(get_settings())
        ids = [args.ticket] if args.ticket else [t["id"] for t in pipe.tickets.all() if t["status"] == "new"]
        for ticket_id in ids:
            t = pipe.process(ticket_id)
            d = t.get("decision") or {}
            flags = [f["code"] for f in (t.get("guardrails") or {}).get("flags", [])]
            print(json.dumps({"id": ticket_id, "status": t["status"], "category": d.get("category"),
                              "flags": flags, "error": t.get("error")}))


if __name__ == "__main__":
    main()

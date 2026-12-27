from __future__ import annotations

import logging
import sys

from lasercalc_engine.rpc.server import RpcServer


def main() -> int:
    # CRITICAL: stdout is exclusively reserved for length-prefixed JSON-RPC frames.
    # All diagnostic logs MUST go to stderr only.
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    server = RpcServer(sys.stdin.buffer, sys.stdout.buffer)
    return server.serve_forever()


if __name__ == "__main__":
    raise SystemExit(main())

"""Repository entry point for the router distributed with SDLC."""
if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from skills.sdlc.scripts.model_effort_router import (
    Abstain, choose, encode, evaluate, jev_request, judge, main, number, read_json,
    require, send, text, unique_object, validate,
)

if __name__ == "__main__":
    raise SystemExit(main())

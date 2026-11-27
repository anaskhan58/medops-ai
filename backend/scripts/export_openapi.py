"""Write the API's OpenAPI schema to frontend/openapi.json (no server or DB needed).

Usage (from backend/):  uv run python scripts/export_openapi.py
Then (from frontend/):  npm run gen:api   -> src/lib/api/schema.d.ts

The frontend's TypeScript types are generated from this file, so a backend schema
change that the frontend hasn't picked up shows up as a diff / type error.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402  (creating the engine does not connect)

OUT = Path(__file__).resolve().parents[2] / "frontend" / "openapi.json"


def main() -> None:
    OUT.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(OUT.parents[1])} ({len(app.openapi()['paths'])} paths)")


if __name__ == "__main__":
    main()

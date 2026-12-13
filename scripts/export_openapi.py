"""Export the FastAPI OpenAPI schema as a versioned artifact."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))
sys.path.insert(0, str(ROOT / "packages" / "runtime"))


def export_schema() -> dict:
    from main import app

    return app.openapi()


def main() -> None:
    output = ROOT / "docs" / "api" / "openapi.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(export_schema(), indent=2, sort_keys=True))
    print(output)


if __name__ == "__main__":
    main()

"""Generate Python models from the versioned JSON Schemas.

Run from the repository root:
    python packages/contracts/generate.py
"""

import subprocess
import sys
from pathlib import Path

CONTRACTS = Path(__file__).parent
SCHEMAS = CONTRACTS / "schemas" / "contracts.json"
OUT = CONTRACTS / "python" / "fynryx_contracts" / "generated.py"


def _args() -> list[str]:
    return [
        "--input", str(SCHEMAS),
        "--input-file-type", "jsonschema",
        "--output", str(OUT),
        "--output-model-type", "pydantic_v2.BaseModel",
        "--target-python-version", "3.12",
        "--use-standard-collections",
        "--use-union-operator",
        "--use-title-as-name",
        "--disable-timestamp",
    ]


def main() -> None:
    try:
        import datamodel_code_generator  # noqa: F401
    except ImportError:
        subprocess.run(["uvx", "datamodel-codegen", *_args()], check=True)
    else:
        subprocess.run(
            [sys.executable, "-m", "datamodel_code_generator", *_args()],
            check=True,
        )


if __name__ == "__main__":
    main()

import pathlib
import subprocess
import sys

from fynryx_contracts import generated


def test_generated_python_is_current():
    path = pathlib.Path(generated.__file__)
    before = path.read_bytes()
    subprocess.run([sys.executable, "packages/contracts/generate.py"], check=True)
    assert path.read_bytes() == before

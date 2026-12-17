"""Script entrypoint for the production orchestrator worker.

Implementation lives in ``orchestrator_loop`` so tests can import it unambiguously
without colliding with ``services/agent/worker.py``.
"""

from orchestrator_loop import main

if __name__ == "__main__":
    main()

"""Script entrypoint for the production agent worker.

Implementation lives in ``agent_worker`` so tests can import it unambiguously
without colliding with ``services/orchestrator/worker.py``.
"""

from agent_worker import main

if __name__ == "__main__":
    main()

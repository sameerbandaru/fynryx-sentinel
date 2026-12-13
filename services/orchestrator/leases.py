"""Compatibility re-export; implementation lives in sentinel_runtime."""

from sentinel_runtime.leases import (
    Lease,
    StaleWorkerError,
    claim,
    guarded_write,
    heartbeat,
    reclaim_expired,
)

__all__ = [
    "Lease",
    "StaleWorkerError",
    "claim",
    "guarded_write",
    "heartbeat",
    "reclaim_expired",
]

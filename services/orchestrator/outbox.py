"""Compatibility re-export; implementation lives in sentinel_runtime."""

from sentinel_runtime.outbox import enqueue, publish_pending

__all__ = ["enqueue", "publish_pending"]

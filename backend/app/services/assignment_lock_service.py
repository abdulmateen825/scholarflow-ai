import asyncio

_LOCKS: dict[str, asyncio.Lock] = {}


def assignment_lock(assignment_id: str) -> asyncio.Lock:
    lock = _LOCKS.get(assignment_id)
    if lock is None:
        lock = _LOCKS[assignment_id] = asyncio.Lock()
    return lock

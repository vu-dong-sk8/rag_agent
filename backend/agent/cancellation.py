"""Cancellation checkpoints for chat turns and their blocking provider calls."""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TypeVar


class TurnCancelled(Exception):
    """The client stopped this turn before it could be saved."""


_cancelled: ContextVar[Callable[[], bool] | None] = ContextVar("cancelled_turn", default=None)
_provider_workers = ThreadPoolExecutor(max_workers=8, thread_name_prefix="chat-provider")
T = TypeVar("T")


@contextmanager
def watch_cancellation(cancelled: Callable[[], bool] | None) -> Iterator[None]:
    token = _cancelled.set(cancelled)
    try:
        check_cancelled()
        yield
    finally:
        _cancelled.reset(token)


def check_cancelled() -> None:
    cancelled = _cancelled.get()
    if cancelled is not None and cancelled():
        raise TurnCancelled


def wait_for_provider(request: Callable[[], T]) -> T:
    """Release the chat worker promptly even if the provider is still responding."""
    if _cancelled.get() is None:
        return request()
    check_cancelled()
    future = _provider_workers.submit(request)
    try:
        while True:
            done, _ = wait((future,), timeout=0.15)
            check_cancelled()
            if done:
                return future.result()
    finally:
        future.cancel()

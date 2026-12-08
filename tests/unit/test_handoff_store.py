"""The in-memory handoff store (spec 003 research R5, FR-023, SC-004)."""

import re
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from getnet_assistant.backend.handoffs import Handoff, InMemoryHandoffStore

PROTOCOL = re.compile(r"^HD-\d{6}$")


def test_open_or_get_creates_once():
    store = InMemoryHandoffStore()
    first, created = store.open_or_get("cliente1988", "pt", "Merchant asked for a person.")
    again, created_again = store.open_or_get("cliente1988", "en", "Another summary.")

    assert created is True and created_again is False
    assert again == first
    assert first.status == "open"
    assert first.language == "pt" and first.summary == "Merchant asked for a person."
    assert first.merchant_id == "cliente1988"
    assert len(store.all()) == 1


def test_get_open_before_and_after():
    store = InMemoryHandoffStore()
    assert store.get_open("cliente1988") is None
    handoff, _ = store.open_or_get("cliente1988", "pt", "summary")
    assert store.get_open("cliente1988") == handoff


def test_merchants_are_isolated():
    store = InMemoryHandoffStore()
    first, _ = store.open_or_get("cliente1988", "pt", "a")
    assert store.get_open("cliente2002") is None
    second, created = store.open_or_get("cliente2002", "es", "b")
    assert created is True
    assert second.protocol != first.protocol
    assert store.get_open("cliente1988") == first


def test_protocols_have_the_format_and_are_unique():
    store = InMemoryHandoffStore()
    protocols = [store.open_or_get(f"m{i}", "pt", "s")[0].protocol for i in range(20)]
    assert all(PROTOCOL.match(p) for p in protocols)
    assert len(set(protocols)) == 20


def test_protocols_are_unique_across_stores_in_the_process():
    first, _ = InMemoryHandoffStore().open_or_get("cliente1988", "pt", "s")
    second, _ = InMemoryHandoffStore().open_or_get("cliente1988", "pt", "s")
    assert first.protocol != second.protocol


def test_ten_threads_create_exactly_one_handoff():
    store = InMemoryHandoffStore()
    barrier = Barrier(10)

    def ask(i: int) -> tuple[Handoff, bool]:
        barrier.wait()
        return store.open_or_get("cliente1988", "pt", f"summary {i}")

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(ask, range(10)))

    assert len(store.all()) == 1
    assert sum(created for _, created in results) == 1
    assert len({handoff.protocol for handoff, _ in results}) == 1


def test_summary_over_500_characters_is_rejected_before_storing():
    store = InMemoryHandoffStore()
    with pytest.raises(ValueError, match="500"):
        store.open_or_get("cliente1988", "pt", "x" * 501)
    assert store.all() == []
    handoff, created = store.open_or_get("cliente1988", "pt", "x" * 500)
    assert created and len(handoff.summary) == 500

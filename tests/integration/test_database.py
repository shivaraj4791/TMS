import threading

import pytest
from sqlalchemy import text

from tms.extensions import db
from tms.services import numbering
from tms.services.database import immediate_transaction
from tms.services.errors import ValidationError


def test_sqlite_pragmas_on(app):
    with app.app_context():
        assert db.session.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert db.session.execute(text("PRAGMA journal_mode")).scalar() == "wal"


def test_bill_number_start_and_allocate(app):
    with app.app_context():
        with immediate_transaction():
            numbering.set_start(numbering.BILL, 47328)
        with immediate_transaction():
            first = numbering.allocate(numbering.BILL)
        with immediate_transaction():
            second = numbering.allocate(numbering.BILL)
        assert (first, second) == (47328, 47329)
        assert numbering.peek_next(numbering.BILL) == 47330


def test_rolled_back_allocation_is_not_consumed(app):
    with app.app_context():
        with immediate_transaction():
            numbering.set_start(numbering.BILL, 100)
        with pytest.raises(RuntimeError):
            with immediate_transaction():
                assert numbering.allocate(numbering.BILL) == 100
                raise RuntimeError("save failed")
        with immediate_transaction():
            assert numbering.allocate(numbering.BILL) == 100


def test_start_cannot_go_back_to_used_numbers(app):
    with app.app_context():
        with immediate_transaction():
            numbering.set_start(numbering.BILL, 500)
        with immediate_transaction():
            numbering.allocate(numbering.BILL)  # 500 used
        with pytest.raises(ValidationError, match="501 or higher"):
            with immediate_transaction():
                numbering.set_start(numbering.BILL, 500)
        with immediate_transaction():
            numbering.set_start(numbering.BILL, 900)  # moving forward is allowed
        assert numbering.peek_next(numbering.BILL) == 900


@pytest.mark.parametrize("bad", [0, -1, True, 10**10])
def test_start_must_be_valid(app, bad):
    with app.app_context(), pytest.raises(ValidationError):
        numbering.set_start(numbering.BILL, bad)


def test_concurrent_allocation_is_unique_and_sequential(app):
    with app.app_context():
        with immediate_transaction():
            numbering.set_start(numbering.BILL, 1)
    results, errors = [], []

    def worker():
        try:
            with app.app_context():
                for _ in range(10):
                    with immediate_transaction():
                        results.append(numbering.allocate(numbering.BILL))
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert sorted(results) == list(range(1, 81))


def test_format_number():
    assert numbering.format_number(42, min_digits=5) == "00042"
    assert numbering.format_number(47328, prefix="MT-", min_digits=5) == "MT-47328"


def test_immediate_transaction_takes_write_lock_first(app):
    from sqlalchemy import event
    seen = []
    with app.app_context():
        engine = db.engine

        def capture(conn, cursor, statement, *args):
            seen.append(statement)
        event.listen(engine, "before_cursor_execute", capture)
        try:
            with immediate_transaction():
                numbering.set_start(numbering.BILL, 7)
        finally:
            event.remove(engine, "before_cursor_execute", capture)
    assert seen[0] == "BEGIN IMMEDIATE"

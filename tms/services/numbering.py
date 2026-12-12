"""Sequential numbers (bill numbers, customer codes). Never reused, never lowered."""

from sqlalchemy import select, text

from ..extensions import db
from ..models import NumberSequence
from .errors import ValidationError

BILL = "bill"
CUSTOMER = "customer"


def get_sequence(name: str) -> NumberSequence | None:
    return db.session.execute(select(NumberSequence).filter_by(name=name)).scalar_one_or_none()


def peek_next(name: str) -> int | None:
    seq = get_sequence(name)
    return seq.next_value if seq else None


def set_start(name: str, start: int) -> NumberSequence:
    """Set the next number to issue. Must be above every number already issued.

    Call inside a transaction; does not commit.
    """
    if not isinstance(start, int) or isinstance(start, bool) or start < 1:
        raise ValidationError("The starting number must be a whole number of 1 or more.")
    if start > 999_999_999:
        raise ValidationError("The starting number is too large.")
    seq = get_sequence(name)
    if seq is None:
        seq = NumberSequence(name=name, next_value=start)
        db.session.add(seq)
        return seq
    if seq.last_issued is not None and start <= seq.last_issued:
        raise ValidationError(
            f"Number {seq.last_issued} has already been used. "
            f"The next number must be {seq.last_issued + 1} or higher."
        )
    seq.next_value = start
    return seq


def allocate(name: str) -> int:
    """Consume and return the next number. Must run inside immediate_transaction().

    A single UPDATE ... RETURNING statement, so the read and increment are atomic.
    If the surrounding transaction rolls back, the number is not consumed; once it
    commits, the number is used for ever (even if the bill is later cancelled).
    """
    row = db.session.execute(
        text(
            "UPDATE number_sequences SET last_issued = next_value, next_value = next_value + 1, "
            "updated_at = CURRENT_TIMESTAMP WHERE name = :name RETURNING last_issued"
        ),
        {"name": name},
    ).first()
    if row is None:
        raise ValidationError(f"Numbering for '{name}' has not been set up.")
    return int(row[0])


def format_number(value: int, *, prefix: str = "", min_digits: int = 1) -> str:
    return f"{prefix}{value:0{max(1, min_digits)}d}"

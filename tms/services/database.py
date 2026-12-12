"""SQLite connection setup: pragmas on every connection, explicit BEGIN control.

pysqlite's own implicit transaction handling is disabled so that SQLAlchemy emits
BEGIN itself. A transaction that allocates numbers is started with BEGIN IMMEDIATE
(see immediate_transaction) so two simultaneous saves cannot both read a stale counter.
"""

import sqlite3
from contextlib import contextmanager

from sqlalchemy import event
from sqlalchemy.engine import Engine

from ..extensions import db

IMMEDIATE_OPTION = "tms_sqlite_immediate"


@event.listens_for(Engine, "connect")
def _sqlite_on_connect(dbapi_connection, _record):
    if not isinstance(dbapi_connection, sqlite3.Connection):
        return
    dbapi_connection.isolation_level = None  # let SQLAlchemy emit BEGIN
    cur = dbapi_connection.cursor()
    cur.execute("PRAGMA foreign_keys = ON")
    cur.execute("PRAGMA busy_timeout = 10000")
    cur.execute("PRAGMA journal_mode = WAL")
    cur.execute("PRAGMA synchronous = NORMAL")
    cur.close()


@event.listens_for(Engine, "begin")
def _sqlite_on_begin(conn):
    if conn.dialect.name != "sqlite":
        return
    immediate = conn.get_execution_options().get(IMMEDIATE_OPTION, False)
    conn.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")


@contextmanager
def immediate_transaction():
    """Run a write transaction that takes SQLite's write lock up front.

    Commits on success, rolls back on any exception.
    """
    session = db.session()
    if session.in_transaction():
        session.commit()  # end any read transaction opened earlier in the request
    session.connection(execution_options={IMMEDIATE_OPTION: True})
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise

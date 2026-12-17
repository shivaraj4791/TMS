"""Backup and restore of the database and the uploads folder.

A backup is one zip file in instance/backups:
  tms.db           consistent copy made with SQLite's online backup API
  uploads/...      every stored photo/document (when any exist)
  manifest.json    app/schema version, row counts and SHA-256 of every file

Restore checks the manifest and hashes, opens the database copy and runs
PRAGMA integrity_check, makes a safety backup of the current data, then copies
the backup into the live database with SQLite's backup API.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from flask import current_app

from ..extensions import db
from . import audit
from .errors import ValidationError

NAME_RE = re.compile(r"^tms-backup-\d{8}-\d{6}(-[a-z]+)*\.zip$")
COUNT_TABLES = ("customers", "bills", "bill_items", "orders", "payments", "customer_measurement_profiles",
                "measurement_snapshots", "users")


def instance_dir() -> Path:
    return Path(current_app.instance_path)


def backup_dir() -> Path:
    folder = instance_dir() / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def uploads_dir() -> Path:
    return instance_dir() / "uploads"


def db_path() -> Path:
    return Path(db.engine.url.database)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _counts(conn: sqlite3.Connection) -> dict:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in COUNT_TABLES}  # noqa: S608


def _schema_version(conn: sqlite3.Connection) -> str | None:
    row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    return row[0] if row else None


def create_backup(user_id: int | None, *, tag: str = "") -> Path:
    """Write a new backup zip and return its path."""
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    name = f"tms-backup-{stamp}{'-' + tag if tag else ''}.zip"
    target = backup_dir() / name
    if target.exists():
        raise ValidationError("A backup was made a moment ago. Wait a second and try again.")
    db.session.commit()
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "tms.db"
        src = sqlite3.connect(db_path())
        dst = sqlite3.connect(copy)
        try:
            src.backup(dst)
            counts, schema = _counts(dst), _schema_version(dst)
        finally:
            dst.close()
            src.close()
        files = {"tms.db": _sha256(copy)}
        upload_files = sorted(p for p in uploads_dir().rglob("*") if p.is_file()) if uploads_dir().exists() else []
        for p in upload_files:
            files["uploads/" + p.relative_to(uploads_dir()).as_posix()] = _sha256(p)
        manifest = {"app": "markandeya-tms", "format": 1, "created_utc": stamp, "schema": schema,
                    "counts": counts, "files": files}
        partial = target.with_suffix(".part")
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(copy, "tms.db")
            for p in upload_files:
                zf.write(p, "uploads/" + p.relative_to(uploads_dir()).as_posix())
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        partial.replace(target)
    audit.record(user_id, "backup.create", details={"file": name, "counts": counts})
    db.session.commit()
    return target


def list_backups() -> list[dict]:
    out = []
    for p in sorted(backup_dir().glob("tms-backup-*.zip"), reverse=True):
        if NAME_RE.match(p.name):
            out.append({"name": p.name, "size": p.stat().st_size,
                        "modified": datetime.fromtimestamp(p.stat().st_mtime, UTC)})
    return out


def resolve(name: str) -> Path:
    """Only plain backup file names inside the backup folder (no paths)."""
    if not NAME_RE.match(name or ""):
        raise ValidationError("That is not a backup file.")
    path = (backup_dir() / name).resolve()
    if path.parent != backup_dir().resolve() or not path.is_file():
        raise ValidationError("That backup file was not found.")
    return path


def verify(path: Path, workdir: Path) -> dict:
    """Extract safely into workdir and check every hash and the database. Returns the manifest."""
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ValidationError("The backup file is damaged (not a valid zip).") from None
    with zf:
        try:
            manifest = json.loads(zf.read("manifest.json"))
        except (KeyError, ValueError):
            raise ValidationError("The backup has no valid manifest.") from None
        if manifest.get("app") != "markandeya-tms" or "tms.db" not in manifest.get("files", {}):
            raise ValidationError("This is not a backup made by this app.")
        names = set(zf.namelist()) - {"manifest.json"}
        if names != set(manifest["files"]):
            raise ValidationError("The backup's files do not match its manifest.")
        for name, expected in manifest["files"].items():
            pp = PurePosixPath(name)
            if pp.is_absolute() or ".." in pp.parts or (name != "tms.db" and pp.parts[0] != "uploads"):
                raise ValidationError("The backup contains an unsafe file path.")
            out = workdir.joinpath(*pp.parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(name) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
            if _sha256(out) != expected:
                raise ValidationError(f"The backup is damaged: {name} does not match its checksum.")
    conn = sqlite3.connect(workdir / "tms.db")
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValidationError("The database inside the backup failed its integrity check.")
        if _counts(conn) != manifest["counts"]:
            raise ValidationError("The backup's record counts do not match its manifest.")
        current_schema = _schema_version_live()
        if manifest.get("schema") != current_schema:
            raise ValidationError("This backup was made with a different app version and cannot be restored here.")
    finally:
        conn.close()
    return manifest


def _schema_version_live() -> str | None:
    return db.session.execute(db.text("SELECT version_num FROM alembic_version")).scalar()


def restore(name: str, user_id: int) -> dict:
    """Restore a verified backup over the current data, after making a safety backup."""
    path = resolve(name)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        manifest = verify(path, work)
        safety = create_backup(user_id, tag="before-restore")
        db.session.commit()  # release this session's connection; objects reload from the restored data
        db.engine.dispose()
        src = sqlite3.connect(work / "tms.db")
        dst = sqlite3.connect(db_path(), timeout=30)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        db.engine.dispose()
        db.session.expire_all()
        restored_uploads = work / "uploads"
        if uploads_dir().exists():
            shutil.rmtree(uploads_dir())
        if restored_uploads.exists():
            shutil.copytree(restored_uploads, uploads_dir())
    audit.record(user_id, "backup.restore", details={"file": name, "safety_backup": safety.name,
                                                      "counts": manifest["counts"]})
    db.session.commit()
    return manifest


def prune(keep: int) -> list[str]:
    """Delete the oldest automatic backups beyond `keep`. Manual and safety backups are kept."""
    auto = [b for b in list_backups() if b["name"].endswith("-auto.zip")]
    removed = []
    for b in auto[keep:]:
        (backup_dir() / b["name"]).unlink()
        removed.append(b["name"])
    return removed


def daily_backup_if_due(keep: int) -> Path | None:
    """One automatic backup per day (shop time zone not needed: one per UTC day is enough)."""
    today = datetime.now(UTC).strftime("%Y%m%d")
    if any(b["name"].startswith(f"tms-backup-{today}-") and b["name"].endswith("-auto.zip")
           for b in list_backups()):
        return None
    path = create_backup(None, tag="auto")
    prune(keep)
    return path

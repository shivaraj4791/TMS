"""The customer Android app file (APK) the shop QR hands out. Uploaded by the owner, checked, kept
outside static/ and served from one fixed path."""

from __future__ import annotations

import hashlib
import io
import json
import os
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from flask import current_app

from . import audit
from .errors import ValidationError

MAX_BYTES = 20 * 1024 * 1024


def _folder() -> Path:
    return Path(current_app.instance_path) / "customer-app"


def apk_path() -> Path:
    return _folder() / "customer-app.apk"


@dataclass
class AppInfo:
    size: int
    sha256: str
    uploaded_at: str
    filename: str


def info() -> AppInfo | None:
    meta = _folder() / "customer-app.json"
    if not apk_path().is_file() or not meta.is_file():
        return None
    return AppInfo(**json.loads(meta.read_text(encoding="utf-8")))


def save_upload(data: bytes, filename: str, user_id: int) -> AppInfo:
    """Accept only a real Android package: .apk name, size limit, ZIP signature, manifest + code inside."""
    if not filename.lower().endswith(".apk"):
        raise ValidationError("Choose the app file ending in .apk.")
    if not data:
        raise ValidationError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ValidationError("The app file is larger than 20 MB.")
    if not data.startswith(b"PK\x03\x04"):
        raise ValidationError("This is not an Android app file.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
            if "AndroidManifest.xml" not in names or not any(n.startswith("classes") and n.endswith(".dex") for n in names):
                raise ValidationError("This is not an Android app file.")
    except zipfile.BadZipFile as exc:
        raise ValidationError("This is not an Android app file.") from exc
    folder = _folder()
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "upload.tmp"
    tmp.write_bytes(data)
    os.replace(tmp, apk_path())
    meta = AppInfo(size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                   uploaded_at=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"), filename=Path(filename).name[:100])
    (folder / "customer-app.json").write_text(json.dumps(meta.__dict__), encoding="utf-8")
    audit.record(user_id, "customer_app.uploaded", None, None, {"size": meta.size, "sha256": meta.sha256})
    return meta


def remove(user_id: int) -> None:
    for name in ("customer-app.apk", "customer-app.json"):
        (_folder() / name).unlink(missing_ok=True)
    audit.record(user_id, "customer_app.removed")

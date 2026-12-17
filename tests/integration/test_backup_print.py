import json
import zipfile

import pytest

from tms.extensions import db
from tms.models import Bill, Customer
from tms.services import backup
from tms.services.errors import ValidationError

from ..factories import make_customer
from .test_quick_bill import gid, make_bill, mid


def seed(app):
    with app.app_context():
        bill = make_bill(full_name="Test Backup", **{f"qty_{gid('Shirt')}": "2", f"amount_{gid('Shirt')}": "800",
                                                    "advance": "300", "method_id": str(mid())})
        db.session.commit()
        return bill.id


def test_backup_contains_database_photos_and_manifest(setup_done):
    seed(setup_done)
    with setup_done.app_context():
        photo = backup.uploads_dir() / "2026" / "12" / "test-photo.jpg"
        photo.parent.mkdir(parents=True)
        photo.write_bytes(b"fake image bytes")
        path = backup.create_backup(1)
        with zipfile.ZipFile(path) as zf:
            manifest = json.loads(zf.read("manifest.json"))
            assert set(zf.namelist()) == {"tms.db", "uploads/2026/12/test-photo.jpg", "manifest.json"}
        assert manifest["counts"]["bills"] == 1 and manifest["counts"]["customers"] == 1
        assert manifest["schema"]


def test_restore_brings_back_records_and_photos(setup_done):
    seed(setup_done)
    with setup_done.app_context():
        photo = backup.uploads_dir() / "a.jpg"
        photo.parent.mkdir(parents=True, exist_ok=True)
        photo.write_bytes(b"original photo")
        name = backup.create_backup(1).name
        # later changes that the restore must undo
        make_customer("Test Later", "9000000099")
        db.session.commit()
        photo.write_bytes(b"changed photo")
        (backup.uploads_dir() / "new.jpg").write_bytes(b"added later")
        manifest = backup.restore(name, 1)
        assert manifest["counts"]["customers"] == 1
    with setup_done.app_context():
        names = [c.full_name for c in db.session.execute(db.select(Customer)).scalars()]
        assert names == ["Test Backup"]
        bill = db.session.execute(db.select(Bill)).scalar_one()
        assert bill.bill_no == "47328" and bill.paid_paise == 30000 and bill.items[0].quantity == 2
        assert (backup.uploads_dir() / "a.jpg").read_bytes() == b"original photo"
        assert not (backup.uploads_dir() / "new.jpg").exists()
        assert any("before-restore" in b["name"] for b in backup.list_backups())  # safety copy made


def test_damaged_backup_refused_and_nothing_changes(setup_done):
    seed(setup_done)
    with setup_done.app_context():
        path = backup.create_backup(1)
        bad = path.with_name(path.name.replace(".zip", "-bad.zip"))
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(bad, "w") as dst:
            for n in src.namelist():
                data = src.read(n)
                dst.writestr(n, data + b"x" if n == "tms.db" else data)
        bad.rename(path.with_name(path.name.replace(".zip", "-test.zip")))
        with pytest.raises(ValidationError, match="damaged"):
            backup.restore(path.name.replace(".zip", "-test.zip"), 1)
        assert db.session.execute(db.select(db.func.count(Bill.id))).scalar() == 1


@pytest.mark.parametrize("name", ["../tms.db", "tms.db", "x.zip", "tms-backup-20261217-000000.zip/../a"])
def test_resolve_rejects_paths(setup_done, name):
    with setup_done.app_context(), pytest.raises(ValidationError):
        backup.resolve(name)


def test_daily_backup_once_and_prune(setup_done):
    with setup_done.app_context():
        assert backup.daily_backup_if_due(3) is not None
        assert backup.daily_backup_if_due(3) is None
        for i in range(5):
            (backup.backup_dir() / f"tms-backup-2026010{i}-000000-auto.zip").write_bytes(b"x")
        (backup.backup_dir() / "tms-backup-20250101-000000.zip").write_bytes(b"x")  # manual: kept
        removed = backup.prune(3)
        assert len(removed) == 3 and (backup.backup_dir() / "tms-backup-20250101-000000.zip").exists()


def test_backup_pages_owner_only_and_restore_needs_typed_confirm(owner_client, staff_client, setup_done):
    seed(setup_done)
    assert staff_client.get("/settings/backup").status_code == 403
    assert owner_client.post("/settings/backup").status_code == 302
    with setup_done.app_context():
        name = backup.list_backups()[0]["name"]
    assert owner_client.get(f"/settings/backup/download/{name}").headers["Content-Type"] == "application/zip"
    assert owner_client.get("/settings/backup/download/..%2Ftms.db").status_code == 404
    assert staff_client.post("/settings/backup/restore", data={"name": name, "confirm": "RESTORE"}).status_code == 403
    page = owner_client.post("/settings/backup/restore", data={"name": name, "confirm": "no"},
                             follow_redirects=True).get_data(as_text=True)
    assert "Type RESTORE" in page
    page = owner_client.post("/settings/backup/restore", data={"name": name, "confirm": "RESTORE"},
                             follow_redirects=True).get_data(as_text=True)
    assert "Restored" in page and "1 bills" in page


def test_printed_bill_matches_paper_layout(owner_client, setup_done):
    bill_id = seed(setup_done)
    page = owner_client.get(f"/bills/{bill_id}/print").get_data(as_text=True)
    for text in ("Prop : Markandeya", "CASH BILL", "Ph : 7093044897, 7013918953", "MARKANDEYA", "TAILORS",
                 "Akshara Colony", "47328", "Test Backup", "We make a latest fashions", "Pant", "Sherwani",
                 "2 ×", "800", "Advance", "SUNDAY HOLIDAY", "10.00 AM to 8.00 PM", "8.00 PM",
                 "30 రోజుల", "Thank you !", "Signature"):
        assert text in page, text
    assert 'data-testid="print-balance">500<' in page

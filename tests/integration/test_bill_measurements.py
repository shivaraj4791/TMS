"""Measurements for each dress on a bill: locked copies, optional profile update, slips."""

import json

import pytest

from tms.extensions import db
from tms.models import AuditEvent, MeasurementSnapshot
from tms.services import billing, measurements, orders
from tms.services.database import immediate_transaction
from tms.services.errors import ValidationError

from .test_quick_bill import gid, make_bill


def pant_bill():
    return make_bill(**{f"qty_{gid('Pant')}": "2", f"qty_{gid('Shirt')}": "1"})


def item(bill, name):
    return next(i for i in bill.items if i.garment_type.name == name)


def test_typed_measurements_lock_copy_and_update_profile(setup_done):
    with setup_done.app_context():
        bill = pant_bill()
        pant = item(bill, "Pant")
        with immediate_transaction():
            billing.measure_item(bill, pant, {"seq_pant": "38 - 36¼ - (27)", "design_notes": "Two pleats"}, 1,
                                 update_profile=True)
        snap = db.session.get(MeasurementSnapshot, pant.snapshot_id)
        assert [v.value_text for v in snap.values] == ["38", "36¼", "(27)"]
        assert snap.values[2].marker == "circled" and snap.design_notes == "Two pleats"
        profile = measurements.latest_profile(bill.customer_id, gid("Pant"))
        assert profile.version == 1 and snap.source_profile_id == profile.id

        # A later profile change never touches the bill's copy.
        with immediate_transaction():
            measurements.save_profile(bill.customer, pant.garment_type, {"seq_pant": "40 - 37"}, 1)
        db.session.expire_all()
        snap = db.session.get(MeasurementSnapshot, pant.snapshot_id)
        assert [v.value_text for v in snap.values] == ["38", "36¼", "(27)"]
        assert measurements.latest_profile(bill.customer_id, gid("Pant")).version == 2


def test_typed_without_profile_update_keeps_profile(setup_done):
    with setup_done.app_context():
        bill = pant_bill()
        shirt = item(bill, "Shirt")
        with immediate_transaction():
            billing.measure_item(bill, shirt, {"shirt_1": "43", "shirt_2": "18½"}, 1, update_profile=False)
        assert shirt.snapshot_id is not None
        assert measurements.latest_profile(bill.customer_id, gid("Shirt")) is None
        with pytest.raises(ValidationError, match="at least one"):
            billing.measure_item(bill, shirt, {}, 1, update_profile=False)


def test_use_saved_copies_latest_profile_and_errors_when_none(setup_done):
    with setup_done.app_context():
        bill = pant_bill()
        pant = item(bill, "Pant")
        with pytest.raises(ValidationError, match="No saved Pant"):
            billing.use_saved_measurements(bill, pant, 1)
        with immediate_transaction():
            measurements.save_profile(bill.customer, pant.garment_type, {"pant_1": "34", "pant_2": "40"}, 1)
        with immediate_transaction():
            billing.use_saved_measurements(bill, pant, 1)
        snap = db.session.get(MeasurementSnapshot, pant.snapshot_id)
        assert [v.value_text for v in snap.values] == ["34", "40"]
        ev = db.session.execute(db.select(AuditEvent).filter_by(action="bill.measurements")).scalars().all()
        assert ev and json.loads(ev[-1].details_json)["how"] == "saved"


def test_replacing_keeps_old_snapshot_and_is_audited(setup_done):
    with setup_done.app_context():
        bill = pant_bill()
        pant = item(bill, "Pant")
        with immediate_transaction():
            billing.measure_item(bill, pant, {"pant_1": "34"}, 1, update_profile=False)
        first = pant.snapshot_id
        with immediate_transaction():
            billing.measure_item(bill, pant, {"pant_1": "35"}, 1, update_profile=False)
        assert pant.snapshot_id != first and db.session.get(MeasurementSnapshot, first) is not None
        last = db.session.execute(db.select(AuditEvent).filter_by(action="bill.measurements")
                                  .order_by(AuditEvent.id.desc())).scalars().first()
        assert json.loads(last.details_json)["replaced"] == first


def test_blocked_on_delivered_or_cancelled_or_wrong_item(setup_done):
    with setup_done.app_context():
        a, b = pant_bill(), pant_bill()
        with pytest.raises(ValidationError, match="not on this bill"):
            billing.measure_item(a, item(b, "Pant"), {"pant_1": "34"}, 1, update_profile=False)
        with immediate_transaction():
            for s in ("ready", "delivered"):
                orders.change_status(a.order, s, 1)
        db.session.expire_all()
        with pytest.raises(ValidationError, match="delivered"):
            billing.measure_item(a, item(a, "Pant"), {"pant_1": "34"}, 1, update_profile=False)
        with immediate_transaction():
            billing.cancel_bill(b, "Test", 1)
        with pytest.raises(ValidationError, match="cancelled"):
            billing.measure_item(b, item(b, "Pant"), {"pant_1": "34"}, 1, update_profile=False)


def test_pages_render_and_slips_show_bill_number(setup_done, staff_client):
    with setup_done.app_context():
        bill = pant_bill()
        bill_id, pant_id, shirt_id, no = bill.id, item(bill, "Pant").id, item(bill, "Shirt").id, bill.bill_no
    page = staff_client.get(f"/bills/{bill_id}")
    assert b"Add measurements" in page.data and b"Print Pant / Shirt slips" not in page.data
    assert staff_client.get(f"/bills/{bill_id}/dress/{pant_id}/measurements").status_code == 200
    bad = staff_client.post(f"/bills/{bill_id}/dress/{pant_id}/measurements", data={"seq_pant": "38 - abc"})
    assert bad.status_code == 400
    r = staff_client.post(f"/bills/{bill_id}/dress/{pant_id}/measurements",
                          data={"seq_pant": "38 - 36¼ - (27)", "update_profile": "1"})
    assert r.status_code == 302
    r = staff_client.post(f"/bills/{bill_id}/dress/{shirt_id}/use-saved", follow_redirects=True)
    assert b"No saved Shirt" in r.data
    page = staff_client.get(f"/bills/{bill_id}").get_data(as_text=True)
    assert "36¼" in page and "Change measurements" in page and "Print Pant / Shirt slips" in page
    slips = staff_client.get(f"/bills/{bill_id}/slips").get_data(as_text=True)
    assert slips.count(no) >= 2 and "36¼" in slips and "PANT" in slips
    assert staff_client.get(f"/bills/{bill_id}/dress/999999/measurements").status_code == 404

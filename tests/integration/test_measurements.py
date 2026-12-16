import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from tms.extensions import db
from tms.models import MeasurementSnapshot, MeasurementTemplateField, ProfileValue
from tms.services import measurements as m
from tms.services.errors import ValidationError

from ..factories import garment, make_customer


def vals(record):
    return [(v.section, v.label, v.value_text, v.value_decimal, v.marker) for v in record.values]


def test_default_positions_are_generic_names(setup_done):
    with setup_done.app_context():
        pant, shirt = m.template_fields("pant"), m.template_fields("shirt")
        assert [f.display_label for f in pant[:2]] == ["Pant 1", "Pant 2"]
        assert len(pant) == 8 and len(shirt) == 16
        assert all(f.label is None for f in pant + shirt)


def test_add_shirt_measurements(setup_done):
    with setup_done.app_context():
        c = make_customer()
        p = m.save_profile(c, garment("Shirt"), {"seq_shirt": "43, 18½, 24½, 15½c", "design_notes": "Test collar"}, 1)
        db.session.commit()
        assert vals(p) == [("shirt", "Shirt 1", "43", "43", None), ("shirt", "Shirt 2", "18½", "18.5", None),
                           ("shirt", "Shirt 3", "24½", "24.5", None), ("shirt", "Shirt 4", "15½c", "15.5", "c")]
        assert p.version == 1 and p.is_latest and p.unit == "inch" and p.design_notes == "Test collar"


def test_add_pant_measurements_keeps_circled_value(setup_done):
    with setup_done.app_context():
        c = make_customer()
        p = m.save_profile(c, garment("Pant"), {"seq_pant": "38 - 36¼ - 41½ - (27)", "pant_5": "26½"}, 1)
        db.session.commit()
        assert [(v.label, v.value_decimal, v.marker) for v in p.values] == [
            ("Pant 1", "38", None), ("Pant 2", "36.25", None), ("Pant 3", "41.5", None),
            ("Pant 4", "27", "circled"), ("Pant 5", "26.5", None)]


def test_shirt_and_pant_never_mixed(setup_done):
    """A Pant form cannot receive Shirt values, and Safari keeps each slip separate."""
    with setup_done.app_context():
        c = make_customer()
        p = m.save_profile(c, garment("Pant"), {"seq_pant": "38", "seq_shirt": "43", "shirt_1": "43"}, 1)
        assert {v.section for v in p.values} == {"pant"}
        s = m.save_profile(c, garment("Safari"), {"seq_pant": "38, 36", "seq_shirt": "43"}, 1)
        assert [(v.section, v.field_key) for v in s.values] == [
            ("pant", "pant_1"), ("pant", "pant_2"), ("shirt", "shirt_1")]


def test_conflicting_box_and_quick_line_is_not_guessed(setup_done):
    with setup_done.app_context():
        c = make_customer()
        with pytest.raises(ValidationError, match="box says 39 but the quick line says 38"):
            m.save_profile(c, garment("Pant"), {"seq_pant": "38", "pant_1": "39"}, 1)
        same = m.save_profile(c, garment("Pant"), {"seq_pant": "38½", "pant_1": "38 1/2"}, 1)
        assert same.values[0].value_decimal == "38.5"


def test_too_many_values_and_bad_values_rejected(setup_done):
    with setup_done.app_context():
        c = make_customer()
        with pytest.raises(ValidationError, match="has 9 values but the Pant slip has 8"):
            m.save_profile(c, garment("Pant"), {"seq_pant": "1-2-3-4-5-6-7-8-9"}, 1)
        with pytest.raises(ValidationError, match="not a measurement"):
            m.save_profile(c, garment("Pant"), {"pant_1": "abc"}, 1)
        with pytest.raises(ValidationError, match="at least one"):
            m.save_profile(c, garment("Pant"), {}, 1)


def test_retrieve_previous_and_update_latest_keeps_history(setup_done):
    with setup_done.app_context():
        c = make_customer()
        pant = garment("Pant")
        v1 = m.save_profile(c, pant, {"seq_pant": "38-36"}, 1)
        db.session.commit()
        assert m.form_prefill(m.latest_profile(c.id, pant.id))["pant_1"] == "38"
        v2 = m.save_profile(c, pant, {"seq_pant": "39-36½"}, 1)
        db.session.commit()
        latest = m.latest_profile(c.id, pant.id)
        assert latest.id == v2.id and latest.version == 2
        db.session.refresh(v1)
        assert v1.is_latest is False
        assert [v.value_text for v in v1.values] == ["38", "36"]  # history unchanged
        assert [p.version for p in m.profile_history(c.id, pant.id)] == [2, 1]


def test_historical_snapshot_never_changes(setup_done):
    """MANDATORY: updating a customer's latest measurements must not alter an old bill's snapshot."""
    with setup_done.app_context():
        c = make_customer()
        shirt = garment("Shirt")
        v1 = m.save_profile(c, shirt, {"seq_shirt": "43, 18½, 24½", "design_notes": "Test pocket"}, 1)
        snap = m.snapshot_from_profile(v1, 1)
        db.session.commit()
        before = vals(snap) + [snap.design_notes, snap.measured_on]

        # customer returns: measurements updated, and a position is renamed
        m.save_profile(c, shirt, {"seq_shirt": "45, 19, 25", "design_notes": "Test new style"}, 1)
        field = db.session.execute(db.select(MeasurementTemplateField).filter_by(field_key="shirt_1")).scalar_one()
        m.update_template_field(field.id, "Test Chest", "", True, 1)
        db.session.commit()

        db.session.expire_all()
        again = db.session.get(MeasurementSnapshot, snap.id)
        assert vals(again) + [again.design_notes, again.measured_on] == before
        assert again.values[0].label == "Shirt 1"  # old record keeps the label it was saved with


@pytest.mark.parametrize("sql", [
    "UPDATE snapshot_values SET value_text = '99'",
    "DELETE FROM snapshot_values",
    "UPDATE measurement_snapshots SET notes = 'changed'",
    "DELETE FROM measurement_snapshots",
    "UPDATE profile_values SET value_decimal = '1'",
    "DELETE FROM profile_values",
    "UPDATE customer_measurement_profiles SET measured_on = '2000-01-01'",
    "DELETE FROM customer_measurement_profiles",
])
def test_database_refuses_to_change_history(setup_done, sql):
    with setup_done.app_context():
        c = make_customer()
        p = m.save_profile(c, garment("Pant"), {"seq_pant": "38-36"}, 1)
        m.snapshot_from_profile(p, 1)
        db.session.commit()
        with pytest.raises(DatabaseError, match="permanent|cannot be"):
            db.session.execute(text(sql))
        db.session.rollback()
        assert db.session.execute(db.select(db.func.count(ProfileValue.id))).scalar() == 2


def test_snapshot_from_form_for_billing(setup_done):
    with setup_done.app_context():
        c = make_customer()
        snap = m.snapshot_from_form(c, garment("Lalachi"), {"seq_shirt": "40, 17", "seq_pant": "36"}, 1)
        db.session.commit()
        assert [(v.section, v.value_text) for v in snap.values] == [("pant", "36"), ("shirt", "40"), ("shirt", "17")]


def test_rename_and_add_positions_in_settings(owner_client, staff_client, setup_done):
    with setup_done.app_context():
        f = db.session.execute(db.select(MeasurementTemplateField).filter_by(field_key="pant_1")).scalar_one()
        fid = f.id
    assert staff_client.get("/settings/measurement-slips").status_code == 403
    resp = owner_client.post("/settings/measurement-slips", data={"field_id": fid, "label": "Test Length",
                                                                  "label_te": "", "is_active": "1"})
    assert resp.status_code == 302
    assert owner_client.post("/settings/measurement-slips", data={"action": "add", "section": "pant",
                                                                  "label": ""}).status_code == 302
    with setup_done.app_context():
        pant = m.template_fields("pant")
        assert pant[0].display_label == "Test Length" and pant[-1].display_label == "Pant 9"


def test_measurement_pages_end_to_end(staff_client, setup_done):
    with setup_done.app_context():
        c = make_customer()
        cid, gid = c.id, garment("Pant").id
    url = f"/measurements/customer/{cid}/garment/{gid}/new"
    assert b"Quick entry" in staff_client.get(url).data
    resp = staff_client.post(url, data={"seq_pant": "38 - 36¼ - (27)", "design_notes": "Test belt loops"})
    assert resp.status_code == 302
    page = staff_client.get(f"/customers/{cid}").get_data(as_text=True)
    assert "36¼" in page and "Test belt loops" in page and "circled" in page
    resp = staff_client.post(url, data={"pant_1": "abc"})
    assert resp.status_code == 400 and b"not a measurement" in resp.data
    prefill = staff_client.get(url + "?from=previous").get_data(as_text=True)
    assert 'value="36¼"' in prefill and "Before: 36¼" in prefill
    staff_client.post(url, data={"seq_pant": "39"})
    history = staff_client.get(f"/measurements/customer/{cid}/garment/{gid}/history").get_data(as_text=True)
    assert "Version 2" in history and "Version 1" in history and "36¼" in history
    with setup_done.app_context():
        pid = m.latest_profile(cid, gid).id
    slip = staff_client.get(f"/measurements/{pid}/print").get_data(as_text=True)
    assert "PANT :" in slip and "39" in slip
    assert b"Recently measured" in staff_client.get("/measurements/").data

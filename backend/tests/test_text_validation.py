"""Free-text fields reject control characters (Task 8 audit).

PostgreSQL cannot store NUL in text columns; such input must be a 422, never
reach the database (where it would surface as a 503)."""

import pytest

from app.core.text import reject_control_chars

FUTURE = "2030-01-02T08:00:00+07:00"


@pytest.mark.parametrize("bad", ["a\x00b", "\x00", "bell\x07", "esc\x1b[0m", "del\x7f"])
def test_vehicle_text_fields_reject_control_chars(dev_client, bad):
    for field in ("display_name", "make", "model"):
        body = {"display_name": "Xe", "fuel_type": "GASOLINE"} | {field: bad}
        r = dev_client.post("/api/vehicles", json=body)
        assert r.status_code == 422, (field, r.text)
        assert "control characters" in r.text
    vid = dev_client.post(
        "/api/vehicles", json={"display_name": "Xe", "fuel_type": "GASOLINE"}
    ).json()["id"]
    assert dev_client.patch(f"/api/vehicles/{vid}", json={"display_name": bad}).status_code == 422
    assert dev_client.get(f"/api/vehicles/{vid}").json()["display_name"] == "Xe"


@pytest.mark.parametrize("bad", ["a\x00b", "bell\x07", "del\x7f"])
def test_reminder_text_fields_reject_control_chars(dev_client, bad):
    for field in ("title", "description"):
        body = {"title": "Nhắc", "remind_at": FUTURE} | {field: bad}
        r = dev_client.post("/api/reminders", json=body)
        assert r.status_code == 422, (field, r.text)
    rid = dev_client.post("/api/reminders", json={"title": "Nhắc", "remind_at": FUTURE}).json()[
        "id"
    ]
    assert dev_client.patch(f"/api/reminders/{rid}", json={"title": bad}).status_code == 422
    assert dev_client.patch(f"/api/reminders/{rid}", json={"description": bad}).status_code == 422


def test_tabs_newlines_and_vietnamese_are_allowed(dev_client):
    r = dev_client.post(
        "/api/reminders",
        json={
            "title": "Đăng kiểm xe",
            "description": "Dòng 1\nDòng 2\r\n\tGhi chú",
            "remind_at": FUTURE,
        },
    )
    assert r.status_code == 201
    assert r.json()["description"] == "Dòng 1\nDòng 2\r\n\tGhi chú"
    r = dev_client.post("/api/vehicles", json={"display_name": "Xe gia đình 🚗", "fuel_type": "EV"})
    assert r.status_code == 201


def test_reject_control_chars_unit():
    assert reject_control_chars("ok\tok\nok\r") == "ok\tok\nok\r"
    with pytest.raises(ValueError, match="control characters"):
        reject_control_chars("x\x00")

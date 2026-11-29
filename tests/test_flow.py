from datetime import datetime, timedelta

import pytest
from homeassistant.core import Context
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed, async_mock_service

from custom_components.chores_for_all.const import DOMAIN
from custom_components.chores_for_all.manager import ChoresError


async def setup(hass):
    await hass.config.async_set_time_zone("Australia/Sydney")
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.data[DOMAIN]["manager"]


@pytest.fixture
def notify_calls(hass):
    return {
        "dad": async_mock_service(hass, "notify", "mobile_app_dad"),
        "kid": async_mock_service(hass, "notify", "mobile_app_asher"),
    }


async def family(hass, mgr, parent_user, kid_user):
    p = await mgr.async_action(None, "save_member", {"name": "Rohan", "role": "parent", "user_id": parent_user.id, "notify_service": "notify.mobile_app_dad"})
    k = await mgr.async_action(None, "save_member", {"name": "Asher", "role": "kid", "user_id": kid_user.id, "notify_service": "mobile_app_asher"})
    k2 = await mgr.async_action(None, "save_member", {"name": "Rhys", "role": "kid"})
    return p["id"], k["id"], k2["id"]


async def test_full_cycle(hass, freezer, notify_calls, hass_admin_user):
    freezer.move_to("2026-12-01 07:00:00+11:00")
    kid_user = await hass.auth.async_create_user("Asher")
    mgr = await setup(hass)
    pid, kid, kid2 = await family(hass, mgr, hass_admin_user, kid_user)
    c = await mgr.async_action(None, "save_chore", {
        "name": "Brush teeth", "points": 5, "assignees": [kid, kid2], "frequency": "daily",
        "start_time": "07:30", "window_type": "duration", "duration_minutes": 60,
    })
    insts = [i for i in mgr.data["instances"].values() if i["chore_id"] == c["id"]]
    assert len(insts) == 6  # 2 kids x 3 days
    today = [i for i in insts if i["date"] == "2026-12-01"]
    mine = next(i for i in today if i["member_id"] == kid)
    other = next(i for i in today if i["member_id"] == kid2)
    assert mgr.display_status(mine) == "upcoming"

    # Too early to tick
    with pytest.raises(ChoresError):
        await mgr.async_action(kid_user, "complete", {"instance_id": mine["id"]})

    # kid can't tick someone else's
    freezer.move_to("2026-12-01 07:45:00+11:00")
    with pytest.raises(ChoresError):
        await mgr.async_action(kid_user, "complete", {"instance_id": other["id"]})

    await mgr.async_action(kid_user, "complete", {"instance_id": mine["id"]})
    assert mine["status"] == "pending"
    assert other["status"] == "todo"  # independent
    await hass.async_block_till_done()
    assert notify_calls["dad"][-1].data["data"]["actions"][0]["title"] == "Approve"

    # parent approves via the phone notification button
    rid = next(r for r in mgr.data["requests"].values() if r["instance_id"] == mine["id"])["id"]
    hass.bus.async_fire("mobile_app_notification_action", {"action": f"CFA_APPROVE_{rid}"}, context=Context(user_id=hass_admin_user.id))
    await hass.async_block_till_done()
    assert mine["status"] == "completed"
    assert mgr.members[kid]["points"] == 5

    # kid pressing approve button is ignored
    # Rhys: warning at 08:00, late after 08:30, missed after 09:30
    freezer.move_to("2026-12-01 08:01:00+11:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert other["warned"]
    freezer.move_to("2026-12-01 08:40:00+11:00")
    assert mgr.display_status(other) == "late"
    freezer.move_to("2026-12-01 09:31:00+11:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert other["status"] == "missed"

    state = hass.states.get("sensor.chores_asher_points")
    assert state.state == "5"


async def test_late_reject_extend_early(hass, freezer, notify_calls, hass_admin_user):
    freezer.move_to("2026-12-01 07:00:00+11:00")
    kid_user = await hass.auth.async_create_user("Asher")
    mgr = await setup(hass)
    pid, kid, _ = await family(hass, mgr, hass_admin_user, kid_user)
    c = await mgr.async_action(hass_admin_user, "save_chore", {
        "name": "Bins", "points": 7, "assignees": [kid], "frequency": "daily",
        "start_time": "08:00", "window_type": "due_time", "due_time": "12:00",
    })
    today = next(i for i in mgr.data["instances"].values() if i["date"] == "2026-12-01")
    tomorrow = next(i for i in mgr.data["instances"].values() if i["date"] == "2026-12-02")

    # early request for tomorrow -> approved -> 4h window from now
    await mgr.async_action(kid_user, "request_early", {"instance_id": tomorrow["id"]})
    rid = next(r["id"] for r in mgr.data["requests"].values() if r["status"] == "open")
    await mgr.async_action(hass_admin_user, "approve_request", {"request_id": rid})
    assert dt_util.parse_datetime(tomorrow["due"]) - dt_util.now() == timedelta(hours=4)

    # extend request on today's
    freezer.move_to("2026-12-01 11:40:00+11:00")
    await mgr.async_action(kid_user, "request_extend", {"instance_id": today["id"]})
    rid = next(r["id"] for r in mgr.data["requests"].values() if r["status"] == "open")
    await mgr.async_action(hass_admin_user, "approve_request", {"request_id": rid})
    assert today["due"].startswith("2026-12-01T12:30")

    # tick late -> reject -> deadline pushed 1h -> tick late again -> approve -> 50% rounded
    freezer.move_to("2026-12-01 12:45:00+11:00")
    await mgr.async_action(kid_user, "complete", {"instance_id": today["id"]})
    assert today["late"]
    rid = next(r["id"] for r in mgr.data["requests"].values() if r["status"] == "open")
    await mgr.async_action(hass_admin_user, "reject_request", {"request_id": rid, "comment": "Lid open"})
    assert today["status"] == "todo"
    assert today["due"].startswith("2026-12-01T13:45")
    await mgr.async_action(kid_user, "complete", {"instance_id": today["id"]})
    assert not today["late"]
    rid = next(r["id"] for r in mgr.data["requests"].values() if r["status"] == "open")
    await mgr.async_action(hass_admin_user, "approve_request", {"request_id": rid})
    assert mgr.members[kid]["points"] == 7

    assert mgr.late_points(7) == 4  # 3.5 -> 4
    assert mgr.late_points(5) == 3

    # deductions never below zero, need comment
    with pytest.raises(ChoresError):
        await mgr.async_action(hass_admin_user, "deduct", {"member_id": kid, "points": 3, "reason": ""})
    await mgr.async_action(hass_admin_user, "deduct", {"member_id": kid, "points": 100, "reason": "Rude"})
    assert mgr.members[kid]["points"] == 0
    assert mgr.data["ledger"][-1]["delta"] == -7

    # kid can't give bonus
    with pytest.raises(ChoresError):
        await mgr.async_action(kid_user, "bonus", {"member_id": kid, "points": 3, "reason": "me"})

    # service
    await hass.services.async_call(DOMAIN, "add_points", {"member": "asher", "points": 10, "reason": "Helped"}, blocking=True)
    assert mgr.members[kid]["points"] == 10


async def test_missed_redo_and_views(hass, freezer, notify_calls, hass_admin_user, hass_ws_client):
    freezer.move_to("2026-12-01 07:00:00+11:00")
    kid_user = await hass.auth.async_create_user("Asher")
    lounge = await hass.auth.async_create_user("Lounge")
    mgr = await setup(hass)
    pid, kid, kid2 = await family(hass, mgr, hass_admin_user, kid_user)
    await mgr.async_action(hass_admin_user, "save_settings", {"shared_users": [lounge.id]})
    await mgr.async_action(hass_admin_user, "save_chore", {
        "name": "Feed dog", "points": 4, "assignees": [kid, kid2], "frequency": "weekly", "weekdays": [1],
        "start_time": "07:00", "window_type": "duration", "duration_minutes": 30,
    })
    # 2026-12-01 is a Tuesday (weekday 1)
    insts = list(mgr.data["instances"].values())
    assert len(insts) == 2
    mine = next(i for i in insts if i["member_id"] == kid)

    freezer.move_to("2026-12-01 08:31:00+11:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mine["status"] == "missed"
    await mgr.async_action(kid_user, "request_missed", {"instance_id": mine["id"]})
    rid = next(r["id"] for r in mgr.data["requests"].values() if r["status"] == "open")
    await mgr.async_action(hass_admin_user, "approve_request", {"request_id": rid})
    assert mgr.display_status(mine) == "open"

    # shared screen can tick but not request
    await mgr.async_action(lounge, "complete", {"instance_id": mine["id"]})
    assert mine["status"] == "pending"
    v = mgr.view_for(lounge)
    assert v["role"] == "shared" and len(v["instances"]) == 2 and "ledger" not in v
    v = mgr.view_for(kid_user)
    assert v["role"] == "kid" and all(i["member_id"] == kid for i in v["instances"])
    v = mgr.view_for(hass_admin_user)
    assert v["role"] == "parent" and len(v["requests"]) == 1

    state = hass.states.get("sensor.chores_pending_approvals")
    assert state.state == "1"

    # unload / reload cleanly
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.data[DOMAIN]["manager"].data["instances"][mine["id"]]["status"] == "pending"


async def test_websocket(hass, hass_admin_user, hass_ws_client):
    kid_user = await hass.auth.async_create_user("Asher")
    mgr = await setup(hass)
    pid, kid, kid2 = await family(hass, mgr, hass_admin_user, kid_user)
    client = await hass_ws_client(hass)
    # websocket
    await client.send_json({"id": 1, "type": "chores_for_all/subscribe"})
    msg = await client.receive_json()
    assert msg["success"]
    msg = await client.receive_json()
    assert msg["event"]["role"] == "parent"
    await client.send_json({"id": 2, "type": "chores_for_all/action", "action": "bonus", "data": {"member_id": kid, "points": 2, "reason": "x"}})
    msgs = [await client.receive_json() for _ in range(2)]
    assert any(m.get("id") == 2 and m.get("success") for m in msgs)


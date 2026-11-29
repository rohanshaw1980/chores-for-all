"""Sensors: points and today's chores per person, plus pending approvals."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SIGNAL_UPDATE
from .manager import ChoresManager


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    manager: ChoresManager = hass.data[DOMAIN]["manager"]
    known: dict[str, MemberPointsSensor] = {}

    @callback
    def sync_members() -> None:
        new = []
        for mid in manager.members:
            if mid not in known:
                known[mid] = MemberPointsSensor(manager, mid)
                new.append(known[mid])
        if new:
            async_add_entities(new)
        registry = er.async_get(hass)
        for mid in [m for m in known if m not in manager.members]:
            entity = known.pop(mid)
            if entity.entity_id and registry.async_get(entity.entity_id):
                registry.async_remove(entity.entity_id)

    async_add_entities([PendingApprovalsSensor(manager)])
    sync_members()
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_UPDATE, sync_members))


class _Base(SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = False

    def __init__(self, manager: ChoresManager) -> None:
        self.manager = manager

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATE, self.async_write_ha_state))


class MemberPointsSensor(_Base):
    _attr_icon = "mdi:star-circle"
    _attr_native_unit_of_measurement = "points"
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, manager: ChoresManager, member_id: str) -> None:
        super().__init__(manager)
        self.member_id = member_id
        self._attr_unique_id = f"{DOMAIN}_{member_id}_points"
        name = manager.members[member_id]["name"]
        self._attr_name = f"Chores {name} points"

    @property
    def available(self) -> bool:
        return self.member_id in self.manager.members

    @property
    def native_value(self) -> int | None:
        member = self.manager.members.get(self.member_id)
        return int(member.get("points", 0)) if member else None

    @property
    def extra_state_attributes(self) -> dict:
        member = self.manager.members.get(self.member_id)
        if not member:
            return {}
        today = self.manager.member_summary(self.member_id)
        return {
            "member": member["name"],
            "role": member["role"],
            "chores_upcoming_today": today["upcoming"],
            "chores_open_now": today["open"],
            "chores_late_now": today["late"],
            "chores_pending_approval": today["pending"],
            "chores_completed_today": today["completed"],
            "chores_missed_today": today["missed"],
            "chores_outstanding_today": today["upcoming"] + today["open"] + today["late"],
        }


class PendingApprovalsSensor(_Base):
    _attr_icon = "mdi:account-clock"
    _attr_name = "Chores pending approvals"
    _attr_unique_id = f"{DOMAIN}_pending_approvals"

    @property
    def native_value(self) -> int:
        return self.manager.open_request_count()

    @property
    def extra_state_attributes(self) -> dict:
        reqs = [r for r in self.manager.data["requests"].values() if r["status"] == "open"]
        out = []
        for r in reqs:
            inst = self.manager.data["instances"].get(r["instance_id"], {})
            member = self.manager.members.get(r["member_id"], {})
            out.append({"type": r["type"], "member": member.get("name"), "chore": inst.get("name")})
        return {"requests": out}

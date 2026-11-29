"""Chores for All - family chores, points and rewards for Home Assistant."""

from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
import homeassistant.helpers.config_validation as cv

from .const import DOMAIN, PANEL_COMPONENT, PANEL_URL, STATIC_URL, VERSION
from .manager import ChoresError, ChoresManager
from .websocket import async_register_websocket

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

POINTS_SCHEMA = vol.Schema(
    {
        vol.Required("member"): cv.string,
        vol.Required("points"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Required("reason"): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up things that live for the whole HA session."""
    hass.data.setdefault(DOMAIN, {})
    async_register_websocket(hass)

    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
    )
    # Makes the <chores-for-all-card> available on dashboards without adding a resource
    frontend.add_extra_js_url(hass, f"{STATIC_URL}/chores-for-all-panel.js?v={VERSION}")

    async def _points(call: ServiceCall, action: str) -> None:
        manager: ChoresManager | None = hass.data[DOMAIN].get("manager")
        if manager is None:
            raise HomeAssistantError("Chores for All is not set up")
        try:
            member = manager.find_member(call.data["member"])
            await manager.async_action(
                None, action, {"member_id": member["id"], "points": call.data["points"], "reason": call.data["reason"]}
            )
        except ChoresError as err:
            raise HomeAssistantError(str(err)) from err

    async def add_points(call: ServiceCall) -> None:
        await _points(call, "bonus")

    async def deduct_points(call: ServiceCall) -> None:
        await _points(call, "deduct")

    hass.services.async_register(DOMAIN, "add_points", add_points, schema=POINTS_SCHEMA)
    hass.services.async_register(DOMAIN, "deduct_points", deduct_points, schema=POINTS_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    manager = ChoresManager(hass)
    await manager.async_load()
    hass.data[DOMAIN]["manager"] = manager

    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title="Chores",
        sidebar_icon="mdi:broom",
        module_url=f"{STATIC_URL}/chores-for-all-panel.js?v={VERSION}",
        require_admin=False,
        config={},
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        frontend.async_remove_panel(hass, PANEL_URL)
        manager: ChoresManager = hass.data[DOMAIN].pop("manager")
        await manager.async_unload()
    return ok

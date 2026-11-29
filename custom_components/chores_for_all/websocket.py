"""Websocket API used by the Chores panel and card."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .manager import ChoresError, ChoresManager


def _manager(hass: HomeAssistant) -> ChoresManager | None:
    return hass.data.get(DOMAIN, {}).get("manager")


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_action)


@websocket_api.websocket_command({vol.Required("type"): "chores_for_all/subscribe"})
@websocket_api.async_response
async def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    manager = _manager(hass)
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "Chores for All is not set up")
        return
    await manager.async_refresh_users()
    user = connection.user

    @callback
    def send() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], manager.view_for(user)))

    connection.subscriptions[msg["id"]] = manager.add_listener(send)
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "chores_for_all/action",
        vol.Required("action"): str,
        vol.Optional("data", default={}): dict,
    }
)
@websocket_api.async_response
async def ws_action(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    manager = _manager(hass)
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "Chores for All is not set up")
        return
    try:
        result = await manager.async_action(connection.user, msg["action"], msg["data"])
    except ChoresError as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    except (KeyError, ValueError, TypeError) as err:
        connection.send_error(msg["id"], "bad_request", f"Missing or bad value: {err}")
        return
    connection.send_result(msg["id"], result)

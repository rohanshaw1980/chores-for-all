"""Core logic for Chores for All: data, chore clock, points, requests, notifications."""

from __future__ import annotations

import calendar
import logging
import uuid
from collections.abc import Callable
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from typing import Any

from homeassistant.auth.models import User
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_PREFIX,
    DEFAULT_SETTINGS,
    DS_LATE,
    DS_OPEN,
    DS_UPCOMING,
    EVENT,
    FREQ_DAILY,
    FREQ_MONTHLY,
    FREQ_ONCE,
    FREQ_WEEKLY,
    REQ_COMPLETION,
    REQ_EARLY,
    REQ_EXTEND,
    REQ_MISSED,
    ROLE_KID,
    ROLE_PARENT,
    SIGNAL_UPDATE,
    ST_COMPLETED,
    ST_MISSED,
    ST_PENDING,
    ST_TODO,
    STORAGE_KEY,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)

HISTORY_DAYS = 400  # keep chore history this long (for scorecards)


class ChoresError(Exception):
    """A user-facing error."""


def _new_id() -> str:
    return uuid.uuid4().hex[:10]


def _iso(dt: datetime) -> str:
    return dt_util.as_local(dt).isoformat(timespec="seconds")


def _parse(value: str) -> datetime:
    parsed = dt_util.parse_datetime(value)
    if parsed is None:
        raise ChoresError(f"Bad date/time: {value}")
    return dt_util.as_local(parsed)


def _parse_hm(value: str) -> time:
    try:
        hour, minute = (int(x) for x in str(value).split(":")[:2])
        return time(hour, minute)
    except (ValueError, TypeError) as err:
        raise ChoresError(f"Bad time '{value}', use HH:MM") from err


def _int(value: Any, name: str, minimum: int = 0) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError) as err:
        raise ChoresError(f"{name} must be a whole number") from err
    if result < minimum:
        raise ChoresError(f"{name} must be at least {minimum}")
    return result


class ChoresManager:
    """Holds all data and runs the chore clock."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.data: dict[str, Any] = {}
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []
        self._last_generated: date | None = None
        self.users_cache: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ setup

    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self.data = {
            "settings": {**DEFAULT_SETTINGS, **stored.get("settings", {})},
            "members": stored.get("members", {}),
            "chores": stored.get("chores", {}),
            "instances": stored.get("instances", {}),
            "requests": stored.get("requests", {}),
            "ledger": stored.get("ledger", []),
        }
        await self.async_refresh_users()
        self._generate()
        self._tick_status(dt_util.now())
        self._unsubs.append(
            async_track_time_interval(self.hass, self._async_tick, timedelta(seconds=20))
        )
        self._unsubs.append(
            self.hass.bus.async_listen(
                "mobile_app_notification_action", self._async_notification_action
            )
        )

    async def async_unload(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        await self._store.async_save(self.data)

    async def async_refresh_users(self) -> None:
        users = await self.hass.auth.async_get_users()
        self.users_cache = sorted(
            (
                {"id": u.id, "name": u.name or u.id, "is_admin": u.is_admin}
                for u in users
                if not u.system_generated and u.is_active
            ),
            key=lambda u: u["name"].lower(),
        )

    # -------------------------------------------------------------- listeners

    @callback
    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(lambda: self.data, 1)
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Listener failed")
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    @callback
    def _fire(self, event_type: str, **data: Any) -> None:
        self.hass.bus.async_fire(EVENT, {"type": event_type, **data})

    # ---------------------------------------------------------------- helpers

    @property
    def settings(self) -> dict[str, Any]:
        return self.data["settings"]

    @property
    def members(self) -> dict[str, dict[str, Any]]:
        return self.data["members"]

    def kids(self) -> list[dict[str, Any]]:
        return [m for m in self.members.values() if m["role"] == ROLE_KID]

    def parents(self) -> list[dict[str, Any]]:
        return [m for m in self.members.values() if m["role"] == ROLE_PARENT]

    def member_for_user(self, user_id: str | None) -> dict[str, Any] | None:
        if not user_id:
            return None
        for member in self.members.values():
            if member.get("user_id") == user_id:
                return member
        return None

    def find_member(self, key: str) -> dict[str, Any]:
        """Find a member by id or (case-insensitive) name."""
        if key in self.members:
            return self.members[key]
        for member in self.members.values():
            if member["name"].lower() == str(key).lower():
                return member
        raise ChoresError(f"No family member called '{key}'")

    def role_for_user(self, user: User | None) -> str:
        """parent, kid, shared or none."""
        if user is None:
            return ROLE_PARENT  # internal call (automation/service)
        member = self.member_for_user(user.id)
        if member:
            return member["role"]
        if user.id in self.settings.get("shared_users", []):
            return "shared"
        if user.is_admin:
            return ROLE_PARENT
        return "none"

    def display_status(self, inst: dict[str, Any], now: datetime | None = None) -> str:
        if inst["status"] != ST_TODO:
            return inst["status"]
        now = now or dt_util.now()
        start = _parse(inst["start"])
        due = _parse(inst["due"])
        if now < start:
            return DS_UPCOMING
        if now < due:
            return DS_OPEN
        return DS_LATE

    def _instance(self, instance_id: str) -> dict[str, Any]:
        inst = self.data["instances"].get(instance_id)
        if inst is None:
            raise ChoresError("That chore no longer exists")
        return inst

    def _open_request_for(self, instance_id: str) -> dict[str, Any] | None:
        for req in self.data["requests"].values():
            if req["instance_id"] == instance_id and req["status"] == "open":
                return req
        return None

    # ---------------------------------------------------------- chore schedule

    @staticmethod
    def occurs_on(chore: dict[str, Any], day: date) -> bool:
        start_date = date.fromisoformat(chore.get("start_date") or day.isoformat())
        if day < start_date:
            return False
        freq = chore.get("frequency", FREQ_DAILY)
        if freq == FREQ_DAILY:
            return True
        if freq == FREQ_WEEKLY:
            return day.weekday() in chore.get("weekdays", [])
        if freq == FREQ_MONTHLY:
            want = int(chore.get("month_day") or start_date.day)
            last = calendar.monthrange(day.year, day.month)[1]
            return day.day == min(want, last)
        if freq == FREQ_ONCE:
            return day == start_date
        return False

    @staticmethod
    def window_for(chore: dict[str, Any], day: date) -> tuple[datetime, datetime]:
        start = dt_util.as_local(
            datetime.combine(day, _parse_hm(chore.get("start_time", "00:00")), dt_util.get_default_time_zone())
        )
        if chore.get("window_type") == "duration":
            due = start + timedelta(minutes=int(chore.get("duration_minutes") or 60))
        else:
            due = dt_util.as_local(
                datetime.combine(day, _parse_hm(chore.get("due_time", "23:59")), dt_util.get_default_time_zone())
            )
            if due <= start:
                due += timedelta(days=1)
        return start, due

    @callback
    def _generate(self, only_chore: str | None = None) -> bool:
        """Create instances for today + lookahead days. Returns True if anything changed."""
        now = dt_util.now()
        today = now.date()
        self._last_generated = today
        grace = timedelta(minutes=int(self.settings["grace_minutes"]))
        days = int(self.settings.get("lookahead_days", 2))
        existing = {
            (i["chore_id"], i["member_id"], i["date"]) for i in self.data["instances"].values()
        }
        changed = False
        for chore_id, chore in self.data["chores"].items():
            if only_chore and chore_id != only_chore:
                continue
            if not chore.get("active", True):
                continue
            for offset in range(days + 1):
                day = today + timedelta(days=offset)
                if not self.occurs_on(chore, day):
                    continue
                start, due = self.window_for(chore, day)
                if due + grace < now:
                    continue  # already over; don't create a surprise "missed"
                for member_id in chore.get("assignees", []):
                    if member_id not in self.members:
                        continue
                    key = (chore_id, member_id, day.isoformat())
                    if key in existing:
                        continue
                    iid = _new_id()
                    self.data["instances"][iid] = {
                        "id": iid,
                        "chore_id": chore_id,
                        "member_id": member_id,
                        "date": day.isoformat(),
                        "name": chore["name"],
                        "description": chore.get("description", ""),
                        "points": int(chore.get("points", 0)),
                        "requires_approval": chore.get("requires_approval", True),
                        "start": _iso(start),
                        "due": _iso(due),
                        "window_minutes": int((due - start).total_seconds() // 60),
                        "status": ST_TODO,
                        "late": False,
                        "warned": False,
                        "completed_at": None,
                        "points_awarded": None,
                        "history": [],
                    }
                    existing.add(key)
                    changed = True
        # prune old history
        cutoff = (today - timedelta(days=HISTORY_DAYS)).isoformat()
        old = [k for k, i in self.data["instances"].items() if i["date"] < cutoff]
        for key in old:
            del self.data["instances"][key]
        return changed or bool(old)

    @callback
    def _drop_untouched(self, chore_id: str) -> None:
        """Remove future instances of a chore that nobody has acted on yet."""
        now = dt_util.now()
        for key, inst in list(self.data["instances"].items()):
            if inst["chore_id"] != chore_id or inst["status"] != ST_TODO or inst["history"]:
                continue
            if _parse(inst["start"]) > now or inst["date"] > now.date().isoformat():
                if not self._open_request_for(key):
                    del self.data["instances"][key]

    # ------------------------------------------------------------ chore clock

    async def _async_tick(self, _now: datetime) -> None:
        now = dt_util.now()
        changed = False
        if self._last_generated != now.date():
            changed |= self._generate()
        changed |= self._tick_status(now)
        if changed:
            self._changed()
        elif now.second < 20:
            # once a minute, refresh sensors (open -> late happens with time)
            async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    @callback
    def _tick_status(self, now: datetime) -> bool:
        changed = False
        grace = timedelta(minutes=int(self.settings["grace_minutes"]))
        warn = timedelta(minutes=int(self.settings["warning_minutes"]))
        for inst in self.data["instances"].values():
            if inst["status"] != ST_TODO:
                continue
            start = _parse(inst["start"])
            due = _parse(inst["due"])
            if now >= due + grace:
                inst["status"] = ST_MISSED
                inst["history"].append({"ts": _iso(now), "event": "missed"})
                # any open extend request is now moot
                req = self._open_request_for(inst["id"])
                if req and req["type"] in (REQ_EXTEND,):
                    req["status"] = "expired"
                self._fire("chore_missed", **self._event_payload(inst))
                changed = True
            elif not inst["warned"] and start <= now < due and now >= due - warn:
                inst["warned"] = True
                changed = True
                self._fire("chore_warning", **self._event_payload(inst))
                self._send_warning(inst)
        return changed

    def _event_payload(self, inst: dict[str, Any]) -> dict[str, Any]:
        member = self.members.get(inst["member_id"], {})
        return {
            "instance_id": inst["id"],
            "chore": inst["name"],
            "member": member.get("name"),
            "member_id": inst["member_id"],
            "due": inst["due"],
        }

    # ---------------------------------------------------------- notifications

    def _notify_target(self, member: dict[str, Any] | None) -> str | None:
        if not member:
            return None
        svc = (member.get("notify_service") or "").strip()
        if not svc:
            return None
        return svc.removeprefix("notify.")

    def _send(self, member: dict[str, Any] | None, title: str, message: str, data: dict | None = None) -> None:
        svc = self._notify_target(member)
        if not svc:
            return
        if not self.hass.services.has_service("notify", svc):
            _LOGGER.warning("Chores for All: notify.%s not found (set in Settings > Family)", svc)
            return
        payload: dict[str, Any] = {"title": title, "message": message}
        if data:
            payload["data"] = data
        self.hass.async_create_task(
            self.hass.services.async_call("notify", svc, payload, blocking=False)
        )

    def _notify_parents(self, title: str, message: str, req: dict[str, Any] | None = None) -> None:
        data = None
        if req:
            rid = req["id"]
            data = {
                "tag": f"cfa_{rid}",
                "actions": [
                    {"action": f"{ACTION_PREFIX}_APPROVE_{rid}", "title": "Approve"},
                    {"action": f"{ACTION_PREFIX}_REJECT_{rid}", "title": "Reject"},
                ],
            }
        for parent in self.parents():
            self._send(parent, title, message, data)

    def _clear_parent_notifications(self, req: dict[str, Any]) -> None:
        for parent in self.parents():
            self._send(parent, "", "clear_notification", {"tag": f"cfa_{req['id']}"})

    def _send_warning(self, inst: dict[str, Any]) -> None:
        member = self.members.get(inst["member_id"])
        due = _parse(inst["due"])
        self._send(
            member,
            "Chore due soon",
            f"{inst['name']} is due at {due.strftime('%-I:%M %p').lower()}.",
            {
                "tag": f"cfa_warn_{inst['id']}",
                "actions": [
                    {"action": f"{ACTION_PREFIX}_MORETIME_{inst['id']}", "title": "Request more time"},
                    {"action": f"{ACTION_PREFIX}_IGNORE_{inst['id']}", "title": "Ignore"},
                ],
            },
        )

    async def _async_notification_action(self, event: Event) -> None:
        action = str(event.data.get("action", ""))
        if not action.startswith(f"{ACTION_PREFIX}_"):
            return
        try:
            _, verb, ref = action.split("_", 2)
        except ValueError:
            return
        user = None
        if event.context.user_id:
            user = await self.hass.auth.async_get_user(event.context.user_id)
        try:
            if verb in ("APPROVE", "REJECT"):
                if user is not None and self.role_for_user(user) != ROLE_PARENT:
                    _LOGGER.warning("Chores for All: non-parent tried to %s", verb.lower())
                    return
                await self.async_action(None, "approve_request" if verb == "APPROVE" else "reject_request", {"request_id": ref})
            elif verb == "MORETIME":
                inst = self._instance(ref)
                await self.async_action(None, "request_extend", {"instance_id": ref, "member_id": inst["member_id"]})
        except ChoresError as err:
            _LOGGER.info("Chores for All: notification action %s ignored: %s", action, err)

    # ------------------------------------------------------------------ points

    @callback
    def _add_points(self, member_id: str, delta: int, reason: str, kind: str) -> int:
        """Change a member's points (never below zero). Returns the actual change."""
        member = self.members[member_id]
        balance = int(member.get("points", 0))
        delta = int(delta)
        if balance + delta < 0:
            delta = -balance
        member["points"] = balance + delta
        self.data["ledger"].append(
            {
                "id": _new_id(),
                "member_id": member_id,
                "ts": _iso(dt_util.now()),
                "delta": delta,
                "balance": member["points"],
                "reason": reason,
                "kind": kind,
            }
        )
        self._fire("points_changed", member=member["name"], member_id=member_id, delta=delta, balance=member["points"], reason=reason)
        return delta

    def late_points(self, points: int) -> int:
        pct = int(self.settings.get("late_percent", 50))
        return int(points * pct / 100 + 0.5)  # whole numbers, round half up

    # ---------------------------------------------------------------- requests

    def _create_request(self, inst: dict[str, Any], req_type: str, extra: dict | None = None) -> dict[str, Any]:
        if self._open_request_for(inst["id"]):
            raise ChoresError("There is already a request waiting for a parent on this chore")
        rid = _new_id()
        req = {
            "id": rid,
            "type": req_type,
            "instance_id": inst["id"],
            "member_id": inst["member_id"],
            "created": _iso(dt_util.now()),
            "status": "open",
            **(extra or {}),
        }
        self.data["requests"][rid] = req
        member = self.members.get(inst["member_id"], {})
        name = member.get("name", "Someone")
        titles = {
            REQ_COMPLETION: ("Chore done", f"{name} finished: {inst['name']}" + (" (late)" if inst.get("late") else "")),
            REQ_EXTEND: ("More time requested", f"{name} wants {req.get('minutes')} more minutes for {inst['name']}"),
            REQ_EARLY: ("Do a chore early?", f"{name} wants to do {inst['name']} early"),
            REQ_MISSED: ("Redo a missed chore?", f"{name} wants another go at {inst['name']}"),
        }
        title, message = titles[req_type]
        self._notify_parents(title, message, req)
        self._fire("request_created", request_type=req_type, request_id=rid, **self._event_payload(inst))
        return req

    def _resolve_request(self, req: dict[str, Any], approve: bool, comment: str = "") -> None:
        if req["status"] != "open":
            raise ChoresError("That request has already been dealt with")
        inst = self._instance(req["instance_id"])
        now = dt_util.now()
        member = self.members.get(inst["member_id"])
        req["status"] = "approved" if approve else "rejected"
        req["resolved"] = _iso(now)
        if comment:
            req["comment"] = comment
        self._clear_parent_notifications(req)

        if req["type"] == REQ_COMPLETION:
            if approve:
                self._complete(inst, now)
                self._send(member, "Chore approved", f"{inst['name']}: +{inst['points_awarded']} points")
            else:
                due = max(_parse(inst["due"]), now) + timedelta(minutes=int(self.settings["redo_minutes"]))
                inst.update(status=ST_TODO, due=_iso(due), late=False, warned=False, completed_at=None)
                inst["history"].append({"ts": _iso(now), "event": "rejected", "comment": comment})
                msg = f"Please redo {inst['name']}. New deadline {due.strftime('%-I:%M %p').lower()}."
                if comment:
                    msg += f" {comment}"
                self._send(member, "Chore needs redoing", msg)
                self._fire("chore_rejected", **self._event_payload(inst))
        elif req["type"] == REQ_EXTEND:
            if approve:
                self._extend(inst, int(req.get("minutes", self.settings["extend_minutes"])), now)
                self._send(member, "More time approved", f"{inst['name']} is now due {_parse(inst['due']).strftime('%-I:%M %p').lower()}")
            else:
                self._send(member, "More time declined", f"{inst['name']} is still due {_parse(inst['due']).strftime('%-I:%M %p').lower()}")
        elif req["type"] in (REQ_EARLY, REQ_MISSED):
            if approve:
                due = now + timedelta(minutes=int(inst["window_minutes"]))
                inst.update(status=ST_TODO, start=_iso(now), due=_iso(due), late=False, warned=False)
                inst["history"].append({"ts": _iso(now), "event": f"{req['type']}_approved"})
                self._send(member, "Go for it!", f"You can do {inst['name']} now. Due {due.strftime('%-I:%M %p').lower()}.")
            else:
                self._send(member, "Request declined", f"Not this time for {inst['name']}.")
        if approve:
            inst["history"].append({"ts": _iso(now), "event": f"{req['type']}_request_approved"})

    def _complete(self, inst: dict[str, Any], now: datetime) -> None:
        points = int(inst["points"])
        awarded = self.late_points(points) if inst.get("late") else points
        inst.update(status=ST_COMPLETED, points_awarded=awarded)
        inst["completed_at"] = inst.get("completed_at") or _iso(now)
        inst["history"].append({"ts": _iso(now), "event": "completed"})
        if awarded:
            reason = inst["name"] + (f" (late, {self.settings['late_percent']}%)" if inst.get("late") else "")
            self._add_points(inst["member_id"], awarded, reason, "chore")
        self._fire("chore_approved", points=awarded, **self._event_payload(inst))

    def _extend(self, inst: dict[str, Any], minutes: int, now: datetime) -> None:
        if inst["status"] == ST_MISSED:
            inst["status"] = ST_TODO
            due = now + timedelta(minutes=minutes)
        else:
            due = max(_parse(inst["due"]), now) + timedelta(minutes=minutes)
        inst.update(due=_iso(due), warned=False)
        inst["history"].append({"ts": _iso(now), "event": "extended", "minutes": minutes})

    # ----------------------------------------------------------------- actions

    async def async_action(self, user: User | None, action: str, data: dict[str, Any]) -> dict[str, Any]:
        """Run an action from the panel, a service, or a notification button."""
        role = self.role_for_user(user)
        caller = self.member_for_user(user.id) if user else None
        handler = getattr(self, f"_act_{action}", None)
        if handler is None:
            raise ChoresError(f"Unknown action {action}")
        if action in ("save_member", "delete_member", "save_settings") and role != ROLE_PARENT:
            raise ChoresError("Only a parent can do that")
        if action in ("save_member",):
            await self.async_refresh_users()
        result = handler(role, caller, data) or {}
        self._changed()
        return result

    def _require_parent(self, role: str) -> None:
        if role != ROLE_PARENT:
            raise ChoresError("Only a parent can do that")

    def _require_owner(self, role: str, caller: dict | None, inst: dict, allow_shared: bool = False) -> None:
        if role == ROLE_PARENT:
            return
        if allow_shared and role == "shared":
            return
        if caller and caller["id"] == inst["member_id"]:
            return
        raise ChoresError("That isn't your chore")

    # kid / shared actions

    def _act_complete(self, role, caller, data):
        inst = self._instance(data["instance_id"])
        self._require_owner(role, caller, inst, allow_shared=True)
        now = dt_util.now()
        ds = self.display_status(inst, now)
        if ds not in (DS_OPEN, DS_LATE):
            raise ChoresError("This chore can't be ticked off right now")
        inst["late"] = ds == DS_LATE
        inst["completed_at"] = _iso(now)
        inst["history"].append({"ts": _iso(now), "event": "ticked", "by": role})
        # a pending extend request is no longer needed
        req = self._open_request_for(inst["id"])
        if req:
            req["status"] = "withdrawn"
            self._clear_parent_notifications(req)
        if role == ROLE_PARENT or not inst.get("requires_approval", True):
            self._complete(inst, now)
            return {"status": ST_COMPLETED}
        inst["status"] = ST_PENDING
        self._fire("chore_completed", late=inst["late"], **self._event_payload(inst))
        self._create_request(inst, REQ_COMPLETION)
        return {"status": ST_PENDING}

    def _act_request_extend(self, role, caller, data):
        inst = self._instance(data["instance_id"])
        self._require_owner(role, caller, inst)
        if self.display_status(inst) not in (DS_OPEN, DS_LATE):
            raise ChoresError("You can only ask for more time on a chore that's on now")
        minutes = int(data.get("minutes") or self.settings["extend_minutes"])
        return {"request": self._create_request(inst, REQ_EXTEND, {"minutes": minutes})["id"]}

    def _act_request_early(self, role, caller, data):
        inst = self._instance(data["instance_id"])
        self._require_owner(role, caller, inst)
        if role == "shared":
            raise ChoresError("Use your own device to ask for that")
        if self.display_status(inst) != DS_UPCOMING:
            raise ChoresError("Only upcoming chores can be done early")
        return {"request": self._create_request(inst, REQ_EARLY)["id"]}

    def _act_request_missed(self, role, caller, data):
        inst = self._instance(data["instance_id"])
        self._require_owner(role, caller, inst)
        if role == "shared":
            raise ChoresError("Use your own device to ask for that")
        if inst["status"] != ST_MISSED:
            raise ChoresError("That chore wasn't missed")
        if dt_util.now() - _parse(inst["due"]) > timedelta(hours=24):
            raise ChoresError("That chore was missed too long ago")
        return {"request": self._create_request(inst, REQ_MISSED)["id"]}

    # parent actions

    def _act_approve_request(self, role, caller, data):
        self._require_parent(role)
        req = self.data["requests"].get(data["request_id"])
        if not req:
            raise ChoresError("Request not found")
        self._resolve_request(req, True, data.get("comment", ""))

    def _act_reject_request(self, role, caller, data):
        self._require_parent(role)
        req = self.data["requests"].get(data["request_id"])
        if not req:
            raise ChoresError("Request not found")
        self._resolve_request(req, False, data.get("comment", ""))

    def _act_extend(self, role, caller, data):
        self._require_parent(role)
        inst = self._instance(data["instance_id"])
        if inst["status"] in (ST_COMPLETED, ST_PENDING):
            raise ChoresError("That chore is already done")
        minutes = _int(data.get("minutes"), "Minutes", 1)
        self._extend(inst, minutes, dt_util.now())
        req = self._open_request_for(inst["id"])
        if req and req["type"] == REQ_EXTEND:
            req["status"] = "approved"
            self._clear_parent_notifications(req)
        self._send(self.members.get(inst["member_id"]), "More time", f"{inst['name']} is now due {_parse(inst['due']).strftime('%-I:%M %p').lower()}")

    def _act_bonus(self, role, caller, data):
        self._require_parent(role)
        member = self.find_member(data["member_id"])
        points = _int(data.get("points"), "Points", 1)
        reason = str(data.get("reason", "")).strip()
        if not reason:
            raise ChoresError("Please say what the bonus is for")
        self._add_points(member["id"], points, reason, "bonus")
        self._send(member, "Bonus points!", f"+{points}: {reason}")

    def _act_deduct(self, role, caller, data):
        self._require_parent(role)
        member = self.find_member(data["member_id"])
        points = _int(data.get("points"), "Points", 1)
        reason = str(data.get("reason", "")).strip()
        if not reason:
            raise ChoresError("Please add a comment saying why points were removed")
        actual = self._add_points(member["id"], -points, reason, "deduction")
        return {"deducted": -actual}

    def _act_save_member(self, role, caller, data):
        name = str(data.get("name", "")).strip()
        if not name:
            raise ChoresError("Name is required")
        if data.get("role") not in (ROLE_PARENT, ROLE_KID):
            raise ChoresError("Role must be parent or kid")
        mid = data.get("id") or _new_id()
        user_id = data.get("user_id") or None
        if user_id:
            other = self.member_for_user(user_id)
            if other and other["id"] != mid:
                raise ChoresError(f"That login is already used by {other['name']}")
            if user_id in self.settings.get("shared_users", []):
                raise ChoresError("That login is set as a shared screen")
        existing = self.members.get(mid, {})
        self.members[mid] = {
            **existing,
            "id": mid,
            "name": name,
            "role": data["role"],
            "user_id": user_id,
            "notify_service": (data.get("notify_service") or "").strip(),
            "color": data.get("color") or existing.get("color") or "#4f8cff",
            "points": int(existing.get("points", 0)),
        }
        return {"id": mid}

    def _act_delete_member(self, role, caller, data):
        mid = data["id"]
        if mid not in self.members:
            raise ChoresError("Member not found")
        del self.members[mid]
        for chore in self.data["chores"].values():
            if mid in chore.get("assignees", []):
                chore["assignees"].remove(mid)
        for key, inst in list(self.data["instances"].items()):
            if inst["member_id"] == mid and inst["status"] in (ST_TODO, ST_PENDING):
                del self.data["instances"][key]
        for req in self.data["requests"].values():
            if req["member_id"] == mid and req["status"] == "open":
                req["status"] = "withdrawn"

    def _act_save_chore(self, role, caller, data):
        self._require_parent(role)
        name = str(data.get("name", "")).strip()
        if not name:
            raise ChoresError("Chore name is required")
        assignees = [a for a in data.get("assignees", []) if a in self.members]
        if not assignees:
            raise ChoresError("Assign the chore to at least one person")
        freq = data.get("frequency", FREQ_DAILY)
        if freq not in (FREQ_DAILY, FREQ_WEEKLY, FREQ_MONTHLY, FREQ_ONCE):
            raise ChoresError("Unknown frequency")
        weekdays = sorted({int(d) for d in data.get("weekdays", []) if 0 <= int(d) <= 6})
        if freq == FREQ_WEEKLY and not weekdays:
            raise ChoresError("Pick at least one day of the week")
        start_date = data.get("start_date") or dt_util.now().date().isoformat()
        try:
            date.fromisoformat(start_date)
        except ValueError as err:
            raise ChoresError("Bad start date") from err
        _parse_hm(data.get("start_time", "00:00"))
        window_type = "duration" if data.get("window_type") == "duration" else "due_time"
        if window_type == "due_time":
            _parse_hm(data.get("due_time", "23:59"))
        cid = data.get("id") or _new_id()
        self.data["chores"][cid] = {
            "id": cid,
            "name": name,
            "description": str(data.get("description", "")).strip(),
            "points": _int(data.get("points", 0), "Points"),
            "assignees": assignees,
            "frequency": freq,
            "weekdays": weekdays,
            "month_day": _int(data.get("month_day") or date.fromisoformat(start_date).day, "Day of month", 1),
            "start_date": start_date,
            "start_time": data.get("start_time", "00:00"),
            "window_type": window_type,
            "due_time": data.get("due_time", "23:59"),
            "duration_minutes": _int(data.get("duration_minutes") or 60, "Time allowed", 1),
            "requires_approval": bool(data.get("requires_approval", True)),
            "active": bool(data.get("active", True)),
        }
        self._drop_untouched(cid)
        self._generate(only_chore=cid)
        return {"id": cid}

    def _act_delete_chore(self, role, caller, data):
        self._require_parent(role)
        cid = data["id"]
        if cid not in self.data["chores"]:
            raise ChoresError("Chore not found")
        self._drop_untouched(cid)
        # anything already on today and not acted on also goes
        for key, inst in list(self.data["instances"].items()):
            if inst["chore_id"] == cid and inst["status"] == ST_TODO:
                del self.data["instances"][key]
        del self.data["chores"][cid]

    def _act_save_settings(self, role, caller, data):
        s = self.settings
        for key in ("late_percent", "grace_minutes", "warning_minutes", "extend_minutes", "redo_minutes"):
            if key in data:
                s[key] = _int(data[key], key.replace("_", " "))
        if s["late_percent"] > 100:
            raise ChoresError("Late percent can't be more than 100")
        if "lookahead_days" in data:
            s["lookahead_days"] = min(_int(data["lookahead_days"], "Days ahead"), 7)
        if "shared_users" in data:
            users = [u for u in data["shared_users"] if u]
            for uid in users:
                if self.member_for_user(uid):
                    raise ChoresError("A family member's login can't also be a shared screen")
            s["shared_users"] = users
        self._generate()

    # -------------------------------------------------------------------- views

    def view_for(self, user: User | None) -> dict[str, Any]:
        """Everything the panel needs, filtered to what this user may see."""
        role = self.role_for_user(user)
        me = self.member_for_user(user.id) if user else None
        now = dt_util.now()
        today = now.date()
        public_members = [
            {k: m.get(k) for k in ("id", "name", "role", "color", "points")} for m in self.members.values()
        ]
        base = {
            "role": role,
            "me": me["id"] if me else None,
            "now": _iso(now),
            "members": public_members,
            "settings": {k: self.settings[k] for k in ("late_percent", "grace_minutes", "warning_minutes", "extend_minutes", "lookahead_days")},
        }

        def inst_out(inst):
            out = {k: v for k, v in inst.items() if k != "history"}
            out["display"] = self.display_status(inst, now)
            req = self._open_request_for(inst["id"])
            out["request"] = req["type"] if req else None
            return out

        horizon = (today + timedelta(days=int(self.settings.get("lookahead_days", 2)))).isoformat()
        yesterday = (today - timedelta(days=1)).isoformat()

        if role == ROLE_PARENT:
            since = (today - timedelta(days=60)).isoformat()
            base["instances"] = [inst_out(i) for i in self.data["instances"].values() if i["date"] >= since]
            base["requests"] = [r for r in self.data["requests"].values() if r["status"] == "open"]
            base["ledger"] = self.data["ledger"][-2000:]
            base["chores"] = list(self.data["chores"].values())
            base["members"] = [
                {k: m.get(k) for k in ("id", "name", "role", "color", "points", "user_id", "notify_service")}
                for m in self.members.values()
            ]
            base["settings"] = dict(self.settings)
            base["users"] = self.users_cache
            base["notify_services"] = sorted(self.hass.services.async_services().get("notify", {}).keys())
        elif role == ROLE_KID and me:
            base["instances"] = [
                inst_out(i)
                for i in self.data["instances"].values()
                if i["member_id"] == me["id"] and yesterday <= i["date"] <= horizon
            ]
            base["requests"] = [r for r in self.data["requests"].values() if r["status"] == "open" and r["member_id"] == me["id"]]
            base["ledger"] = [e for e in self.data["ledger"] if e["member_id"] == me["id"]][-1000:]
        elif role == "shared":
            kid_ids = {k["id"] for k in self.kids()}
            base["instances"] = [
                inst_out(i)
                for i in self.data["instances"].values()
                if i["member_id"] in kid_ids and i["date"] == today.isoformat()
            ]
        else:
            base["instances"] = []
        return base

    # ------------------------------------------------------------ for sensors

    def member_summary(self, member_id: str) -> dict[str, Any]:
        now = dt_util.now()
        today = now.date().isoformat()
        counts = {"upcoming": 0, "open": 0, "late": 0, "pending": 0, "completed": 0, "missed": 0}
        for inst in self.data["instances"].values():
            if inst["member_id"] != member_id or inst["date"] != today:
                continue
            ds = self.display_status(inst, now)
            counts[ds] = counts.get(ds, 0) + 1
        return counts

    def open_request_count(self) -> int:
        return sum(1 for r in self.data["requests"].values() if r["status"] == "open")

    def snapshot(self) -> dict[str, Any]:
        return deepcopy(self.data)

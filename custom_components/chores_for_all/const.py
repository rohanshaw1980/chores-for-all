"""Constants for Chores for All."""

DOMAIN = "chores_for_all"
VERSION = "0.1.0"

STORAGE_KEY = f"{DOMAIN}.data"
STORAGE_VERSION = 1

PANEL_URL = "chores-for-all"
PANEL_COMPONENT = "chores-for-all-panel"
STATIC_URL = "/chores_for_all_static"

EVENT = f"{DOMAIN}_event"
SIGNAL_UPDATE = f"{DOMAIN}_update"

ROLE_PARENT = "parent"
ROLE_KID = "kid"

# Stored instance status
ST_TODO = "todo"
ST_PENDING = "pending"
ST_COMPLETED = "completed"
ST_MISSED = "missed"

# Display status (derived from time for "todo")
DS_UPCOMING = "upcoming"
DS_OPEN = "open"
DS_LATE = "late"

REQ_COMPLETION = "completion"
REQ_EXTEND = "extend"
REQ_EARLY = "early"
REQ_MISSED = "missed"

FREQ_DAILY = "daily"
FREQ_WEEKLY = "weekly"
FREQ_MONTHLY = "monthly"
FREQ_ONCE = "once"

DEFAULT_SETTINGS = {
    "late_percent": 50,  # % of points a late chore is worth
    "grace_minutes": 60,  # chore can be ticked off late for this long after due
    "warning_minutes": 30,  # warn kid this long before due
    "extend_minutes": 30,  # extra time when a kid asks for more time
    "redo_minutes": 60,  # deadline pushed out by this much when a parent rejects
    "lookahead_days": 2,  # days ahead kids can see
    "shared_users": [],  # HA user ids of shared screens (lounge tablet, panels)
}

# Prefix for mobile app notification action ids
ACTION_PREFIX = "CFA"

"""Shared settings for LAN Meter für Poweropti."""

DOMAIN = "poweropti_lan"
NAME = "LAN Meter für Poweropti"
FORMER_NAMES = ("PowerOpti LAN", "Powerfox LAN")
INTERVAL = "scan_interval"
DEFAULT_SECONDS = 5
MAX_SECONDS = 3600
# Keep the last verified values for this many failed polls.
MAX_HELD_POLLS = 2
# Far above any directly metered connection. Only rejects corrupt counters.
MAX_PLAUSIBLE_WATTS = 250_000
JUMP_TOLERANCE_WH = 1000

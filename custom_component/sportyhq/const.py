"""Constants for the SportyHQ integration."""

DOMAIN = "sportyhq"
SESSION_COOKIE_NAME = "sportyhq_v10"

PLATFORMS = ["sensor", "binary_sensor", "calendar"]

BASE_URL = "https://www.sportyhq.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/113.0.0.0 Safari/537.36"
)

# Option keys (stored in config_entry.options)
CONF_SESSION_COOKIE = "session_cookie"
CONF_TEAMS = "teams"
CONF_TOURNAMENTS = "tournaments"
# Everything that was on screen the last time Configure was submitted. Items
# not in here and not selected count as "new" for the binary sensor.
CONF_KNOWN_TEAMS = "known_teams"
CONF_KNOWN_TOURNAMENTS = "known_tournaments"

# Stop fetching "dead" items. Selections are kept; they're just not polled.
DEAD_TOURNAMENT_DAYS = 30  # tournament ended more than this many days ago
DEAD_TEAM_DAYS = 60  # team's newest match is older than this many days
DORMANT_RECHECK_DAYS = 1  # how often a dormant team is re-checked

# Calendar event lengths. SportyHQ only publishes a start time.
LEAGUE_MATCH_MINUTES = 120
TOURNAMENT_MATCH_MINUTES = 30

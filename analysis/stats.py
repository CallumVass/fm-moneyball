"""The stats the Moneyball view exports, keyed by the game's column IDs.

`better` says which direction is good: "high" or "low". Profiles weight these stats; the
direction lives here so a profile never has to remember that fewer mistakes is the good outcome.
"""
from __future__ import annotations

STATS: list[dict] = [
    # Shooting
    {"id": "stats-goals-per90", "label": "Goals per 90", "group": "Shooting", "better": "high"},
    {"id": "non-penalty-expected-goals-per90", "label": "Non-penalty xG per 90", "group": "Shooting", "better": "high"},
    {"id": "expected-goals-overperformance", "label": "Goals above xG", "group": "Shooting", "better": "high"},
    {"id": "chalkboard-stats-shots-per90", "label": "Shots per 90", "group": "Shooting", "better": "high"},
    {"id": "chalkboard-stats-shots-on-target-ratio", "label": "Shots on target %", "group": "Shooting", "better": "high"},
    {"id": "chalkboard-stats-expected-goals-per-shot", "label": "xG per shot", "group": "Shooting", "better": "high"},
    {"id": "chalkboard-stats-converstion-rate", "label": "Conversion %", "group": "Shooting", "better": "high"},
    # Creating
    {"id": "chalkboard-stats-assists-per90", "label": "Assists per 90", "group": "Creating", "better": "high"},
    {"id": "expected-assists-per90", "label": "xA per 90", "group": "Creating", "better": "high"},
    {"id": "chalkboard-stats-key-passes-per90", "label": "Key passes per 90", "group": "Creating", "better": "high"},
    {"id": "chalkboard-stats-open-play-key-passes-per90", "label": "Open-play key passes per 90", "group": "Creating", "better": "high"},
    {"id": "chalkboard-stats-chances-created-per90", "label": "Chances created per 90", "group": "Creating", "better": "high"},
    {"id": "chalkboard-stats-open-play-crosses-attempted-per90", "label": "Open-play crosses attempted per 90", "group": "Creating", "better": "high"},
    {"id": "chalkboard-stats-open-play-crosses-completion-ratio", "label": "Open-play cross completion %", "group": "Creating", "better": "high"},
    # Progression and retention
    {"id": "chalkboard-stats-passes-attempted-per90", "label": "Passes attempted per 90", "group": "Progression", "better": "high"},
    {"id": "chalkboard-stats-pass-completion-ratio", "label": "Pass completion %", "group": "Progression", "better": "high"},
    {"id": "chalkboard-stats-progressive-passes-per90", "label": "Progressive passes per 90", "group": "Progression", "better": "high"},
    {"id": "chalkboard-stats-dribbles-made-per90", "label": "Dribbles per 90", "group": "Progression", "better": "high"},
    {"id": "chalkboard-stats-possession-lost-per90", "label": "Possession lost per 90", "group": "Progression", "better": "low"},
    # Pressing and defending
    {"id": "chalkboard-stats-pressures-attempted-per90", "label": "Pressures attempted per 90", "group": "Defending", "better": "high"},
    {"id": "chalkboard-stats-pressures-completed-per90", "label": "Pressures completed per 90", "group": "Defending", "better": "high"},
    {"id": "chalkboard-stats-possession-won-per90", "label": "Possession won per 90", "group": "Defending", "better": "high"},
    {"id": "chalkboard-stats-tackles-completed-per90", "label": "Tackles won per 90", "group": "Defending", "better": "high"},
    {"id": "chalkboard-stats-tackle-completion-ratio", "label": "Tackle success %", "group": "Defending", "better": "high"},
    {"id": "chalkboard-stats-key-tackles-per90", "label": "Key tackles per 90", "group": "Defending", "better": "high"},
    {"id": "chalkboard-stats-interceptions-per90", "label": "Interceptions per 90", "group": "Defending", "better": "high"},
    {"id": "chalkboard-stats-blocks-per90", "label": "Blocks per 90", "group": "Defending", "better": "high"},
    {"id": "chalkboard-stats-shots-blocked-defending-per90", "label": "Shots blocked per 90", "group": "Defending", "better": "high"},
    {"id": "chalkboard-stats-clearances-per90", "label": "Clearances per 90", "group": "Defending", "better": "high"},
    # Aerial
    {"id": "chalkboard-stats-headers-won-per90", "label": "Headers won per 90", "group": "Aerial", "better": "high"},
    {"id": "chalkboard-stats-headers-won-ratio", "label": "Headers won %", "group": "Aerial", "better": "high"},
    {"id": "chalkboard-stats-key-headers-per90", "label": "Key headers per 90", "group": "Aerial", "better": "high"},
    # Work rate
    {"id": "chalkboard-stats-distance-covered-per90", "label": "Distance covered per 90", "group": "Work rate", "better": "high"},
    {"id": "chalkboard-stats-sprints-per90", "label": "High-intensity sprints per 90", "group": "Work rate", "better": "high"},
    # Discipline and errors
    {"id": "stats-fouls-made", "label": "Fouls made", "group": "Discipline", "better": "low"},
    {"id": "chalkboard-stats-mistakes-leading-to-goal", "label": "Mistakes leading to goals", "group": "Discipline", "better": "low"},
    {"id": "chalkboard-stats-offsides", "label": "Offsides", "group": "Discipline", "better": "low"},
    # Goalkeeping
    {"id": "chalkboard-stats-save-ratio", "label": "Save %", "group": "Goalkeeping", "better": "high"},
    {"id": "chalkboard-stats-expected-save-percentage", "label": "Expected save %", "group": "Goalkeeping", "better": "low"},
    {"id": "chalkboard-stats-expected-goals-prevented-per90", "label": "xG prevented per 90", "group": "Goalkeeping", "better": "high"},
    {"id": "stats-conceded-per90", "label": "Goals conceded per 90", "group": "Goalkeeping", "better": "low"},
    {"id": "stats-clean-sheets-per90", "label": "Clean sheets per 90", "group": "Goalkeeping", "better": "high"},
]

BY_ID = {stat["id"]: stat for stat in STATS}

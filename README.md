# SkyMarket hourly auction pull

Pulls WoW Forever auction house 119 (RP Alliance) from Blizzard's Game Data API every hour and saves a small per-item
summary as a workflow artifact named h119-<date>_<time>, kept 15 days. Claude's nightly refresh downloads these.

Secrets (Settings > Secrets and variables > Actions): BLIZZARD_CLIENT_ID and BLIZZARD_CLIENT_SECRET.
Each run takes well under a minute.

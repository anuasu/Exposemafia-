# ==========================================
#       EXPOSE MAFIA - CONFIGURATION
# ==========================================

import os


# ==========================================
# BOT SETTINGS
# ==========================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

if not BOT_TOKEN:
    raise RuntimeError(
        "BOT_TOKEN missing! Please add BOT_TOKEN "
        "in your hosting Environment Variables."
    )

BOT_USERNAME = "exposemafiabot"


# ==========================================
# SUPER ADMIN
# ==========================================

SUPER_ADMIN_IDS = [
    8115436142,
]


# ==========================================
# REQUIRED JOIN CHANNELS / GROUPS
# ==========================================

MAIN_CHANNEL_ID = -1003746793908
MAIN_CHANNEL_LINK = "https://t.me/anushartool"

EXPOSE_CHANNEL_ID = -1003040006163
EXPOSE_CHANNEL_LINK = "https://t.me/exposemafia"

MAIN_GROUP_ID = -1002708620916
MAIN_GROUP_LINK = "https://t.me/sftoolgc"


# ==========================================
# PUBLIC EXPOSURE CHANNEL
# ==========================================

EXPOSURE_LIVE_CHANNEL_ID = -1003040006163
EXPOSURE_LIVE_CHANNEL_LINK = "https://t.me/ExposeMafia"


# ==========================================
# OFFICIAL LINKS
# ==========================================

OFFICIAL_MM_LINK = "https://t.me/EagleMiddleUpdates"
COMMUNITY_LINK = "https://t.me/sf_army"


# ==========================================
# ADMIN LOG CHANNEL
# ==========================================

ADMIN_LOG_CHANNEL_ID = -1005981477162
ADMIN_LOG_CHANNEL_LINK = "https://t.me/+ZOUYHJL71G84ODQ1"


# ==========================================
# DATABASE
# ==========================================

DATABASE_FILE = "data/expose_mafia.db"


# ==========================================
# TIMEZONE & BACKUP
# ==========================================

TIMEZONE = "Asia/Kolkata"
BACKUP_TIME = "00:00"


# ==========================================
# REPORT SETTINGS
# ==========================================

REPORT_PREFIX = "EM"
REPORT_START_NUMBER = 1


# ==========================================
# BROADCAST
# ==========================================

BROADCAST_DELAY = 0.05


# ==========================================
# BANNER IMAGES
# ==========================================

WELCOME_BANNER = ""
EXPOSURE_BANNER = ""
APPEAL_CLEARED_BANNER = ""


# ==========================================
# END CONFIGURATION
# ==========================================

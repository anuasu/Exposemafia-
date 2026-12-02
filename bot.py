import logging

from telegram import Update
from telegram.ext import (
    Application,
    ContextTypes,
)

import config
import database

from handlers import register_handlers
from admin_handlers import register_admin_handlers
from moderation_handlers import register_moderation_handlers
from appeal_handlers import register_appeal_handlers


# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger(__name__)


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

async def post_init(application):

    database.init_db()

    logger.info("Database initialized successfully.")
    logger.info("Expose Mafia Bot started.")


# ==========================================
# ERROR HANDLER
# ==========================================

async def error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE
):

    logger.exception(
        "Exception while handling an update:",
        exc_info=context.error
    )


# ==========================================
# MAIN FUNCTION
# ==========================================

def main():

    if not config.BOT_TOKEN or config.BOT_TOKEN == "YOUR_BOT_TOKEN":
        raise ValueError("Please set your Telegram BOT_TOKEN in config.py")

    application = (
        Application.builder()
        .token(config.BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    # User handlers
    register_handlers(application)

    # Admin handlers
    register_admin_handlers(application)

    # Moderation handlers
    register_moderation_handlers(application)

    # Appeal handlers
    register_appeal_handlers(application)

    # Global error handler
    application.add_error_handler(error_handler)

    logger.info("Starting Expose Mafia Bot...")

    application.run_polling(
        allowed_updates=Update.ALL_TYPES
    )


# ==========================================
# START BOT
# ==========================================

if __name__ == "__main__":
    main()

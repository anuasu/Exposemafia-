import logging

from telegram.ext import (
    Application,
    CommandHandler,
)

import config
import database
from handlers import register_handlers


# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger(__name__)


# ==========================================
# POST INIT
# ==========================================

async def post_init(application):

    # Initialize database
    database.init_db()

    logger.info("Database initialized successfully.")

    # Bot information
    bot_info = await application.bot.get_me()

    logger.info(
        "Bot started: @%s",
        bot_info.username
    )


# ==========================================
# ERROR HANDLER
# ==========================================

async def error_handler(update, context):

    logger.error(
        "An error occurred:",
        exc_info=context.error
    )


# ==========================================
# MAIN
# ==========================================

def main():

    if not config.BOT_TOKEN or config.BOT_TOKEN == "YOUR_BOT_TOKEN":
        raise ValueError(
            "Please add your Telegram BOT_TOKEN in config.py"
        )

    application = (
        Application.builder()
        .token(config.BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    # Register all bot handlers
    register_handlers(application)

    # Register error handler
    application.add_error_handler(error_handler)

    logger.info("EXPOSE MAFIA bot is starting...")

    # Start polling
    application.run_polling(
        allowed_updates=["message", "callback_query", "my_chat_member"]
    )


# ==========================================
# RUN BOT
# ==========================================

if __name__ == "__main__":
    main()

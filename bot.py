# ==========================================
# EXPOSE MAFIA - MAIN BOT
# ==========================================

import asyncio
import logging

from contextlib import suppress
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from telegram.ext import Application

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
# TIMEZONE
# ==========================================

TIMEZONE = ZoneInfo(
    getattr(config, "TIMEZONE", "Asia/Kolkata")
)


# ==========================================
# DAILY DATABASE BACKUP
# ==========================================

async def daily_backup_loop(application):

    """
    Automatically creates a database backup
    at the configured time every day.
    """

    while True:

        try:

            now = datetime.now(TIMEZONE)

            backup_time = datetime.strptime(
                config.BACKUP_TIME,
                "%H:%M"
            ).time()

            tomorrow = now.date() + timedelta(days=1)

            next_backup = datetime.combine(
                tomorrow,
                backup_time,
                tzinfo=TIMEZONE
            )

            wait_seconds = max(
                1,
                (next_backup - now).total_seconds()
            )

            logger.info(
                "Next automatic backup: %s",
                next_backup.isoformat()
            )

            await asyncio.sleep(wait_seconds)

            backup_path = database.create_database_backup()

            if not backup_path:
                raise RuntimeError(
                    "Backup function returned no file path."
                )

            logger.info(
                "Automatic database backup created: %s",
                backup_path
            )

            for admin_id in getattr(
                config,
                "SUPER_ADMIN_IDS",
                []
            ):

                try:

                    with open(backup_path, "rb") as backup_file:

                        await application.bot.send_document(
                            chat_id=admin_id,
                            document=backup_file,
                            filename="expose_mafia_backup.db",
                            caption=(
                                "🗄️ *Automatic Database Backup*\n\n"
                                "Your daily Expose Mafia database "
                                "backup has been created successfully."
                            ),
                            parse_mode="Markdown"
                        )

                except Exception:

                    logger.exception(
                        "Could not send backup to admin %s",
                        admin_id
                    )

        except asyncio.CancelledError:

            logger.info(
                "Daily backup task stopped."
            )

            raise

        except Exception:

            logger.exception(
                "Daily database backup failed."
            )

            await asyncio.sleep(60)


# ==========================================
# POST INITIALIZATION
# ==========================================

async def post_init(application):

    database.init_db()

    logger.info(
        "Database initialized successfully."
    )

    backup_task = application.create_task(
        daily_backup_loop(application),
        name="daily_database_backup"
    )

    application.bot_data["daily_backup_task"] = backup_task

    logger.info(
        "Daily backup scheduler started."
    )


# ==========================================
# POST SHUTDOWN
# ==========================================

async def post_shutdown(application):

    backup_task = application.bot_data.get(
        "daily_backup_task"
    )

    if backup_task and not backup_task.done():

        backup_task.cancel()

        with suppress(asyncio.CancelledError):
            await backup_task

    logger.info(
        "Expose Mafia Bot shutdown completed."
    )


# ==========================================
# MAIN
# ==========================================

def main():

    if not getattr(config, "BOT_TOKEN", None):

        raise RuntimeError(
            "BOT_TOKEN is missing. "
            "Set it in your hosting environment."
        )

    application = (
        Application.builder()
        .token(config.BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    # Register user handlers.

    register_handlers(application)

    # Register admin handlers.

    register_admin_handlers(application)

    # Register moderation handlers.

    register_moderation_handlers(application)

    # Register appeal handlers.

    register_appeal_handlers(application)

    logger.info(
        "All handlers registered successfully."
    )

    logger.info(
        "Expose Mafia Bot is starting..."
    )

    application.run_polling(
        allowed_updates=[
            "message",
            "callback_query",
            "chat_member",
            "my_chat_member"
        ]
    )


# ==========================================
# RUN BOT
# ==========================================

if __name__ == "__main__":

    main()

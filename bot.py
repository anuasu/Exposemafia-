import asyncio
import logging
import os

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from telegram.ext import Application

import config
import database

from handlers import register_handlers
from admin_handlers import register_admin_handlers
from moderation_handlers import register_moderation_handlers
from appeal_handlers import register_appeal_handlers


# =====================================================
# LOGGING
# =====================================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger(__name__)

TIMEZONE = ZoneInfo(config.TIMEZONE)


# =====================================================
# BACKUP DIRECTORY
# =====================================================

DATABASE_DIRECTORY = os.path.dirname(
    os.path.abspath(config.DATABASE_FILE)
)

BACKUP_DIRECTORY = os.path.join(
    DATABASE_DIRECTORY,
    "backups"
)


def get_backup_path():
    os.makedirs(
        BACKUP_DIRECTORY,
        exist_ok=True
    )

    timestamp = datetime.now(TIMEZONE).strftime(
        "%Y%m%d_%H%M%S"
    )

    return os.path.join(
        BACKUP_DIRECTORY,
        f"expose_mafia_{timestamp}.db"
    )


# =====================================================
# DAILY BACKUP
# =====================================================

async def daily_backup_loop(application):
    """
    Creates a daily database backup at configured local time.
    """

    while True:

        try:
            now = datetime.now(TIMEZONE)

            tomorrow = now.date() + timedelta(days=1)

            backup_time = datetime.strptime(
                config.BACKUP_TIME,
                "%H:%M"
            ).time()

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
                "Next database backup scheduled at %s",
                next_backup.isoformat()
            )

            await asyncio.sleep(wait_seconds)

            backup_path = get_backup_path()

            backup_result = database.create_database_backup(
                backup_path
            )

            if not backup_result or not os.path.isfile(backup_path):
                raise RuntimeError(
                    "Database backup file was not created."
                )

            database.add_backup_history(
                file_name=os.path.basename(backup_path),
                backup_type="Automatic",
                created_by=None
            )

            logger.info(
                "Database backup created: %s",
                backup_path
            )

            for admin_id in config.SUPER_ADMIN_IDS:

                try:
                    with open(backup_path, "rb") as backup_file:

                        await application.bot.send_document(
                            chat_id=admin_id,
                            document=backup_file,
                            filename=os.path.basename(backup_path),
                            caption=(
                                "🗄️ <b>Automatic Database Backup</b>\n\n"
                                "Your daily Expose Mafia database backup "
                                "has been created successfully."
                            ),
                            parse_mode="HTML"
                        )

                except Exception:
                    logger.exception(
                        "Could not send backup to admin %s",
                        admin_id
                    )

        except asyncio.CancelledError:
            logger.info("Daily backup task cancelled.")
            raise

        except Exception:
            logger.exception("Daily backup failed.")
            await asyncio.sleep(60)


# =====================================================
# POST INIT
# =====================================================

async def post_init(application):
    """
    Initializes database and starts the backup scheduler.
    """

    database.init_db()

    task = application.create_task(
        daily_backup_loop(application),
        name="daily_database_backup"
    )

    application.bot_data["daily_backup_task"] = task

    logger.info("Database initialized.")
    logger.info("Daily backup scheduler started.")


# =====================================================
# POST SHUTDOWN
# =====================================================

async def post_shutdown(application):
    """
    Stops the scheduled backup task safely.
    """

    task = application.bot_data.get(
        "daily_backup_task"
    )

    if task and not task.done():

        task.cancel()

        try:
            await task
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception(
                "Error while stopping backup task."
            )

    logger.info("Expose Mafia Bot shutdown completed.")


# =====================================================
# MAIN
# =====================================================

def main():

    if not config.BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN is missing. "
            "Please configure it in your hosting environment."
        )

    application = (
        Application.builder()
        .token(config.BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    # Public user handlers
    register_handlers(application)

    # Admin panel handlers
    register_admin_handlers(application)

    # Report moderation handlers
    register_moderation_handlers(application)

    # Appeal moderation handlers
    register_appeal_handlers(application)

    logger.info("All handlers registered.")
    logger.info("Starting Expose Mafia Bot...")

    application.run_polling(
        allowed_updates=[
            "message",
            "callback_query",
            "chat_member"
        ]
    )


if __name__ == "__main__":
    main()

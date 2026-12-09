import asyncio
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from telegram.ext import Application

import config
import database

from handlers import register_handlers
from admin_handlers import register_admin_handlers
from moderation_handlers import register_moderation_handlers
from appeal_handlers import register_appeal_handlers


# -------------------- LOGGING --------------------

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger(__name__)

TIMEZONE = ZoneInfo(config.TIMEZONE)


# -------------------- DAILY BACKUP --------------------

async def daily_backup_loop(application):
    """
    Automatically creates a database backup every midnight.
    Timezone is taken from config.py.
    """

    while True:
        try:
            now = datetime.now(TIMEZONE)

            tomorrow = now.date() + timedelta(days=1)

            next_backup = datetime.combine(
                tomorrow,
                datetime.strptime(
                    config.BACKUP_TIME,
                    "%H:%M"
                ).time(),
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
                raise RuntimeError("Backup function returned no file path.")

            for admin_id in config.SUPER_ADMIN_IDS:
                try:
                    with open(backup_path, "rb") as backup_file:
                        await application.bot.send_document(
                            chat_id=admin_id,
                            document=backup_file,
                            filename="expose_mafia_backup.db",
                            caption=(
                                "🗄️ *Automatic Database Backup*\n\n"
                                "Your daily Expose Mafia database backup "
                                "has been created successfully."
                            ),
                            parse_mode="Markdown"
                        )

                except Exception:
                    logger.exception(
                        "Could not send backup to admin %s",
                        admin_id
                    )

        except asyncio.CancelledError:
            logger.info("Daily backup task stopped.")
            raise

        except Exception:
            logger.exception("Daily backup failed.")
            await asyncio.sleep(60)


# -------------------- POST INIT --------------------

async def post_init(application):
    """
    Initializes database and starts background backup task.
    """

    database.init_db()

    application.create_task(
        daily_backup_loop(application),
        name="daily_database_backup"
    )

    logger.info("Database initialized.")
    logger.info("Daily backup scheduler started.")


# -------------------- POST SHUTDOWN --------------------

async def post_shutdown(application):
    """
    Stops background tasks safely.
    """

    for task in list(application._Application__create_task_tasks):
        if not task.done():
            task.cancel()

    logger.info("Bot shutdown completed.")


# -------------------- MAIN --------------------

def main():

    if not config.BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN is missing. Set it in hosting environment variables."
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
    logger.info("Expose Mafia Bot is starting...")

    application.run_polling(
        allowed_updates=["message", "callback_query", "chat_member", "my_chat_member"]
    )


if __name__ == "__main__":
    main()

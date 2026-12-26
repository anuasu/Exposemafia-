# ==========================================
# EXPOSE MAFIA - MAIN BOT
# ==========================================

import os
import asyncio
import logging

from contextlib import suppress
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from telegram.ext import Application
from telegram.error import TelegramError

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

BACKUP_TIME = getattr(
    config,
    "BACKUP_TIME",
    "00:00"
)


# ==========================================
# SUPER ADMIN HELPERS
# ==========================================

def get_super_admin_ids():

    result = []

    for admin_id in getattr(
        config,
        "SUPER_ADMIN_IDS",
        []
    ):

        try:
            admin_id = int(admin_id)

            if admin_id > 0 and admin_id not in result:
                result.append(admin_id)

        except (TypeError, ValueError):
            logger.warning(
                "Invalid Super Admin ID in config: %s",
                admin_id
            )

    return result


async def notify_super_admins(
    application,
    message
):

    for admin_id in get_super_admin_ids():

        try:

            await application.bot.send_message(
                chat_id=admin_id,
                text=message
            )

        except TelegramError:

            logger.exception(
                "Could not notify Super Admin %s",
                admin_id
            )

        except Exception:

            logger.exception(
                "Unexpected notification error for Super Admin %s",
                admin_id
            )


# ==========================================
# BACKUP HISTORY HELPERS
# ==========================================

def daily_backup_exists(backup_date):

    """
    Checks whether a daily backup for the given
    IST date has already been recorded.

    Expected backup_type:
        daily:YYYY-MM-DD
    """

    backup_type = f"daily:{backup_date}"

    try:

        checker = getattr(
            database,
            "get_backup_for_date",
            None
        )

        if callable(checker):

            result = checker(
                backup_date,
                backup_type="daily"
            )

            return bool(result)

        checker = getattr(
            database,
            "has_daily_backup_for_date",
            None
        )

        if callable(checker):

            return bool(
                checker(backup_date)
            )

        history_function = getattr(
            database,
            "get_backup_history",
            None
        )

        if callable(history_function):

            history = history_function(
                limit=500
            ) or []

            for item in history:

                if isinstance(item, dict):

                    saved_type = item.get("backup_type")

                else:

                    try:
                        saved_type = item["backup_type"]
                    except (TypeError, KeyError, IndexError):
                        saved_type = None

                if saved_type == backup_type:
                    return True

        logger.warning(
            "No compatible daily backup history checker found."
        )

        return False

    except Exception:

        logger.exception(
            "Could not check daily backup history."
        )

        # Do not create another backup blindly when
        # history cannot be checked.
        raise


def record_daily_backup(
    backup_path,
    backup_date
):

    """
    Records a successful daily backup.
    """

    database.add_backup_history(
        file_name=os.path.basename(backup_path),
        backup_type=f"daily:{backup_date}",
        created_by=None
    )


# ==========================================
# BACKUP TIME HELPERS
# ==========================================

def get_backup_clock():

    try:

        return datetime.strptime(
            BACKUP_TIME,
            "%H:%M"
        ).time()

    except (TypeError, ValueError):

        logger.exception(
            "Invalid BACKUP_TIME. Using 00:00."
        )

        return datetime.strptime(
            "00:00",
            "%H:%M"
        ).time()


def get_next_backup_datetime(now=None):

    """
    Returns the next scheduled backup datetime
    in the configured timezone.

    If today's backup time has not passed,
    today's scheduled time is returned.

    Otherwise, tomorrow's time is returned.
    """

    if now is None:
        now = datetime.now(TIMEZONE)

    backup_clock = get_backup_clock()

    today_backup = datetime.combine(
        now.date(),
        backup_clock,
        tzinfo=TIMEZONE
    )

    if now < today_backup:
        return today_backup

    tomorrow = now.date() + timedelta(days=1)

    return datetime.combine(
        tomorrow,
        backup_clock,
        tzinfo=TIMEZONE
    )


# ==========================================
# CREATE AND SEND DAILY BACKUP
# ==========================================

async def create_and_send_daily_backup(
    application,
    backup_date
):

    backup_path = None

    try:

        # Check whether this date already has
        # a successfully recorded backup.

        if daily_backup_exists(backup_date):

            logger.info(
                "Daily backup already exists for %s. Skipping.",
                backup_date
            )

            return

        logger.info(
            "Creating daily backup for %s.",
            backup_date
        )

        # Create backup directory.

        backup_dir = os.path.join(
            os.path.dirname(
                database.DATABASE_FILE
            ) or ".",
            "backups"
        )

        os.makedirs(
            backup_dir,
            exist_ok=True
        )

        # Use a date-based filename.

        backup_path = os.path.join(
            backup_dir,
            f"expose_mafia_daily_{backup_date}.db"
        )

        # Create the database backup.

        result = database.create_database_backup(
            backup_path
        )

        if not result:
            raise RuntimeError(
                "Database backup function returned no path."
            )

        if not os.path.isfile(backup_path):
            raise FileNotFoundError(
                "Backup file was not created."
            )

        if os.path.getsize(backup_path) <= 0:
            raise RuntimeError(
                "Backup file is empty."
            )

        # Record backup only after successful creation.

        record_daily_backup(
            backup_path,
            backup_date
        )

        logger.info(
            "Daily backup created successfully: %s",
            backup_path
        )

        # Send backup to Super Admins only.

        admin_ids = get_super_admin_ids()

        if not admin_ids:

            logger.warning(
                "No Super Admin IDs configured for backup delivery."
            )

            return

        success_count = 0
        failed_count = 0

        for admin_id in admin_ids:

            try:

                with open(
                    backup_path,
                    "rb"
                ) as backup_file:

                    await application.bot.send_document(
                        chat_id=admin_id,
                        document=backup_file,
                        filename=os.path.basename(backup_path),
                        caption=(
                            "🗄️ Expose Mafia - Daily Database Backup\n\n"
                            f"📅 Date: {backup_date}\n"
                            "🕛 Scheduled Time: 12:00 AM IST\n\n"
                            "✅ Your daily database backup "
                            "has been created successfully."
                        )
                    )

                success_count += 1

            except TelegramError:

                failed_count += 1

                logger.exception(
                    "Could not send daily backup to Super Admin %s",
                    admin_id
                )

            except Exception:

                failed_count += 1

                logger.exception(
                    "Unexpected backup delivery error for Super Admin %s",
                    admin_id
                )

        logger.info(
            "Daily backup delivery completed. Success: %s, Failed: %s",
            success_count,
            failed_count
        )

        # Notify admins if any file delivery failed.

        if failed_count:

            await notify_super_admins(
                application,
                (
                    "⚠️ Daily Backup Delivery Warning\n\n"
                    f"📅 Date: {backup_date}\n"
                    f"✅ Delivered: {success_count}\n"
                    f"❌ Delivery Failed: {failed_count}\n\n"
                    "The backup was created successfully, "
                    "but some Super Admins did not receive the file."
                )
            )

    except Exception as error:

        logger.exception(
            "Daily database backup failed for %s.",
            backup_date
        )

        await notify_super_admins(
            application,
            (
                "❌ Daily Database Backup Failed\n\n"
                f"📅 Date: {backup_date}\n"
                f"🕛 Scheduled Time: {BACKUP_TIME} IST\n\n"
                f"Error: {str(error)[:700]}\n\n"
                "Please check the hosting logs."
            )
        )


# ==========================================
# DAILY DATABASE BACKUP SCHEDULER
# ==========================================

async def daily_backup_loop(application):

    """
    Runs the daily database backup at the
    configured time in the configured timezone.

    Default:
        12:00 AM Asia/Kolkata
    """

    logger.info(
        "Daily backup scheduler is running. Timezone: %s",
        TIMEZONE
    )

    while True:

        try:

            now = datetime.now(TIMEZONE)

            next_backup = get_next_backup_datetime(now)

            wait_seconds = max(
                0,
                (next_backup - now).total_seconds()
            )

            logger.info(
                "Next automatic backup scheduled at: %s",
                next_backup.isoformat()
            )

            await asyncio.sleep(
                wait_seconds
            )

            # Use the scheduled date, not the date
            # when the task happens to resume.

            backup_date = next_backup.date().isoformat()

            logger.info(
                "Daily backup time reached for %s.",
                backup_date
            )

            await create_and_send_daily_backup(
                application,
                backup_date
            )

            # The next loop calculates the next
            # actual scheduled occurrence.

        except asyncio.CancelledError:

            logger.info(
                "Daily backup task stopped."
            )

            raise

        except Exception:

            logger.exception(
                "Unexpected error in daily backup scheduler."
            )

            await asyncio.sleep(60)


# ==========================================
# POST INITIALIZATION
# ==========================================

async def post_init(application):

    # Initialize database before scheduler starts.

    database.init_db()

    logger.info(
        "Database initialized successfully."
    )

    # Start daily backup task.

    backup_task = application.create_task(
        daily_backup_loop(application),
        name="daily_database_backup"
    )

    application.bot_data[
        "daily_backup_task"
    ] = backup_task

    logger.info(
        "Daily backup scheduler started successfully."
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

    # Register privileged/admin callbacks first so user callback patterns
    # cannot intercept an admin action in the same handler group.
    register_admin_handlers(application)

    register_moderation_handlers(application)

    register_appeal_handlers(application)

    # Register user handlers after admin and moderation routes.
    register_handlers(application)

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

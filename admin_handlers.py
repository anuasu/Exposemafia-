# =====================================================
# EXPOSE MAFIA - ADMIN HANDLERS
# =====================================================

import os
import html
import logging
import asyncio
import tempfile

from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)

from telegram.constants import ParseMode
from telegram.error import TelegramError

from telegram.ext import (
    ContextTypes,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ChatMemberHandler,
    filters,
)

import config
import database


logger = logging.getLogger(__name__)

TIMEZONE = ZoneInfo(
    getattr(config, "TIMEZONE", "Asia/Kolkata")
)


# =====================================================
# HELPERS
# =====================================================

def esc(value):
    return html.escape(
        str(value if value is not None else "N/A")
    )


def is_super_admin(user_id):
    return user_id in config.SUPER_ADMIN_IDS


def is_moderator(user_id):
    try:
        return database.is_moderator(user_id)
    except Exception:
        logger.exception("Moderator check failed")
        return False


def is_admin(user_id):
    return (
        is_super_admin(user_id)
        or is_moderator(user_id)
    )


def private_admin_only(update):

    return bool(
        update.effective_chat
        and update.effective_chat.type == "private"
        and update.effective_user
        and is_admin(update.effective_user.id)
    )


def admin_keyboard(super_admin=False):

    rows = [
        [
            InlineKeyboardButton(
                "📊 Dashboard",
                callback_data="dashboard"
            )
        ],
        [
            InlineKeyboardButton(
                "📋 Report Management",
                callback_data="report_management"
            )
        ],
        [
            InlineKeyboardButton(
                "⚖️ Appeal Management",
                callback_data="appeal_management"
            )
        ],
        [
            InlineKeyboardButton(
                "📢 Broadcast",
                callback_data="broadcast_menu"
            )
        ],
    ]

    if super_admin:

        rows.extend([
            [
                InlineKeyboardButton(
                    "👮 Moderator Management",
                    callback_data="admin_management"
                )
            ],
            [
                InlineKeyboardButton(
                    "🖼 Banner Management",
                    callback_data="banner_management"
                )
            ],
            [
                InlineKeyboardButton(
                    "👥 Group Management",
                    callback_data="group_management"
                )
            ],
            [
                InlineKeyboardButton(
                    "💾 Backup & Restore",
                    callback_data="backup_menu"
                )
            ],
        ])

    rows.append([
        InlineKeyboardButton(
            "❌ Close",
            callback_data="close_admin"
        )
    ])

    return InlineKeyboardMarkup(rows)


def admin_back_keyboard():

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "⬅️ Admin Panel",
                callback_data="admin_panel"
            )
        ]
    ])


def cancel_keyboard():

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel_admin_action"
            )
        ]
    ])


async def show_admin_message(
    query,
    text,
    markup=None
):

    try:

        await query.edit_message_text(
            text=text,
            reply_markup=markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

    except TelegramError:

        try:

            await query.message.reply_text(
                text=text,
                reply_markup=markup,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )

        except TelegramError:
            logger.exception("Unable to display admin message")


async def deny(query):

    await query.answer(
        "You don't have permission to use this option.",
        show_alert=True
    )


async def log_admin_action(
    context,
    admin_id,
    action,
    details=""
):

    try:

        database.log_admin_activity(
            admin_id=admin_id,
            action=action,
            details=details
        )

    except Exception:
        logger.exception("Admin activity logging failed")


def get_user_id_from_row(user):

    if isinstance(user, dict):
        return user.get("user_id")

    return user[0]


# =====================================================
# ADMIN PANEL
# =====================================================

async def admin_panel(update, context):

    if update.callback_query:

        query = update.callback_query
        await query.answer()

        user_id = query.from_user.id

    else:

        user_id = update.effective_user.id

    if update.effective_chat.type != "private":

        if update.effective_message:

            await update.effective_message.reply_text(
                "Please use the admin panel in private chat."
            )

        return

    if not is_admin(user_id):

        if update.callback_query:
            await deny(update.callback_query)

        elif update.effective_message:

            await update.effective_message.reply_text(
                "You are not authorized to access the admin panel."
            )

        return

    role = (
        "Super Admin"
        if is_super_admin(user_id)
        else "Moderator"
    )

    text = (
        "<b>🛡 Expose Mafia Admin Panel</b>\n\n"
        f"Admin ID: <code>{user_id}</code>\n"
        f"Role: <b>{role}</b>\n\n"
        "Select an option:"
    )

    markup = admin_keyboard(
        is_super_admin(user_id)
    )

    if update.callback_query:

        await show_admin_message(
            update.callback_query,
            text,
            markup
        )

    else:

        await update.effective_message.reply_text(
            text,
            reply_markup=markup,
            parse_mode=ParseMode.HTML
        )


async def close_admin(update, context):

    query = update.callback_query
    await query.answer()

    if not is_admin(query.from_user.id):
        await deny(query)
        return

    try:
        await query.message.delete()

    except TelegramError:

        await show_admin_message(
            query,
            "Admin panel closed."
        )


async def cancel_admin_action(update, context):

    query = update.callback_query
    await query.answer()

    if not is_admin(query.from_user.id):
        await deny(query)
        return

    for key in [
        "admin_state",
        "pending_remove_moderator",
        "broadcast_text",
        "restore_path",
    ]:

        context.user_data.pop(key, None)

    await show_admin_message(
        query,
        "Action cancelled.",
        admin_keyboard(
            is_super_admin(query.from_user.id)
        )
    )


# =====================================================
# DASHBOARD
# =====================================================

async def dashboard(update, context):

    query = update.callback_query
    await query.answer()

    if not is_admin(query.from_user.id):
        await deny(query)
        return

    stats = database.get_dashboard_stats() or {}

    moderators = database.get_all_moderators() or []

    text = (
        "<b>📊 Admin Dashboard</b>\n\n"
        f"👥 Total Users: <b>{stats.get('total_users', 0)}</b>\n"
        f"📄 Total Reports: <b>{stats.get('total_reports', 0)}</b>\n"
        f"⏳ Pending Reports: <b>{stats.get('pending_reports', 0)}</b>\n"
        f"✅ Approved Reports: <b>{stats.get('approved_reports', 0)}</b>\n"
        f"❌ Rejected Reports: <b>{stats.get('rejected_reports', 0)}</b>\n"
        f"🛡 Appeal Cleared: <b>{stats.get('appeal_cleared_reports', 0)}</b>\n"
        f"📩 Pending Appeals: <b>{stats.get('pending_appeals', 0)}</b>\n"
        f"👮 Moderators: <b>{len(moderators)}</b>\n"
        f"👥 Managed Groups: <b>{stats.get('total_groups', 0)}</b>"
    )

    await show_admin_message(
        query,
        text,
        admin_back_keyboard()
    )


# =====================================================
# MODERATOR MANAGEMENT
# =====================================================

async def moderator_management(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "➕ Add Moderator",
                callback_data="add_moderator"
            )
        ],
        [
            InlineKeyboardButton(
                "➖ Remove Moderator",
                callback_data="remove_moderator"
            )
        ],
        [
            InlineKeyboardButton(
                "📋 Moderator List",
                callback_data="moderator_list"
            )
        ],
        [
            InlineKeyboardButton(
                "👑 Super Admin List",
                callback_data="super_admin_list"
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Admin Panel",
                callback_data="admin_panel"
            )
        ]
    ])

    await show_admin_message(
        query,
        "<b>👮 Moderator Management</b>\n\nSelect an option:",
        markup
    )


async def add_moderator(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    context.user_data["admin_state"] = "add_moderator"

    await show_admin_message(
        query,
        "Send the Telegram numeric User ID of the new moderator.",
        cancel_keyboard()
    )


async def moderator_list(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    moderators = database.get_all_moderators() or []

    if not moderators:

        await show_admin_message(
            query,
            "No moderators found.",
            admin_back_keyboard()
        )

        return

    lines = ["<b>👮 Moderator List</b>\n"]

    for moderator in moderators:

        user_id = moderator.get("user_id")

        username = moderator.get("username")

        if username:
            lines.append(
                f"• <code>{user_id}</code> — @{esc(username)}"
            )
        else:
            lines.append(
                f"• <code>{user_id}</code>"
            )

    await show_admin_message(
        query,
        "\n".join(lines),
        InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data="admin_management"
                )
            ]
        ])
    )


async def super_admin_list(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    lines = ["<b>👑 Super Admins</b>\n"]

    for user_id in config.SUPER_ADMIN_IDS:

        lines.append(
            f"• <code>{user_id}</code>"
        )

    await show_admin_message(
        query,
        "\n".join(lines),
        InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data="admin_management"
                )
            ]
        ])
    )


async def remove_moderator(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    moderators = database.get_all_moderators() or []

    rows = []

    for moderator in moderators:

        user_id = moderator.get("user_id")

        rows.append([
            InlineKeyboardButton(
                f"➖ Remove {user_id}",
                callback_data=f"remove_mod_{user_id}"
            )
        ])

    rows.append([
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="admin_management"
        )
    ])

    if not moderators:

        await show_admin_message(
            query,
            "No moderators available to remove.",
            admin_back_keyboard()
        )

        return

    await show_admin_message(
        query,
        "<b>Select moderator to remove:</b>",
        InlineKeyboardMarkup(rows)
    )


async def select_remove_moderator(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    try:

        user_id = int(
            query.data.replace("remove_mod_", "")
        )

    except ValueError:

        await query.answer(
            "Invalid user ID.",
            show_alert=True
        )

        return

    context.user_data["pending_remove_moderator"] = user_id

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Confirm Remove",
                callback_data="confirm_remove_moderator"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel_admin_action"
            )
        ]
    ])

    await show_admin_message(
        query,
        f"Remove moderator <code>{user_id}</code>?",
        markup
    )


async def confirm_remove_moderator(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    user_id = context.user_data.pop(
        "pending_remove_moderator",
        None
    )

    if not user_id:

        await show_admin_message(
            query,
            "No moderator selected.",
            admin_back_keyboard()
        )

        return

    try:

        removed = database.remove_moderator(user_id)

        if not removed:

            await show_admin_message(
                query,
                "Moderator was not found.",
                admin_back_keyboard()
            )

            return

        await log_admin_action(
            context,
            query.from_user.id,
            "REMOVE_MODERATOR",
            str(user_id)
        )

        await show_admin_message(
            query,
            f"✅ Moderator <code>{user_id}</code> removed.",
            admin_back_keyboard()
        )

    except Exception:

        logger.exception("Moderator removal failed")

        await show_admin_message(
            query,
            "Unable to remove moderator.",
            admin_back_keyboard()
        )


# =====================================================
# BROADCAST
# =====================================================

async def broadcast_menu(update, context):

    query = update.callback_query
    await query.answer()

    if not is_admin(query.from_user.id):
        await deny(query)
        return

    context.user_data["admin_state"] = "broadcast_message"

    await show_admin_message(
        query,
        "<b>📢 Broadcast</b>\n\n"
        "Send the text message you want to broadcast "
        "to all registered bot users.",
        cancel_keyboard()
    )


async def receive_broadcast(update, context):

    if not is_admin(update.effective_user.id):
        return

    if context.user_data.get("admin_state") != "broadcast_message":
        return

    message = update.message

    if not message or not message.text:
        await message.reply_text(
            "Please send a text message for broadcast."
        )
        return

    context.user_data["broadcast_text"] = message.text
    context.user_data["admin_state"] = "broadcast_confirm"

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Send Broadcast",
                callback_data="confirm_broadcast"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel_admin_action"
            )
        ]
    ])

    await message.reply_text(
        "<b>Broadcast Preview</b>\n\n"
        f"{esc(message.text)}",
        reply_markup=markup,
        parse_mode=ParseMode.HTML
    )


async def confirm_broadcast(update, context):

    query = update.callback_query
    await query.answer()

    if not is_admin(query.from_user.id):
        await deny(query)
        return

    if context.user_data.get("admin_state") != "broadcast_confirm":

        await show_admin_message(
            query,
            "Broadcast session expired.",
            admin_back_keyboard()
        )

        return

    text = context.user_data.get("broadcast_text")

    if not text:

        await show_admin_message(
            query,
            "No broadcast message found.",
            admin_back_keyboard()
        )

        return

    users = database.get_all_users() or []

    success = 0
    failed = 0

    await show_admin_message(
        query,
        "⏳ Broadcast started. Please wait..."
    )

    for user in users:

        user_id = get_user_id_from_row(user)

        if not user_id:
            failed += 1
            continue

        try:

            await context.bot.send_message(
                chat_id=user_id,
                text=text
            )

            success += 1

        except TelegramError:
            failed += 1

        await asyncio.sleep(
            getattr(config, "BROADCAST_DELAY", 0.05)
        )

    context.user_data.pop("admin_state", None)
    context.user_data.pop("broadcast_text", None)

    await query.message.reply_text(
        "<b>✅ Broadcast Completed</b>\n\n"
        f"👤 Total Users: <b>{len(users)}</b>\n"
        f"✅ Successful: <b>{success}</b>\n"
        f"❌ Failed: <b>{failed}</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=admin_back_keyboard()
    )

    await log_admin_action(
        context,
        query.from_user.id,
        "BROADCAST",
        f"Success: {success}, Failed: {failed}"
    )


# =====================================================
# BACKUP & RESTORE
# =====================================================

async def backup_menu(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "💾 Create Backup",
                callback_data="create_backup"
            )
        ],
        [
            InlineKeyboardButton(
                "♻️ Restore Backup",
                callback_data="restore_backup"
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Admin Panel",
                callback_data="admin_panel"
            )
        ]
    ])

    await show_admin_message(
        query,
        "<b>💾 Backup & Restore</b>\n\nSelect an option:",
        markup
    )


async def create_backup(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    backup_path = None

    try:

        backup_dir = os.path.join(
            os.path.dirname(database.DATABASE_FILE) or ".",
            "backups"
        )

        os.makedirs(backup_dir, exist_ok=True)

        timestamp = datetime.now(
            TIMEZONE
        ).strftime("%Y%m%d_%H%M%S")

        backup_path = os.path.join(
            backup_dir,
            f"expose_mafia_{timestamp}.db"
        )

        database.create_database_backup(
            backup_path
        )

        if not os.path.exists(backup_path):
            raise FileNotFoundError(
                "Backup file was not created."
            )

        database.add_backup_history(
            file_name=os.path.basename(backup_path),
            backup_type="Manual",
            created_by=query.from_user.id
        )

        with open(backup_path, "rb") as backup_file:

            await context.bot.send_document(
                chat_id=query.from_user.id,
                document=backup_file,
                filename=os.path.basename(backup_path),
                caption="✅ Expose Mafia Database Backup"
            )

        await log_admin_action(
            context,
            query.from_user.id,
            "CREATE_BACKUP",
            os.path.basename(backup_path)
        )

        await show_admin_message(
            query,
            "✅ Backup created and sent to your private chat.",
            admin_back_keyboard()
        )

    except Exception:

        logger.exception("Backup creation failed")

        await show_admin_message(
            query,
            "❌ Backup creation failed. Check server logs.",
            admin_back_keyboard()
        )


async def restore_backup(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    context.user_data["admin_state"] = "restore_backup"

    await show_admin_message(
        query,
        "<b>♻️ Restore Backup</b>\n\n"
        "Send the SQLite database backup file as a document.\n\n"
        "Only a valid Expose Mafia database backup can be restored.",
        cancel_keyboard()
    )


async def receive_restore_backup(update, context):

    if not is_super_admin(update.effective_user.id):
        return

    if context.user_data.get("admin_state") != "restore_backup":
        return

    document = update.message.document

    if not document:

        await update.message.reply_text(
            "Please send a database file as a document."
        )

        return

    filename = document.file_name or ""

    if not filename.lower().endswith(
        (".db", ".sqlite", ".sqlite3")
    ):

        await update.message.reply_text(
            "Invalid file. Please send an SQLite database backup."
        )

        return

    file = await context.bot.get_file(
        document.file_id
    )

    backup_path = os.path.join(
        tempfile.gettempdir(),
        f"expose_restore_{update.effective_user.id}.db"
    )

    await file.download_to_drive(
        backup_path
    )

    try:

        if not database.validate_backup_file(backup_path):

            os.remove(backup_path)

            await update.message.reply_text(
                "Invalid database backup. Restore cancelled."
            )

            return

        context.user_data["restore_path"] = backup_path
        context.user_data["admin_state"] = "restore_confirm"

        markup = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "✅ Confirm Restore",
                    callback_data="confirm_restore"
                )
            ],
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data="cancel_admin_action"
                )
            ]
        ])

        await update.message.reply_text(
            "<b>⚠️ Restore Confirmation</b>\n\n"
            "The current database will be replaced by this backup.\n"
            "A safety backup of the current database will be created first.\n\n"
            "Continue?",
            reply_markup=markup,
            parse_mode=ParseMode.HTML
        )

    except Exception:

        logger.exception("Backup validation failed")

        await update.message.reply_text(
            "Backup validation failed."
        )


async def confirm_restore(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    if context.user_data.get("admin_state") != "restore_confirm":

        await show_admin_message(
            query,
            "Restore session expired.",
            admin_back_keyboard()
        )

        return

    backup_path = context.user_data.get("restore_path")

    try:

        if not backup_path or not os.path.exists(backup_path):
            raise FileNotFoundError(
                "Backup file not found."
            )

        database.restore_database_backup(
            backup_path
        )

        await log_admin_action(
            context,
            query.from_user.id,
            "RESTORE_BACKUP",
            os.path.basename(backup_path)
        )

        await show_admin_message(
            query,
            "✅ Database restore completed.",
            admin_back_keyboard()
        )

    except Exception:

        logger.exception("Database restore failed")

        await show_admin_message(
            query,
            "❌ Database restore failed. Check server logs.",
            admin_back_keyboard()
        )

    finally:

        context.user_data.pop("admin_state", None)
        context.user_data.pop("restore_path", None)

        if backup_path and os.path.exists(backup_path):

            try:
                os.remove(backup_path)

            except OSError:
                pass


# =====================================================
# GROUP MANAGEMENT
# =====================================================

async def group_management(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "➕ Add Group",
                callback_data="add_group"
            )
        ],
        [
            InlineKeyboardButton(
                "➖ Remove Group",
                callback_data="remove_group"
            )
        ],
        [
            InlineKeyboardButton(
                "📋 Group List",
                callback_data="group_list"
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Admin Panel",
                callback_data="admin_panel"
            )
        ]
    ])

    await show_admin_message(
        query,
        "<b>👥 Group Management</b>\n\nSelect an option:",
        markup
    )


async def add_group(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    groups = database.get_all_groups() or []
    if not groups:
        message = (
            "<b>➕ Add Group</b>\n\n"
            "No groups have been detected yet. Add this bot to a group; "
            "it will be detected and listed here automatically.\n\n"
            "Then promote the bot to Administrator from that group's Telegram settings."
        )
    else:
        message = (
            "<b>➕ Detected Groups</b>\n\n"
            + "\n".join(
                f"• {esc(g.get('group_name'))} — <code>{esc(g.get('group_id'))}</code>"
                for g in groups
            )
            + "\n\nTo enable admin features, promote the bot to Administrator "
              "inside the selected group using Telegram group settings."
        )

    await show_admin_message(query, message, admin_back_keyboard())


async def remove_group(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    context.user_data["admin_state"] = "remove_group"

    await show_admin_message(
        query,
        "Send the Chat ID of the group you want to remove.",
        cancel_keyboard()
    )


async def group_list(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    groups = database.get_all_groups() or []

    if not groups:

        await show_admin_message(
            query,
            "No groups found.",
            admin_back_keyboard()
        )

        return

    lines = ["<b>👥 Group List</b>\n"]

    for group in groups:

        group_id = group.get("group_id")
        group_name = group.get("group_name")
        group_link = group.get("group_link")

        lines.append(
            f"• <b>{esc(group_name)}</b>\n"
            f"ID: <code>{esc(group_id)}</code>"
        )

        if group_link:
            lines.append(
                f"Link: {esc(group_link)}"
            )

        lines.append("")

    await show_admin_message(
        query,
        "\n".join(lines),
        admin_back_keyboard()
    )


# =====================================================
# BANNER MANAGEMENT
# =====================================================

async def banner_management(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🖼 Set Welcome Banner",
                callback_data="set_welcome_banner"
            )
        ],
        [
            InlineKeyboardButton(
                "🖼 Set Exposure Banner",
                callback_data="set_exposure_banner"
            )
        ],
        [
            InlineKeyboardButton(
                "🖼 Set Appeal Cleared Banner",
                callback_data="set_appeal_banner"
            )
        ],
        [
            InlineKeyboardButton(
                "🗑 Remove Welcome Banner",
                callback_data="remove_welcome_banner"
            )
        ],
        [
            InlineKeyboardButton(
                "🗑 Remove Exposure Banner",
                callback_data="remove_exposure_banner"
            )
        ],
        [
            InlineKeyboardButton(
                "🗑 Remove Appeal Banner",
                callback_data="remove_appeal_banner"
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Admin Panel",
                callback_data="admin_panel"
            )
        ]
    ])

    await show_admin_message(
        query,
        "<b>🖼 Banner Management</b>\n\n"
        "Select the banner you want to update or remove.",
        markup
    )


async def set_banner(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    banner_type = query.data.replace(
        "set_", ""
    ).replace(
        "_banner", ""
    )

    if banner_type not in {
        "welcome",
        "exposure",
        "appeal"
    }:
        await query.answer(
            "Invalid banner type.",
            show_alert=True
        )
        return

    context.user_data["admin_state"] = (
        f"set_{banner_type}_banner"
    )

    await show_admin_message(
        query,
        f"<b>🖼 Set {banner_type.title()} Banner</b>\n\n"
        "Send the new banner as a photo.",
        cancel_keyboard()
    )


async def remove_banner(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    banner_type = query.data.replace(
        "remove_", ""
    ).replace(
        "_banner", ""
    )

    if banner_type not in {
        "welcome",
        "exposure",
        "appeal"
    }:

        await query.answer(
            "Invalid banner type.",
            show_alert=True
        )

        return

    try:

        removed = database.remove_banner(
            banner_type
        )

        if removed:

            message = (
                f"✅ {banner_type.title()} banner removed."
            )

        else:

            message = (
                f"No {banner_type.title()} banner was saved."
            )

        await log_admin_action(
            context,
            query.from_user.id,
            "REMOVE_BANNER",
            banner_type
        )

        await show_admin_message(
            query,
            message,
            admin_back_keyboard()
        )

    except Exception:

        logger.exception("Banner removal failed")

        await show_admin_message(
            query,
            "Unable to remove banner.",
            admin_back_keyboard()
        )


async def receive_banner_photo(update, context):

    if not is_super_admin(update.effective_user.id):
        return

    state = context.user_data.get("admin_state")

    banner_types = {
        "set_welcome_banner": "welcome",
        "set_exposure_banner": "exposure",
        "set_appeal_banner": "appeal",
    }

    if state not in banner_types:
        return

    banner_type = banner_types[state]

    if not update.message.photo:
        return

    file_id = update.message.photo[-1].file_id

    try:

        database.set_banner(
            banner_type,
            file_id
        )

        context.user_data.pop(
            "admin_state",
            None
        )

        await log_admin_action(
            context,
            update.effective_user.id,
            "SET_BANNER",
            banner_type
        )

        await update.message.reply_text(
            f"✅ <b>{banner_type.title()} banner saved successfully.</b>\n\n"
            "The banner is stored permanently in the database.",
            parse_mode=ParseMode.HTML,
            reply_markup=admin_keyboard(True)
        )

    except Exception:

        logger.exception("Banner saving failed")

        await update.message.reply_text(
            "❌ Unable to save banner. Please check server logs."
        )


# =====================================================
# ADMIN TEXT ROUTER
# =====================================================

async def admin_text_router(update, context):

    if not update.message:
        return

    if not is_admin(update.effective_user.id):
        return

    state = context.user_data.get("admin_state")

    text = (
        update.message.text or ""
    ).strip()

    # -----------------------------
    # ADD MODERATOR
    # -----------------------------

    if state == "add_moderator":

        if not is_super_admin(update.effective_user.id):
            return

        try:

            user_id = int(text)

            if user_id <= 0:
                raise ValueError

            if is_super_admin(user_id):

                await update.message.reply_text(
                    "This user is already a Super Admin."
                )

                return

            added = database.add_moderator(
                user_id=user_id,
                added_by=update.effective_user.id
            )

            if not added:

                await update.message.reply_text(
                    "This user is already a moderator."
                )

                return

            context.user_data.pop(
                "admin_state",
                None
            )

            await log_admin_action(
                context,
                update.effective_user.id,
                "ADD_MODERATOR",
                str(user_id)
            )

            await update.message.reply_text(
                f"✅ Moderator added: <code>{user_id}</code>",
                parse_mode=ParseMode.HTML,
                reply_markup=admin_keyboard(True)
            )

        except ValueError:

            await update.message.reply_text(
                "Please enter a valid numeric Telegram User ID."
            )

        except Exception:

            logger.exception("Add moderator failed")

            await update.message.reply_text(
                "Unable to add moderator. Check database logs."
            )

        return

    # -----------------------------
    # ADD GROUP
    # -----------------------------

    if state == "add_group":

        if not is_super_admin(update.effective_user.id):
            return

        try:

            group_id = int(text)

            if group_id >= 0:
                raise ValueError

            database.add_group(
                group_id=group_id,
                group_name="Managed Group",
                group_link=None
            )

            context.user_data.pop(
                "admin_state",
                None
            )

            await log_admin_action(
                context,
                update.effective_user.id,
                "ADD_GROUP",
                str(group_id)
            )

            await update.message.reply_text(
                f"✅ Group added: <code>{group_id}</code>",
                parse_mode=ParseMode.HTML,
                reply_markup=admin_keyboard(True)
            )

        except ValueError:

            await update.message.reply_text(
                "Please enter a valid negative Telegram Chat ID."
            )

        except Exception:

            logger.exception("Add group failed")

            await update.message.reply_text(
                "Unable to add group."
            )

        return

    # -----------------------------
    # REMOVE GROUP
    # -----------------------------

    if state == "remove_group":

        if not is_super_admin(update.effective_user.id):
            return

        try:

            group_id = int(text)

            removed = database.remove_group(
                group_id
            )

            context.user_data.pop(
                "admin_state",
                None
            )

            await log_admin_action(
                context,
                update.effective_user.id,
                "REMOVE_GROUP",
                str(group_id)
            )

            result = (
                "✅ Group removed."
                if removed
                else "Group was not found."
            )

            await update.message.reply_text(
                result,
                reply_markup=admin_keyboard(True)
            )

        except ValueError:

            await update.message.reply_text(
                "Please enter a valid Chat ID."
            )

        except Exception:

            logger.exception("Remove group failed")

            await update.message.reply_text(
                "Unable to remove group."
            )

        return

    # -----------------------------
    # BROADCAST
    # -----------------------------

    if state == "broadcast_message":

        await receive_broadcast(
            update,
            context
        )

        return


async def track_bot_group(update, context):
    """Automatically remember groups where the bot is added or removed."""
    change = update.my_chat_member
    if not change:
        return
    chat = change.chat
    if chat.type not in ("group", "supergroup"):
        return

    new_status = change.new_chat_member.status
    try:
        if new_status in ("member", "administrator"):
            link = None
            if getattr(chat, "username", None):
                link = f"https://t.me/{chat.username}"
            database.add_group(
                group_id=chat.id,
                group_name=chat.title or "Unnamed Group",
                group_link=link
            )
            logger.info("Tracked bot group: %s (%s), status=%s", chat.title, chat.id, new_status)
        elif new_status in ("left", "kicked"):
            database.remove_group(chat.id)
            logger.info("Bot removed from group: %s (%s)", chat.title, chat.id)
    except Exception:
        logger.exception("Could not update tracked group list")


# =====================================================
# REGISTER ADMIN HANDLERS
# =====================================================

def register_admin_handlers(application):

    # Automatically track groups when the bot is added, promoted, or removed.
    application.add_handler(
        ChatMemberHandler(track_bot_group, ChatMemberHandler.MY_CHAT_MEMBER)
    )

    # Admin command

    application.add_handler(
        CommandHandler(
            "admin",
            admin_panel
        )
    )

    # Main panel

    application.add_handler(
        CallbackQueryHandler(
            admin_panel,
            pattern=r"^admin_panel$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            close_admin,
            pattern=r"^close_admin$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel_admin_action,
            pattern=r"^cancel_admin_action$"
        )
    )

    # Dashboard

    application.add_handler(
        CallbackQueryHandler(
            dashboard,
            pattern=r"^dashboard$"
        )
    )

    # Moderator management

    application.add_handler(
        CallbackQueryHandler(
            moderator_management,
            pattern=r"^admin_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            add_moderator,
            pattern=r"^add_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            remove_moderator,
            pattern=r"^remove_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            moderator_list,
            pattern=r"^moderator_list$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            super_admin_list,
            pattern=r"^super_admin_list$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            select_remove_moderator,
            pattern=r"^remove_mod_[0-9]+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            confirm_remove_moderator,
            pattern=r"^confirm_remove_moderator$"
        )
    )

    # Broadcast

    application.add_handler(
        CallbackQueryHandler(
            broadcast_menu,
            pattern=r"^broadcast_menu$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            confirm_broadcast,
            pattern=r"^confirm_broadcast$"
        )
    )

    # Backup

    application.add_handler(
        CallbackQueryHandler(
            backup_menu,
            pattern=r"^backup_menu$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            create_backup,
            pattern=r"^create_backup$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            restore_backup,
            pattern=r"^restore_backup$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            confirm_restore,
            pattern=r"^confirm_restore$"
        )
    )

    # Groups

    application.add_handler(
        CallbackQueryHandler(
            group_management,
            pattern=r"^group_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            add_group,
            pattern=r"^add_group$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            remove_group,
            pattern=r"^remove_group$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            group_list,
            pattern=r"^group_list$"
        )
    )

    # Banners

    application.add_handler(
        CallbackQueryHandler(
            banner_management,
            pattern=r"^banner_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            set_banner,
            pattern=r"^set_(welcome_banner|exposure_banner|appeal_banner)$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            remove_banner,
            pattern=r"^remove_(welcome_banner|exposure_banner|appeal_banner)$"
        )
    )

    # Admin photo and document handlers.
    # Group 1 prevents conflict with public message router.

    application.add_handler(
        MessageHandler(
            filters.PHOTO,
            receive_banner_photo
        ),
        group=1
    )

    application.add_handler(
        MessageHandler(
            filters.Document.ALL,
            receive_restore_backup
        ),
        group=1
    )

    # Admin text router.
    # Must be in group 1 because public router uses group 0.

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            admin_text_router
        ),
        group=1
    )

    logger.info("Admin handlers registered successfully.")

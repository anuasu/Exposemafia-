import os
import logging
import sqlite3
import html
import tempfile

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
    ConversationHandler,
    filters,
)

import config
import database
import keyboards


logger = logging.getLogger(__name__)

ADMIN_STATES = {
    "add_moderator",
    "remove_moderator",
    "broadcast_message",
    "broadcast_confirm",
    "restore_backup",
    "restore_confirm",
    "add_group",
    "remove_group",
    "set_welcome_banner",
    "set_exposure_banner",
    "set_appeal_banner",
}


# =====================================================
# HELPERS
# =====================================================

def esc(value):
    return html.escape(str(value if value is not None else "N/A"))


def is_super_admin(user_id):
    return user_id in config.SUPER_ADMIN_IDS


def is_moderator(user_id):
    try:
        return database.is_moderator(user_id)
    except Exception:
        logger.exception("Moderator check failed")
        return False


def is_admin(user_id):
    return is_super_admin(user_id) or is_moderator(user_id)


def private_admin_only(update):
    return bool(
        update.effective_chat
        and update.effective_chat.type == "private"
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


async def show_admin_message(query, text, markup=None):
    try:
        await query.edit_message_text(
            text=text,
            reply_markup=markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )
    except TelegramError:
        await query.message.reply_text(
            text=text,
            reply_markup=markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )


async def deny(query):
    await query.answer(
        "You don't have permission to use this option.",
        show_alert=True
    )


async def log_admin_action(context, admin_id, action, details=""):
    try:
        database.log_admin_activity(
            admin_id=admin_id,
            action=action,
            details=details
        )
    except Exception:
        logger.exception("Admin activity logging failed")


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

    if not update.effective_chat or update.effective_chat.type != "private":
        if update.effective_message:
            await update.effective_message.reply_text(
                "Please use the admin panel in private chat."
            )
        return

    if not is_admin(user_id):
        if update.effective_message:
            await update.effective_message.reply_text(
                "You are not authorized to access the admin panel."
            )
        elif update.callback_query:
            await deny(update.callback_query)
        return

    text = (
        "<b>🛡 Expose Mafia Admin Panel</b>\n\n"
        f"Admin ID: <code>{user_id}</code>\n"
        f"Role: <b>{'Super Admin' if is_super_admin(user_id) else 'Moderator'}</b>\n\n"
        "Select an option:"
    )

    markup = admin_keyboard(is_super_admin(user_id))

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

    try:
        await query.message.delete()
    except TelegramError:
        await show_admin_message(
            query,
            "Admin panel closed."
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

    text = (
        "<b>📊 Admin Dashboard</b>\n\n"
        f"👥 Total Users: <b>{stats.get('total_users', 0)}</b>\n"
        f"📄 Total Reports: <b>{stats.get('total_reports', 0)}</b>\n"
        f"⏳ Pending Reports: <b>{stats.get('pending_reports', 0)}</b>\n"
        f"✅ Approved Reports: <b>{stats.get('approved_reports', 0)}</b>\n"
        f"❌ Rejected Reports: <b>{stats.get('rejected_reports', 0)}</b>\n"
        f"🛡 Appeal Cleared: <b>{stats.get('appeal_cleared_reports', 0)}</b>\n"
        f"📩 Pending Appeals: <b>{stats.get('pending_appeals', 0)}</b>\n"
        f"👮 Moderators: <b>{stats.get('total_moderators', 0)}</b>"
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
        InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data="cancel_admin_action"
                )
            ]
        ])
    )


async def moderator_list(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    moderators = database.get_moderators() or []

    if not moderators:
        await show_admin_message(
            query,
            "No moderators found.",
            admin_back_keyboard()
        )
        return

    lines = ["<b>👮 Moderator List</b>\n"]

    for moderator in moderators:
        user_id = (
            moderator.get("user_id")
            if isinstance(moderator, dict)
            else moderator[0]
        )

        lines.append(f"• <code>{user_id}</code>")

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
        lines.append(f"• <code>{user_id}</code>")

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

    moderators = database.get_moderators() or []

    rows = []

    for moderator in moderators:
        user_id = (
            moderator.get("user_id")
            if isinstance(moderator, dict)
            else moderator[0]
        )

        rows.append([
            InlineKeyboardButton(
                f"Remove {user_id}",
                callback_data=f"remove_mod_{user_id}"
            )
        ])

    rows.append([
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="admin_management"
        )
    ])

    if not rows or len(rows) == 1:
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
        user_id = int(query.data.replace("remove_mod_", ""))
    except ValueError:
        await query.answer("Invalid user ID.", show_alert=True)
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
        database.remove_moderator(user_id)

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
        "📢 <b>Broadcast</b>\n\n"
        "Send the message you want to broadcast to all bot users.\n"
        "Text messages are supported in this version.",
        InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data="cancel_admin_action"
                )
            ]
        ])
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

        user_id = (
            user.get("user_id")
            if isinstance(user, dict)
            else user[0]
        )

        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=text
            )
            success += 1

        except TelegramError:
            failed += 1

        await context.application.create_task(
            context.application.process_update(
                Update(update_id=0)
            )
        ) if False else asyncio_sleep()

    context.user_data.pop("admin_state", None)
    context.user_data.pop("broadcast_text", None)

    await query.message.reply_text(
        "✅ <b>Broadcast Completed</b>\n\n"
        f"Successful: <b>{success}</b>\n"
        f"Failed: <b>{failed}</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=admin_back_keyboard()
    )

    await log_admin_action(
        context,
        query.from_user.id,
        "BROADCAST",
        f"Success: {success}, Failed: {failed}"
    )


async def asyncio_sleep():
    import asyncio
    await asyncio.sleep(
        getattr(config, "BROADCAST_DELAY", 0.05)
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
        backup_path = database.create_database_backup()

        if not backup_path or not os.path.exists(backup_path):
            raise FileNotFoundError("Backup file was not created.")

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
            "❌ Backup creation failed.",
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
        "Send the SQLite database backup file as a document.\n\n"
        "Only a valid Expose Mafia database backup can be restored.",
        InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data="cancel_admin_action"
                )
            ]
        ])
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

    if not document.file_name.lower().endswith((".db", ".sqlite", ".sqlite3")):
        await update.message.reply_text(
            "Invalid file. Please send an SQLite database backup."
        )
        return

    file = await context.bot.get_file(document.file_id)

    temp_dir = tempfile.gettempdir()
    backup_path = os.path.join(
        temp_dir,
        f"expose_restore_{update.effective_user.id}.db"
    )

    await file.download_to_drive(backup_path)

    try:
        valid = database.validate_backup_file(backup_path)

        if not valid:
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
            "⚠️ <b>Restore Confirmation</b>\n\n"
            "Current database will be replaced by this backup.\n"
            "A restore se pehle existing database ka safety backup create karna zaroori hai.\n\n"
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
            raise FileNotFoundError("Backup file not found.")

        database.restore_database_backup(backup_path)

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

    context.user_data["admin_state"] = "add_group"

    await show_admin_message(
        query,
        "Send group Chat ID, for example:\n"
        "<code>-1001234567890</code>",
        admin_back_keyboard()
    )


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
        admin_back_keyboard()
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
        if isinstance(group, dict):
            chat_id = group.get("chat_id")
            title = group.get("title", "")
        else:
            chat_id = group[0]
            title = group[1] if len(group) > 1 else ""

        lines.append(
            f"• <code>{esc(chat_id)}</code> {esc(title)}"
        )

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
                "⬅️ Admin Panel",
                callback_data="admin_panel"
            )
        ]
    ])

    await show_admin_message(
        query,
        "<b>🖼 Banner Management</b>\n\n"
        "Select the banner you want to update.",
        markup
    )


async def set_banner(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    banner_type = query.data.replace("set_", "")

    context.user_data["admin_state"] = banner_type

    await show_admin_message(
        query,
        "Send the new banner as a photo.\n\n"
        "Note: This upload will be stored for the current bot process only "
        "unless persistent banner storage is configured."
    )


async def remove_welcome_banner(update, context):

    query = update.callback_query
    await query.answer()

    if not is_super_admin(query.from_user.id):
        await deny(query)
        return

    await show_admin_message(
        query,
        "Welcome banner removal requires persistent banner settings. "
        "This action is not enabled in this version.",
        admin_back_keyboard()
    )


# =====================================================
# CANCEL ADMIN ACTION
# =====================================================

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
        "restore_path"
    ]:
        context.user_data.pop(key, None)

    await show_admin_message(
        query,
        "Action cancelled.",
        admin_keyboard(is_super_admin(query.from_user.id))
    )


# =====================================================
# ADMIN TEXT ROUTER
# =====================================================

async def admin_text_router(update, context):

    if not update.message or not is_admin(update.effective_user.id):
        return

    state = context.user_data.get("admin_state")
    text = (update.message.text or "").strip()

    if state == "add_moderator":

        try:
            user_id = int(text)

            if user_id <= 0:
                raise ValueError

            if is_super_admin(user_id):
                await update.message.reply_text(
                    "This user is already a Super Admin."
                )
                return

            database.add_moderator(
                user_id=user_id,
                added_by=update.effective_user.id
            )

            context.user_data.pop("admin_state", None)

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

    if state == "add_group":

        try:
            chat_id = int(text)

            if chat_id >= 0:
                raise ValueError

            database.add_group(
                chat_id=chat_id,
                title="Managed Group",
                added_by=update.effective_user.id
            )

            context.user_data.pop("admin_state", None)

            await update.message.reply_text(
                f"✅ Group added: <code>{chat_id}</code>",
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

    if state == "remove_group":

        try:
            chat_id = int(text)

            database.remove_group(chat_id)

            context.user_data.pop("admin_state", None)

            await update.message.reply_text(
                f"Group removal processed: <code>{chat_id}</code>",
                parse_mode=ParseMode.HTML,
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

    if state == "broadcast_message":
        await receive_broadcast(update, context)
        return


# =====================================================
# REGISTER HANDLERS
# =====================================================

def register_admin_handlers(application):

    application.add_handler(
        CommandHandler("admin", admin_panel)
    )

    application.add_handler(
        CallbackQueryHandler(
            admin_panel,
            pattern=r"^admin_panel$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            dashboard,
            pattern=r"^dashboard$"
        )
    )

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
            remove_welcome_banner,
            pattern=r"^remove_welcome_banner$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel_admin_action,
            pattern=r"^cancel_admin_action$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            close_admin,
            pattern=r"^close_admin$"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.PHOTO,
            receive_banner_photo
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Document.ALL,
            receive_restore_backup
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            admin_text_router
        )
    )


# =====================================================
# RECEIVE BANNER PHOTO
# =====================================================

async def receive_banner_photo(update, context):

    if not is_super_admin(update.effective_user.id):
        return

    state = context.user_data.get("admin_state")

    if state not in [
        "welcome_banner",
        "exposure_banner",
        "appeal_banner"
    ]:
        return

    photo = update.message.photo[-1]

    context.user_data[f"{state}_file_id"] = photo.file_id
    context.user_data.pop("admin_state", None)

    await update.message.reply_text(
        "Banner photo received.\n\n"
        "Persistent banner saving is not connected yet. "
        "The file ID has been saved only in this session."
    )

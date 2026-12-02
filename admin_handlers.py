import logging
import sqlite3
import html

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

import config
import database
import keyboards


logger = logging.getLogger(__name__)


# ==========================================
# ADMIN AUTHENTICATION
# ==========================================

def is_super_admin(user_id):
    return user_id in config.SUPER_ADMIN_IDS


def is_admin(user_id):
    return (
        is_super_admin(user_id)
        or database.is_moderator(user_id)
    )


# ==========================================
# PRIVATE CHAT CHECK
# ==========================================

async def private_admin_only(update):

    if update.effective_chat.type != "private":

        await update.effective_message.reply_text(
            "Please use the Admin Panel in private chat."
        )

        return False

    return True


# ==========================================
# DATABASE HELPERS
# ==========================================

def get_all_moderators():

    conn = database.get_connection()
    conn.row_factory = sqlite3.Row

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM moderators
            ORDER BY added_at DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def add_moderator_to_db(user_id, added_by):

    conn = database.get_connection()

    try:

        conn.execute(
            """
            INSERT OR IGNORE INTO moderators
            (user_id, username, first_name, added_by, added_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (
                user_id,
                None,
                None,
                added_by
            )
        )

        conn.commit()

    finally:
        conn.close()


def remove_moderator_from_db(user_id):

    conn = database.get_connection()

    try:

        conn.execute(
            "DELETE FROM moderators WHERE user_id = ?",
            (user_id,)
        )

        conn.commit()

    finally:
        conn.close()


def get_dashboard_data():

    stats = database.get_dashboard_stats()

    return stats


# ==========================================
# ADMIN PANEL
# ==========================================

async def open_admin_panel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if update.callback_query:

        query = update.callback_query
        await query.answer()
        user = query.from_user

    else:

        user = update.effective_user

    if not await private_admin_only(update):
        return

    if not is_admin(user.id):

        await update.effective_message.reply_text(
            "⛔ You are not authorized to access this panel."
        )

        return

    text = (
        "🛡 <b>EXPOSE MAFIA | ADMIN PANEL</b>\n\n"
        f"👤 Admin: <b>{html.escape(user.first_name or 'Admin')}</b>\n"
        f"🆔 ID: <code>{user.id}</code>\n"
        f"🔐 Role: <b>{'SUPER ADMIN' if is_super_admin(user.id) else 'MODERATOR'}</b>\n\n"
        "Select an option below."
    )

    rows = [
        [
            InlineKeyboardButton(
                "📊 DASHBOARD",
                callback_data="admin_dashboard",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                "📋 REPORT MANAGEMENT",
                callback_data="report_management",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                "⚖️ APPEAL MANAGEMENT",
                callback_data="appeal_management",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                "👥 MODERATOR MANAGEMENT",
                callback_data="admin_management",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                "📢 BROADCAST",
                callback_data="broadcast_menu",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                "💾 BACKUP & RESTORE",
                callback_data="backup_menu",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                "✖ CLOSE PANEL",
                callback_data="close_admin",
                style="danger"
            )
        ]
    ]

    if not is_super_admin(user.id):
        rows.pop(3)
        rows.pop(3)
        rows.pop(3)

    markup = InlineKeyboardMarkup(rows)

    await update.effective_message.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=markup
    )


# ==========================================
# DASHBOARD
# ==========================================

async def admin_dashboard(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(query.from_user.id):
        return

    try:

        stats = get_dashboard_data()

        text = (
            "📊 <b>EXPOSE MAFIA DASHBOARD</b>\n\n"
            f"👤 Total Users: <b>{stats.get('total_users', 0)}</b>\n"
            f"📋 Total Reports: <b>{stats.get('total_reports', 0)}</b>\n"
            f"✅ Approved Reports: <b>{stats.get('approved_reports', 0)}</b>\n"
            f"⏳ Pending Reports: <b>{stats.get('pending_reports', 0)}</b>\n"
            f"❌ Rejected Reports: <b>{stats.get('rejected_reports', 0)}</b>\n"
            f"⚖️ Total Appeals: <b>{stats.get('total_appeals', 0)}</b>\n"
            f"🗑 Removed Scammers: <b>{stats.get('removed_scammers', 0)}</b>\n"
        )

        if is_super_admin(query.from_user.id):

            text += (
                f"👥 Total Groups: <b>{stats.get('total_groups', 0)}</b>\n"
            )

        markup = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🔄 REFRESH",
                    callback_data="admin_dashboard",
                    style="success"
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅ ADMIN PANEL",
                    callback_data="admin_panel",
                    style="primary"
                )
            ]
        ])

        await query.message.reply_text(
            text,
            parse_mode="HTML",
            reply_markup=markup
        )

    except Exception:

        logger.exception("Dashboard error.")

        await query.message.reply_text(
            "⚠️ Could not load dashboard."
        )


# ==========================================
# MODERATOR MANAGEMENT
# ==========================================

async def admin_management(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_super_admin(query.from_user.id):
        return

    await query.message.reply_text(
        "🛡 <b>MODERATOR MANAGEMENT</b>\n\n"
        "Manage your trusted moderators below.",
        parse_mode="HTML",
        reply_markup=keyboards.admin_management_keyboard()
    )


# ==========================================
# ADD MODERATOR
# ==========================================

async def add_moderator(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_super_admin(query.from_user.id):
        return

    context.user_data["admin_action"] = "add_moderator"

    await query.message.reply_text(
        "➕ <b>ADD NEW MODERATOR</b>\n\n"
        "Send the numeric Telegram User ID of the moderator:",
        parse_mode="HTML"
    )


async def receive_moderator_id(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if update.effective_chat.type != "private":
        return

    if context.user_data.get("admin_action") != "add_moderator":
        return

    admin = update.effective_user

    if not is_super_admin(admin.id):
        return

    value = update.message.text.strip()

    if not value.isdigit():

        await update.message.reply_text(
            "⚠️ Please send a valid numeric Telegram User ID."
        )

        return

    user_id = int(value)

    if user_id in config.SUPER_ADMIN_IDS:

        await update.message.reply_text(
            "⚠️ This user is already a Super Admin."
        )

        return

    if database.is_moderator(user_id):

        await update.message.reply_text(
            "⚠️ This user is already a Moderator."
        )

        context.user_data.pop("admin_action", None)
        return

    context.user_data["pending_moderator_id"] = user_id
    context.user_data["admin_action"] = None

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ CONFIRM ADD",
                callback_data="confirm_add_moderator",
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                "✖ CANCEL",
                callback_data="cancel_add_moderator",
                style="danger"
            )
        ]
    ])

    await update.message.reply_text(
        f"🛡 Confirm adding Moderator:\n\n"
        f"User ID: <code>{user_id}</code>",
        parse_mode="HTML",
        reply_markup=markup
    )


async def confirm_add_moderator(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if not is_super_admin(query.from_user.id):
        return

    user_id = context.user_data.get("pending_moderator_id")

    if not user_id:
        await query.message.reply_text(
            "⚠️ No pending moderator request found."
        )
        return

    try:

        add_moderator_to_db(
            user_id,
            query.from_user.id
        )

        context.user_data.pop("pending_moderator_id", None)

        await query.message.reply_text(
            "✅ <b>MODERATOR ADDED SUCCESSFULLY</b>\n\n"
            f"User ID: <code>{user_id}</code>",
            parse_mode="HTML"
        )

    except Exception:

        logger.exception("Add moderator failed.")

        await query.message.reply_text(
            "⚠️ Could not add moderator."
        )


async def cancel_add_moderator(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    context.user_data.pop("pending_moderator_id", None)
    context.user_data.pop("admin_action", None)

    await query.message.reply_text(
        "❌ Moderator addition cancelled."
    )


# ==========================================
# MODERATOR LIST
# ==========================================

async def moderator_list(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if not is_super_admin(query.from_user.id):
        return

    moderators = get_all_moderators()

    if not moderators:

        await query.message.reply_text(
            "👥 No moderators have been added yet."
        )

        return

    text = "👥 <b>MODERATOR LIST</b>\n\n"

    for index, moderator in enumerate(moderators, 1):

        text += (
            f"{index}. "
            f"<code>{moderator['user_id']}</code>\n"
        )

    await query.message.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=keyboards.remove_moderator_keyboard(
            moderators
        )
    )


# ==========================================
# REMOVE MODERATOR
# ==========================================

async def remove_moderator(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if not is_super_admin(query.from_user.id):
        return

    moderators = get_all_moderators()

    if not moderators:

        await query.message.reply_text(
            "👥 No moderators available to remove."
        )

        return

    await query.message.reply_text(
        "➖ <b>SELECT MODERATOR TO REMOVE</b>",
        parse_mode="HTML",
        reply_markup=keyboards.remove_moderator_keyboard(
            moderators
        )
    )


async def select_remove_moderator(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if not is_super_admin(query.from_user.id):
        return

    user_id = int(
        query.data.replace(
            "select_remove_moderator_", "", 1
        )
    )

    context.user_data["pending_remove_moderator"] = user_id

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ CONFIRM REMOVE",
                callback_data="confirm_remove_moderator",
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                "✖ CANCEL",
                callback_data="cancel_remove_moderator",
                style="danger"
            )
        ]
    ])

    await query.message.reply_text(
        f"⚠️ Confirm removing moderator:\n\n"
        f"User ID: <code>{user_id}</code>",
        parse_mode="HTML",
        reply_markup=markup
    )


async def confirm_remove_moderator(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if not is_super_admin(query.from_user.id):
        return

    user_id = context.user_data.get(
        "pending_remove_moderator"
    )

    if not user_id:
        return

    try:

        remove_moderator_from_db(user_id)

        context.user_data.pop(
            "pending_remove_moderator",
            None
        )

        await query.message.reply_text(
            "✅ Moderator removed successfully."
        )

    except Exception:

        logger.exception("Remove moderator failed.")

        await query.message.reply_text(
            "⚠️ Could not remove moderator."
        )


async def cancel_remove_moderator(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    context.user_data.pop(
        "pending_remove_moderator",
        None
    )

    await query.message.reply_text(
        "❌ Moderator removal cancelled."
    )


# ==========================================
# SUPER ADMIN LIST
# ==========================================

async def super_admin_list(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if not is_super_admin(query.from_user.id):
        return

    text = "🛡 <b>SUPER ADMIN LIST</b>\n\n"

    for index, user_id in enumerate(
        config.SUPER_ADMIN_IDS,
        1
    ):

        text += (
            f"{index}. <code>{user_id}</code>\n"
        )

    await query.message.reply_text(
        text,
        parse_mode="HTML"
    )


# ==========================================
# CLOSE ADMIN PANEL
# ==========================================

async def close_admin(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if query.message.chat.type != "private":
        return

    await query.message.reply_text(
        "🔒 Admin Panel closed."
    )


# ==========================================
# ADMIN COMMAND
# ==========================================

async def admin_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    await open_admin_panel(
        update,
        context
    )


# ==========================================
# REGISTER ADMIN HANDLERS
# ==========================================

def register_admin_handlers(application):

    application.add_handler(
        CommandHandler("admin", admin_command)
    )

    application.add_handler(
        CallbackQueryHandler(
            open_admin_panel,
            pattern="^admin_panel$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            admin_dashboard,
            pattern="^admin_dashboard$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            admin_management,
            pattern="^admin_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            add_moderator,
            pattern="^add_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            confirm_add_moderator,
            pattern="^confirm_add_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel_add_moderator,
            pattern="^cancel_add_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            remove_moderator,
            pattern="^remove_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            moderator_list,
            pattern="^moderator_list$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            select_remove_moderator,
            pattern="^select_remove_moderator_"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            confirm_remove_moderator,
            pattern="^confirm_remove_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel_remove_moderator,
            pattern="^cancel_remove_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            super_admin_list,
            pattern="^super_admin_list$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            close_admin,
            pattern="^close_admin$"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            receive_moderator_id
        ),
        group=1
    )

    logger.info("Admin handlers registered.")

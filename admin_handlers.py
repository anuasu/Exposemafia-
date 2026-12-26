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
    try:
        user_id = int(user_id)
        configured_ids = getattr(config, "SUPER_ADMIN_IDS", []) or []
        return user_id in {int(admin_id) for admin_id in configured_ids}
    except (TypeError, ValueError, AttributeError):
        return False


def is_moderator(user_id):
    try:
        return database.is_moderator(int(user_id))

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


def private_super_admin_only(update):

    return bool(
        update.effective_chat
        and update.effective_chat.type == "private"
        and update.effective_user
        and is_super_admin(update.effective_user.id)
    )


def get_admin_name(user):

    if user.username:
        return f"@{user.username}"

    name = " ".join(
        part for part in [
            user.first_name,
            user.last_name
        ] if part
    )

    return name or str(user.id)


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
                "📜 Admin Activity Log",
                callback_data="open_admin_activity_log"
            )
        ],
    ]

    if super_admin:

        rows.extend([
            [
                InlineKeyboardButton(
                    "📢 Broadcast",
                    callback_data="broadcast_menu"
                )
            ],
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
            await query.edit_message_caption(
                caption=text,
                reply_markup=markup,
                parse_mode=ParseMode.HTML
            )
            return

        except TelegramError:
            pass

        try:

            await query.message.reply_text(
                text=text,
                reply_markup=markup,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )

        except TelegramError:
            logger.exception(
                "Unable to display admin message"
            )


async def deny(query):

    await query.answer(
        "You don't have permission to use this option.",
        show_alert=True
    )


async def log_admin_action(
    context,
    admin_id,
    action,
    details="",
    target_id=None
):

    try:

        user = None

        try:
            user = await context.bot.get_chat(admin_id)
        except TelegramError:
            pass

        username = (
            f"@{user.username}"
            if user and user.username
            else (
                " ".join(
                    part for part in [
                        user.first_name,
                        user.last_name
                    ] if part
                )
                if user
                else str(admin_id)
            )
        )

        database.log_admin_activity(
            admin_id=int(admin_id),
            admin_username=username,
            action=action,
            target_id=target_id,
            details=details
        )

    except Exception:
        logger.exception(
            "Admin activity logging failed"
        )


# =====================================================
# BROADCAST USER ID HELPER - FIXED
# =====================================================

def get_user_id_from_row(user):

    # database.get_all_users() returns integer IDs.
    if isinstance(user, int):
        return user

    # Dictionary support.
    if isinstance(user, dict):
        return user.get("user_id")

    # SQLite Row / dictionary-like support.
    try:
        return user["user_id"]

    except (TypeError, KeyError, IndexError):

        try:
            return user[0]

        except (TypeError, IndexError):
            return None


def get_activity_value(activity, key, index=None):

    if isinstance(activity, dict):
        return activity.get(key)

    try:
        return activity[key]

    except (TypeError, KeyError, IndexError):

        if index is not None:

            try:
                return activity[index]

            except (TypeError, IndexError):
                pass

    return None


# =====================================================
# ADMIN PANEL
# =====================================================

async def admin_panel(update, context):

    if update.callback_query:

        query = update.callback_query
        user_id = query.from_user.id

    else:

        user_id = update.effective_user.id

    if not update.effective_chat or (
        update.effective_chat.type != "private"
    ):

        if update.effective_message:

            await update.effective_message.reply_text(
                "Please use the admin panel in private chat."
            )

        if update.callback_query:
            await query.answer()

        return

    if not is_admin(user_id):

        if update.callback_query:
            await deny(query)

        elif update.effective_message:

            await update.effective_message.reply_text(
                "You are not authorized to access the admin panel."
            )

        return

    if update.callback_query:
        await query.answer()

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

    if not private_admin_only(update):
        await deny(query)
        return

    await query.answer()

    try:
        await query.message.delete()

    except TelegramError:

        await show_admin_message(
            query,
            "Admin panel closed."
        )


async def cancel_admin_action(update, context):

    query = update.callback_query

    if not private_admin_only(update):
        await deny(query)
        return

    await query.answer()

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

    if not private_admin_only(update):
        await deny(query)
        return

    await query.answer()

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
        f"👮 Moderators: <b>{len(moderators)}</b>"
    )

    await show_admin_message(
        query,
        text,
        admin_back_keyboard()
    )


# =====================================================
# ADMIN ACTIVITY LOG - PAGINATED (30 PER PAGE)
# =====================================================

ADMIN_LOGS_PER_PAGE = 30


def admin_activity_keyboard(page, total_pages):
    rows = []
    navigation = []

    if page > 1:
        navigation.append(InlineKeyboardButton("⬅️ Previous", callback_data=f"admin_activity_page_{page - 1}"))

    navigation.append(InlineKeyboardButton(f"📄 {page}/{max(total_pages, 1)}", callback_data="admin_activity_page_info"))

    if page < total_pages:
        navigation.append(InlineKeyboardButton("Next ➡️", callback_data=f"admin_activity_page_{page + 1}"))

    if navigation:
        rows.append(navigation)

    rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")])
    return InlineKeyboardMarkup(rows)


async def edit_admin_activity_message(query, text, markup):
    """Edit the existing log message; never send a replacement message."""
    try:
        await query.edit_message_text(
            text=text, reply_markup=markup, parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )
        return
    except TelegramError as text_error:
        if "message is not modified" in str(text_error).lower():
            return

    try:
        await query.edit_message_caption(
            caption=text, reply_markup=markup, parse_mode=ParseMode.HTML
        )
    except TelegramError:
        logger.exception("Unable to edit admin activity log message")


async def render_admin_activity_page(query, page=1):
    total = database.get_admin_activity_count()
    total_pages = max(1, (total + ADMIN_LOGS_PER_PAGE - 1) // ADMIN_LOGS_PER_PAGE)
    page = max(1, min(int(page), total_pages))
    activities = database.get_admin_activity_page(
        page=page, per_page=ADMIN_LOGS_PER_PAGE
    ) or []

    lines = [
        "<b>📜 ADMIN ACTIVITY LOG</b>",
        f"<i>Page {page}/{total_pages} • Total records: {total} • 30 per page</i>",
        "━━━━━━━━━━━━━━━━━━"
    ]

    if not activities:
        lines.append("No admin activity has been recorded yet.")
    else:
        for item in activities:
            # Keep each record compact so all 30 fit in Telegram's message limit.
            admin_name = str(item.get("admin_username") or item.get("admin_id") or "Unknown")[:14]
            action = str(item.get("action") or "UNKNOWN")[:18]
            target = str(item.get("target_id") or "-")[:12]
            details = " ".join(str(item.get("details") or "-").split())[:20]
            created = str(item.get("created_at") or "-")[:16]
            lines.append(
                f"<b>#{int(item.get('id') or 0)} {esc(action)}</b> • {esc(admin_name)} • "
                f"<code>{esc(target)}</code> • {esc(details)} • <code>{esc(created)}</code>"
            )

    text = "\n━━━━━━━━━━━━━━━━━━\n".join(lines)
    # Safety guard; compact records should remain below this limit.
    if len(text) > 3900:
        text = text[:3800] + "\n<i>Some text shortened to fit Telegram.</i>"

    await edit_admin_activity_message(
        query, text, admin_activity_keyboard(page, total_pages)
    )


async def admin_activity_log(update, context):
    query = update.callback_query
    if not private_admin_only(update):
        await deny(query)
        return
    await query.answer()
    try:
        await render_admin_activity_page(query, 1)
    except Exception:
        logger.exception("Unable to load admin activity log")
        await edit_admin_activity_message(
            query, "Unable to load admin activity log. Check server logs.",
            admin_back_keyboard()
        )


async def admin_activity_page(update, context):
    query = update.callback_query
    if not private_admin_only(update):
        await deny(query)
        return
    await query.answer()
    try:
        page = int((query.data or "").rsplit("_", 1)[-1])
        await render_admin_activity_page(query, page)
    except Exception:
        logger.exception("Unable to change admin activity page")
        await edit_admin_activity_message(
            query, "Unable to load this log page. Please try again.",
            admin_back_keyboard()
        )


async def admin_activity_page_info(update, context):
    query = update.callback_query
    if not private_admin_only(update):
        await deny(query)
        return
    await query.answer("Use Previous / Next to change pages.")


# =====================================================
# MODERATOR MANAGEMENT
# =====================================================

async def moderator_management(update, context):

    query = update.callback_query

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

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
        "<b>👮 Moderator Management</b>\n\n"
        "Select an option:",
        markup
    )


async def add_moderator(update, context):

    query = update.callback_query

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

    context.user_data["admin_state"] = "add_moderator"

    await show_admin_message(
        query,
        "Send the Telegram numeric User ID of the new moderator.",
        cancel_keyboard()
    )


async def moderator_list(update, context):

    query = update.callback_query

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

    moderators = database.get_all_moderators() or []

    if not moderators:

        await show_admin_message(
            query,
            "No moderators found.",
            InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ Back",
                        callback_data="admin_management"
                    )
                ]
            ])
        )

        return

    lines = ["<b>👮 Moderator List</b>\n"]

    for moderator in moderators:

        user_id = moderator.get("user_id")
        username = moderator.get("username")

        if username:

            lines.append(
                f"• <code>{esc(user_id)}</code> — "
                f"@{esc(username)}"
            )

        else:

            lines.append(
                f"• <code>{esc(user_id)}</code>"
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

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

    lines = ["<b>👑 Super Admins</b>\n"]

    for user_id in config.SUPER_ADMIN_IDS:

        lines.append(
            f"• <code>{esc(user_id)}</code>"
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

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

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

    if not private_super_admin_only(update):
        await deny(query)
        return

    try:

        user_id = int(
            query.data.replace("remove_mod_", "", 1)
        )

    except ValueError:

        await query.answer(
            "Invalid user ID.",
            show_alert=True
        )

        return

    await query.answer()

    if is_super_admin(user_id):

        await show_admin_message(
            query,
            "Super Admin cannot be removed as a Moderator."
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

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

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
            str(user_id),
            target_id=str(user_id)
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

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

    context.user_data["admin_state"] = "broadcast_message"

    await show_admin_message(
        query,
        "<b>📢 Broadcast</b>\n\n"
        "Send the text message you want to broadcast "
        "to all registered bot users.",
        cancel_keyboard()
    )


async def receive_broadcast(update, context):

    if not private_super_admin_only(update):
        return

    if context.user_data.get("admin_state") != "broadcast_message":
        return

    message = update.message

    if not message or not message.text:

        if message:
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

    if not private_super_admin_only(update):
        await deny(query)
        return

    if context.user_data.get("admin_state") != "broadcast_confirm":

        await query.answer(
            "Broadcast session expired.",
            show_alert=True
        )

        return

    text = context.user_data.get("broadcast_text")

    if not text:

        await query.answer(
            "No broadcast message found.",
            show_alert=True
        )

        return

    await query.answer(
        "Broadcast started."
    )

    # Fetch registered users from database.
    users = database.get_all_users() or []

    unique_ids = set()
    user_ids = []

    for user in users:

        raw_id = get_user_id_from_row(user)

        try:
            user_id = int(raw_id)

        except (TypeError, ValueError):
            continue

        if user_id <= 0 or user_id in unique_ids:
            continue

        unique_ids.add(user_id)
        user_ids.append(user_id)

    total = len(user_ids)
    success = 0
    failed = 0

    await show_admin_message(
        query,
        "⏳ Broadcast started.\n\n"
        f"👥 Registered recipients: <b>{total}</b>\n"
        "Please wait..."
    )

    delay = getattr(
        config,
        "BROADCAST_DELAY",
        0.05
    )

    try:
        delay = max(0, float(delay))

    except (TypeError, ValueError):
        delay = 0.05

    for user_id in user_ids:

        try:

            await context.bot.send_message(
                chat_id=user_id,
                text=text
            )

            success += 1

        except TelegramError as error:

            failed += 1

            logger.warning(
                "Broadcast delivery failed for user %s: %s",
                user_id,
                error
            )

        except Exception:

            failed += 1

            logger.exception(
                "Unexpected broadcast error for user %s",
                user_id
            )

        if delay:
            await asyncio.sleep(delay)

    context.user_data.pop("admin_state", None)
    context.user_data.pop("broadcast_text", None)

    result = (
        "<b>✅ Broadcast Completed</b>\n\n"
        f"👥 Total Recipients: <b>{total}</b>\n"
        f"✅ Successful: <b>{success}</b>\n"
        f"❌ Failed: <b>{failed}</b>\n"
        f"📊 Completed: <b>{success + failed}/{total}</b>"
    )

    await show_admin_message(
        query,
        result,
        admin_back_keyboard()
    )

    await log_admin_action(
        context,
        query.from_user.id,
        "BROADCAST",
        f"Total: {total}, Success: {success}, Failed: {failed}"
    )


# =====================================================
# BACKUP & RESTORE
# =====================================================

async def backup_menu(update, context):

    query = update.callback_query

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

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
        "<b>💾 Backup & Restore</b>\n\n"
        "Select an option:",
        markup
    )


async def create_backup(update, context):

    query = update.callback_query

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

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

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

    context.user_data["admin_state"] = "restore_backup"

    await show_admin_message(
        query,
        "<b>♻️ Restore Backup</b>\n\n"
        "Send the SQLite database backup file as a document.\n\n"
        "Only a valid Expose Mafia database backup can be restored.",
        cancel_keyboard()
    )


async def receive_restore_backup(update, context):

    if not private_super_admin_only(update):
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

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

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
# BANNER MANAGEMENT
# =====================================================

async def banner_management(update, context):

    query = update.callback_query

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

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

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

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

        await show_admin_message(
            query,
            "⚠️ Invalid banner type.",
            admin_back_keyboard()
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

    if not private_super_admin_only(update):
        await deny(query)
        return

    await query.answer()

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

        await show_admin_message(
            query,
            "⚠️ Invalid banner type.",
            admin_back_keyboard()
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

    if not private_super_admin_only(update):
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

    if not private_admin_only(update):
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
                str(user_id),
                target_id=str(user_id)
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
    # BROADCAST
    # -----------------------------

    if state == "broadcast_message":

        if not is_super_admin(update.effective_user.id):
            return

        await receive_broadcast(
            update,
            context
        )

        return


# =====================================================
# REGISTER ADMIN HANDLERS
# =====================================================

def register_admin_handlers(application):

    # Keep the activity-log route first and support old panel messages too.
    application.add_handler(
        CallbackQueryHandler(
            admin_activity_log,
            pattern=r"^(open_admin_activity_log|admin_activity_log)$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            admin_activity_page,
            pattern=r"^admin_activity_page_[0-9]+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            admin_activity_page_info,
            pattern=r"^admin_activity_page_info$"
        )
    )

    application.add_handler(
        CommandHandler(
            "admin",
            admin_panel
        )
    )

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

    # Photo handler

    application.add_handler(
        MessageHandler(
            filters.PHOTO,
            receive_banner_photo
        ),
        group=1
    )

    # Document handler

    application.add_handler(
        MessageHandler(
            filters.Document.ALL,
            receive_restore_backup
        ),
        group=1
    )

    # Text handler

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            admin_text_router
        ),
        group=1
    )

    logger.info(
        "Admin handlers registered successfully."
    )

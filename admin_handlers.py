from telegram import Update
from telegram.ext import ContextTypes

import config
import database
import keyboards


# ==========================================
# ADMIN AUTHENTICATION
# ==========================================

def is_admin(user_id):
    return (
        user_id in config.SUPER_ADMIN_IDS
        or database.is_moderator(user_id)
    )


def is_super_admin(user_id):
    return user_id in config.SUPER_ADMIN_IDS


# ==========================================
# ADMIN DASHBOARD
# ==========================================

async def admin_dashboard(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    user_id = query.from_user.id

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(user_id):
        await query.message.reply_text("⛔ Access denied.")
        return

    stats = database.get_dashboard_stats()

    text = (
        "📊 EXPOSE MAFIA DASHBOARD\n\n"
        f"👥 Total Users: {stats.get('total_users', 0)}\n"
        f"📋 Total Reports: {stats.get('total_reports', 0)}\n"
        f"✅ Approved Reports: {stats.get('approved_reports', 0)}\n"
        f"⏳ Pending Reports: {stats.get('pending_reports', 0)}\n"
        f"❌ Rejected Reports: {stats.get('rejected_reports', 0)}\n"
        f"⚖️ Total Appeals: {stats.get('total_appeals', 0)}\n"
        f"🧹 Removed Scammers: {stats.get('removed_scammers', 0)}\n"
    )

    if is_super_admin(user_id):
        text += (
            f"👥 Total Groups: {stats.get('total_groups', 0)}\n"
        )

    await query.message.reply_text(text)


# ==========================================
# ADMIN PANEL ACCESS
# ==========================================

async def open_admin_panel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    user_id = query.from_user.id

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(user_id):
        await query.message.reply_text("⛔ Access denied.")
        return

    await query.message.reply_text(
        "🛡 ADMIN PANEL",
        reply_markup=keyboards.admin_panel_keyboard(
            is_super_admin=is_super_admin(user_id)
        )
    )


# ==========================================
# MODERATOR MANAGEMENT MENU
# ==========================================

async def moderator_management(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    user_id = query.from_user.id

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_super_admin(user_id):
        await query.message.reply_text("⛔ Super Admin only.")
        return

    await query.message.reply_text(
        "🛡 MODERATOR MANAGEMENT",
        reply_markup=keyboards.moderator_management_keyboard()
    )


# ==========================================
# ADD MODERATOR START
# ==========================================

async def add_moderator_start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    user_id = query.from_user.id

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_super_admin(user_id):
        return

    context.user_data["admin_action"] = "add_moderator"

    await query.message.reply_text(
        "➕ ADD MODERATOR\n\n"
        "Send the Telegram numeric User ID of the person."
    )


# ==========================================
# REMOVE MODERATOR LIST
# ==========================================

async def remove_moderator_start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    user_id = query.from_user.id

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_super_admin(user_id):
        return

    moderators = database.get_all_moderators()

    if not moderators:
        await query.message.reply_text(
            "No moderators found."
        )
        return

    await query.message.reply_text(
        "➖ SELECT MODERATOR TO REMOVE",
        reply_markup=keyboards.moderator_list_keyboard(
            moderators
        )
    )


# ==========================================
# MODERATOR TEXT INPUT
# ==========================================

async def moderator_text_input(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if update.effective_chat.type != "private":
        return

    if context.user_data.get("admin_action") != "add_moderator":
        return

    user_id = update.effective_user.id

    if not is_super_admin(user_id):
        return

    text = update.message.text.strip()

    try:
        moderator_id = int(text)

        if moderator_id <= 0:
            raise ValueError

    except ValueError:
        await update.message.reply_text(
            "❌ Please send a valid numeric Telegram User ID."
        )
        return

    if moderator_id in config.SUPER_ADMIN_IDS:
        await update.message.reply_text(
            "❌ This user is already a Super Admin."
        )
        return

    try:

        database.add_moderator(
            user_id=moderator_id,
            username=None,
            first_name=None,
            added_by=user_id
        )

        context.user_data.pop("admin_action", None)

        await update.message.reply_text(
            "✅ Moderator added successfully!\n\n"
            f"User ID: {moderator_id}"
        )

    except Exception as error:

        print("Moderator add error:", error)

        await update.message.reply_text(
            "⚠️ Could not add moderator. Please check the database."
        )


# ==========================================
# REMOVE MODERATOR CONFIRMATION
# ==========================================

async def select_moderator(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    user_id = query.from_user.id

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_super_admin(user_id):
        return

    try:
        moderator_id = int(
            query.data.replace("select_mod_", "", 1)
        )
    except ValueError:
        return

    context.user_data["remove_moderator_id"] = moderator_id

    await query.message.reply_text(
        f"Are you sure you want to remove moderator {moderator_id}?",
        reply_markup=keyboards.remove_moderator_confirmation_keyboard(
            moderator_id
        )
    )


# ==========================================
# CONFIRM REMOVE MODERATOR
# ==========================================

async def confirm_remove_moderator(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    user_id = query.from_user.id

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_super_admin(user_id):
        return

    try:
        moderator_id = int(
            query.data.replace("confirm_remove_mod_", "", 1)
        )
    except ValueError:
        return

    try:

        database.remove_moderator(moderator_id)

        context.user_data.pop("remove_moderator_id", None)

        await query.message.reply_text(
            "✅ Moderator removed successfully."
        )

    except Exception as error:

        print("Moderator removal error:", error)

        await query.message.reply_text(
            "⚠️ Could not remove moderator."
        )


# ==========================================
# REGISTER ADMIN HANDLERS
# ==========================================

def register_admin_handlers(application):

    from telegram.ext import (
        CallbackQueryHandler,
        MessageHandler,
        filters
    )

    application.add_handler(
        CallbackQueryHandler(
            admin_dashboard,
            pattern="^admin_dashboard$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            open_admin_panel,
            pattern="^open_admin_panel$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            moderator_management,
            pattern="^admin_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            add_moderator_start,
            pattern="^add_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            remove_moderator_start,
            pattern="^remove_moderator$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            select_moderator,
            pattern="^select_mod_"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            confirm_remove_moderator,
            pattern="^confirm_remove_mod_"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            moderator_text_input
        ),
        group=1
    )

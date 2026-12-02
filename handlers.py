from telegram import Update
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


# ==========================================
# USER START
# ==========================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if update.effective_chat.type != "private":
        await update.message.reply_text(
            "⚠️ Please contact me in private chat.",
            reply_markup=keyboards.back_to_main_keyboard()
        )
        return

    user = update.effective_user

    database.add_user(
        user_id=user.id,
        username=user.username,
        first_name=user.first_name
    )

    await update.message.reply_text(
        "👋 Welcome to EXPOSE MAFIA!\n\n"
        "Please verify your membership to continue.",
        reply_markup=keyboards.force_join_keyboard(
            config.MAIN_CHANNEL_LINK,
            config.EXPOSE_CHANNEL_LINK,
            config.MAIN_GROUP_LINK
        )
    )


# ==========================================
# PRIVATE CHAT CHECK
# ==========================================

async def private_only(update: Update):

    if update.effective_chat.type != "private":

        if update.callback_query:
            await update.callback_query.answer(
                "Please use the bot in private chat.",
                show_alert=True
            )

        return False

    return True


# ==========================================
# MEMBERSHIP VERIFICATION
# ==========================================

async def verify_membership(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id

    required_chats = [
        config.MAIN_CHANNEL_ID,
        config.EXPOSE_CHANNEL_ID,
        config.MAIN_GROUP_ID
    ]

    for chat_id in required_chats:

        try:
            member = await context.bot.get_chat_member(
                chat_id=chat_id,
                user_id=user_id
            )

            if member.status not in [
                "member",
                "administrator",
                "creator"
            ]:

                await query.message.reply_text(
                    "❌ Please join all required channels and groups first."
                )
                return

        except Exception:
            await query.message.reply_text(
                "⚠️ Membership verification failed. Please try again later."
            )
            return

    await query.message.reply_text(
        "✅ Membership verified!\n\n"
        "Welcome to EXPOSE MAFIA.",
        reply_markup=keyboards.main_menu_keyboard()
    )


# ==========================================
# MAIN MENU
# ==========================================

async def show_main_menu(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    query = update.callback_query

    if query:
        await query.answer()
        await query.message.reply_text(
            "🏠 Main Menu",
            reply_markup=keyboards.main_menu_keyboard()
        )

    else:
        await update.message.reply_text(
            "🏠 Main Menu",
            reply_markup=keyboards.main_menu_keyboard()
        )


# ==========================================
# CANCEL
# ==========================================

async def cancel_action(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    context.user_data.clear()

    await update.callback_query.answer()

    await update.callback_query.message.reply_text(
        "❌ Action cancelled.",
        reply_markup=keyboards.main_menu_keyboard()
    )


# ==========================================
# CREATE REPORT START
# ==========================================

async def create_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    query = update.callback_query
    await query.answer()

    context.user_data["report"] = {}

    context.user_data["report_step"] = "username"

    await query.message.reply_text(
        "🚨 CREATE A REPORT\n\n"
        "Step 1/7\n"
        "Enter scammer Telegram username.\n\n"
        "You can skip this step.",
        reply_markup=keyboards.skip_keyboard()
    )


# ==========================================
# SKIP USERNAME
# ==========================================

async def skip_username(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    query = update.callback_query
    await query.answer()

    report = context.user_data.get("report")

    if report is None:
        return

    report["username"] = None
    context.user_data["report_step"] = "chat_id"

    await query.message.reply_text(
        "Step 2/7\n\n"
        "Enter the scammer's Telegram Chat ID.\n"
        "This field is mandatory."
    )


# ==========================================
# REPORT TEXT INPUT
# ==========================================

async def report_text_input(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if update.effective_chat.type != "private":
        return

    step = context.user_data.get("report_step")

    if not step:
        return

    text = update.message.text.strip()
    report = context.user_data.get("report", {})

    if step == "username":

        if text.startswith("@"):
            text = text[1:]

        report["username"] = text
        context.user_data["report_step"] = "chat_id"

        await update.message.reply_text(
            "Step 2/7\n\n"
            "Enter the scammer's Telegram Chat ID."
        )

    elif step == "chat_id":

        try:
            chat_id = int(text)

            if chat_id <= 0:
                raise ValueError

        except ValueError:
            await update.message.reply_text(
                "❌ Please enter a valid positive numeric Chat ID."
            )
            return

        report["chat_id"] = chat_id
        context.user_data["report_step"] = "display_name"

        await update.message.reply_text(
            "Step 3/7\n\n"
            "Enter the scammer's display name."
        )

    elif step == "display_name":

        report["display_name"] = text
        context.user_data["report_step"] = "amount"

        await update.message.reply_text(
            "Step 4/7\n\n"
            "Enter the scam amount in numbers."
        )

    elif step == "amount":

        try:
            amount = float(text)

            if amount <= 0:
                raise ValueError

        except ValueError:
            await update.message.reply_text(
                "❌ Enter a valid amount greater than zero."
            )
            return

        report["amount"] = amount
        context.user_data["report_step"] = "currency"

        await update.message.reply_text(
            "Step 5/7\n\nSelect currency:",
            reply_markup=keyboards.currency_keyboard()
        )

    elif step == "description":

        report["description"] = text
        context.user_data["report_step"] = "proof_link"

        await update.message.reply_text(
            "Step 7/7\n\n"
            "Send the proof channel post link.\n\n"
            "This link is required for every report."
        )

    elif step == "proof_link":

        if not (
            text.startswith("https://t.me/")
            or text.startswith("http://t.me/")
        ):
            await update.message.reply_text(
                "❌ Please send a valid Telegram link starting with https://t.me/"
            )
            return

        report["proof_link"] = text

        context.user_data["report_step"] = None

        await update.message.reply_text(
            "📋 REPORT DETAILS\n\n"
            f"Username: @{report.get('username') or 'Not provided'}\n"
            f"Chat ID: {report['chat_id']}\n"
            f"Display Name: {report['display_name']}\n"
            f"Amount: {report['amount']}\n"
            f"Currency: {report['currency']}\n"
            f"Description: {report['description']}\n"
            f"Proof: {report['proof_link']}\n\n"
            "Please confirm your submission.",
            reply_markup=keyboards.report_confirmation_keyboard()
        )


# ==========================================
# REPORT CURRENCY
# ==========================================

async def select_currency(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    query = update.callback_query
    await query.answer()

    currency = query.data.replace("currency_", "")

    report = context.user_data.get("report")

    if report is None:
        return

    if currency not in ["INR", "USDT"]:
        return

    report["currency"] = currency
    context.user_data["report_step"] = "description"

    await query.message.reply_text(
        "Step 6/7\n\n"
        "Explain what happened.\n"
        "Provide a clear and factual description."
    )


# ==========================================
# SUBMIT REPORT
# ==========================================

async def submit_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    query = update.callback_query
    await query.answer()

    report = context.user_data.get("report")

    if not report:
        await query.message.reply_text(
            "❌ No report data found. Please start again."
        )
        return

    user = query.from_user

    try:

        database.add_user(
            user_id=user.id,
            username=user.username,
            first_name=user.first_name
        )

        scammer_id = database.get_or_create_scammer(
            chat_id=report["chat_id"],
            username=report.get("username"),
            display_name=report["display_name"]
        )

        report_id = database.create_report(
            reporter_id=user.id,
            scammer_id=scammer_id,
            scammer_username=report.get("username"),
            scammer_chat_id=report["chat_id"],
            scammer_name=report["display_name"],
            amount=report["amount"],
            currency=report["currency"],
            description=report["description"],
            proof_link=report["proof_link"]
        )

        await query.message.reply_text(
            "✅ REPORT SUBMITTED SUCCESSFULLY!\n\n"
            f"Report ID: {report_id}\n"
            "Status: Pending Approval\n\n"
            "Our moderation team will review your report."
        )

        context.user_data.clear()

    except Exception as error:

        print("Report submission error:", error)

        await query.message.reply_text(
            "⚠️ Something went wrong while submitting your report. "
            "Please try again later."
        )


# ==========================================
# SEARCH SCAMMER
# ==========================================

async def search_scammer(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    query = update.callback_query
    await query.answer()

    context.user_data["search_mode"] = True

    await query.message.reply_text(
        "🔍 SEARCH SCAMMER\n\n"
        "Enter the Telegram Chat ID you want to search."
    )


# ==========================================
# SEARCH INPUT
# ==========================================

async def search_input(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if update.effective_chat.type != "private":
        return

    if not context.user_data.get("search_mode"):
        return

    text = update.message.text.strip()

    try:
        chat_id = int(text)
    except ValueError:
        await update.message.reply_text(
            "❌ Enter a valid numeric Chat ID."
        )
        return

    context.user_data["search_mode"] = False

    scammer = database.get_scammer_by_chat_id(chat_id)

    if not scammer:
        await update.message.reply_text(
            "❌ No matching record found.",
            reply_markup=keyboards.back_to_main_keyboard()
        )
        return

    await update.message.reply_text(
        "🔍 SCAMMER RECORD\n\n"
        f"Chat ID: {scammer['chat_id']}\n"
        f"Username: @{scammer['username'] or 'Not available'}\n"
        f"Display Name: {scammer['display_name']}\n"
        f"Approved Reports: {scammer['total_approved_reports']}\n"
        f"YD Score: {scammer['yd_score']}",
        reply_markup=keyboards.scammer_profile_keyboard(
            scammer["chat_id"]
        )
    )


# ==========================================
# APPEAL MENU
# ==========================================

async def appeal_menu(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    query = update.callback_query
    await query.answer()

    reports = database.get_user_reports(
        query.from_user.id
    )

    if not reports:
        await query.message.reply_text(
            "📂 No Reports Found.",
            reply_markup=keyboards.back_to_main_keyboard()
        )
        return

    await query.message.reply_text(
        "⚖️ Select the report you want to appeal:",
        reply_markup=keyboards.appeal_report_keyboard(reports)
    )


# ==========================================
# APPEAL START
# ==========================================

async def start_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    query = update.callback_query
    await query.answer()

    report_id = query.data.replace("appeal_", "", 1)

    context.user_data["appeal_report_id"] = report_id
    context.user_data["appeal_step"] = "description"

    await query.message.reply_text(
        "⚖️ APPEAL SUBMISSION\n\n"
        "Explain your side clearly and factually."
    )


# ==========================================
# APPEAL TEXT INPUT
# ==========================================

async def appeal_text_input(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if update.effective_chat.type != "private":
        return

    step = context.user_data.get("appeal_step")

    if not step:
        return

    text = update.message.text.strip()

    if step == "description":

        context.user_data["appeal_description"] = text
        context.user_data["appeal_step"] = "link"

        await update.message.reply_text(
            "Now send the link to the existing exposure post."
        )

    elif step == "link":

        if not (
            text.startswith("https://t.me/")
            or text.startswith("http://t.me/")
        ):
            await update.message.reply_text(
                "❌ Please send a valid Telegram post link."
            )
            return

        context.user_data["appeal_exposure_link"] = text
        context.user_data["appeal_step"] = None

        await update.message.reply_text(
            "Please confirm your appeal submission.",
            reply_markup=keyboards.appeal_confirmation_keyboard()
        )


# ==========================================
# SUBMIT APPEAL
# ==========================================

async def submit_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    query = update.callback_query
    await query.answer()

    report_id = context.user_data.get("appeal_report_id")

    if not report_id:
        return

    try:

        appeal_id = database.create_appeal(
            report_id=report_id,
            user_id=query.from_user.id,
            description=context.user_data["appeal_description"],
            exposure_link=context.user_data["appeal_exposure_link"]
        )

        await query.message.reply_text(
            "✅ Appeal submitted successfully!\n\n"
            f"Appeal ID: {appeal_id}\n"
            "Status: Pending Review"
        )

        context.user_data.clear()

    except Exception as error:

        print("Appeal submission error:", error)

        await query.message.reply_text(
            "⚠️ Could not submit appeal. Please check your report and try again."
        )


# ==========================================
# OFFICIAL MM
# ==========================================

async def official_mm(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    await update.callback_query.answer()

    await update.callback_query.message.reply_text(
        "🤝 Official Middleman Service:\n"
        f"{config.OFFICIAL_MM_LINK}"
    )


# ==========================================
# ADD TO GROUP
# ==========================================

async def add_to_group(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    await update.callback_query.answer()

    link = (
        f"https://t.me/{config.BOT_USERNAME}"
        "?startgroup=true"
    )

    await update.callback_query.message.reply_text(
        "➕ Add EXPOSE MAFIA to your group:",
        reply_markup=keyboards.confirmation_keyboard(
            "open_group_link",
            "main_menu"
        )
    )

    await update.callback_query.message.reply_text(link)


# ==========================================
# ADMIN PANEL
# ==========================================

async def admin_panel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    user_id = update.effective_user.id

    is_super_admin = user_id in config.SUPER_ADMIN_IDS

    moderator = database.is_moderator(user_id)

    if not is_super_admin and not moderator:
        return

    if update.callback_query:
        await update.callback_query.answer()
        message = update.callback_query.message
    else:
        message = update.message

    await message.reply_text(
        "🛡 EXPOSE MAFIA ADMIN PANEL",
        reply_markup=keyboards.admin_panel_keyboard(
            is_super_admin=is_super_admin
        )
    )


# ==========================================
# REGISTER HANDLERS
# ==========================================

def register_handlers(application):

    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("admin", admin_panel)
    )

    application.add_handler(
        CallbackQueryHandler(
            verify_membership,
            pattern="^verify_membership$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            create_report,
            pattern="^create_report$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            skip_username,
            pattern="^skip_username$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            select_currency,
            pattern="^currency_(INR|USDT)$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            submit_report,
            pattern="^submit_report$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            appeal_menu,
            pattern="^appeal_menu$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            start_appeal,
            pattern="^appeal_"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            submit_appeal,
            pattern="^submit_appeal$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            search_scammer,
            pattern="^search_scammer$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            official_mm,
            pattern="^official_mm$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            add_to_group,
            pattern="^add_to_group$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            show_main_menu,
            pattern="^main_menu$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel_action,
            pattern="^cancel_"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            report_text_input
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            appeal_text_input
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            search_input
        )
    )

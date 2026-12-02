import logging
import html
import re

from telegram import Update
from telegram.constants import ParseMode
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
# USER STATE
# ==========================================

USER_STATES = {}


def set_state(user_id, state):
    USER_STATES[user_id] = state


def get_state(user_id):
    return USER_STATES.get(user_id)


def clear_state(user_id):
    USER_STATES.pop(user_id, None)


# ==========================================
# PRIVATE CHAT CHECK
# ==========================================

async def private_only(update):

    if update.effective_chat.type != "private":

        if update.effective_message:
            await update.effective_message.reply_text(
                "Please contact me in private chat to use this bot."
            )

        return False

    return True


# ==========================================
# MEMBERSHIP VERIFICATION
# ==========================================

async def check_membership(context, user_id):

    required_chats = [
        config.MAIN_CHANNEL_ID,
        config.EXPOSE_CHANNEL_ID,
        config.MAIN_GROUP_ID,
    ]

    for chat_id in required_chats:

        try:

            member = await context.bot.get_chat_member(
                chat_id=chat_id,
                user_id=user_id
            )

            if member.status in ("left", "kicked"):
                return False

        except Exception:

            logger.exception(
                "Membership check failed for chat %s",
                chat_id
            )

            return False

    return True


# ==========================================
# START COMMAND
# ==========================================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not await private_only(update):
        return

    user = update.effective_user

    database.add_user(
        user_id=user.id,
        username=user.username,
        first_name=user.first_name
    )

    clear_state(user.id)

    is_joined = await check_membership(
        context,
        user.id
    )

    if not is_joined:

        text = (
            "👋 <b>WELCOME TO EXPOSE MAFIA</b>\n\n"
            "To access the bot, please join all the required "
            "channels and our community group.\n\n"
            "After joining, press the button below to verify."
        )

        await update.message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.force_join_keyboard()
        )

        return

    await show_main_menu(update, context)


# ==========================================
# MAIN MENU
# ==========================================

async def show_main_menu(
    update,
    context
):

    user = update.effective_user

    text = (
        "🦅 <b>EXPOSE MAFIA</b>\n"
        "<i>Community Reporting & Verification Platform</i>\n\n"
        f"Welcome, <b>{html.escape(user.first_name or 'User')}</b>!\n\n"
        "Choose an option below to continue."
    )

    if update.callback_query:

        await update.callback_query.message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.main_menu_keyboard()
        )

    else:

        await update.message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.main_menu_keyboard()
        )


# ==========================================
# VERIFY MEMBERSHIP
# ==========================================

async def verify_membership(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    is_joined = await check_membership(
        context,
        user_id
    )

    if not is_joined:

        await query.message.reply_text(
            "⚠️ <b>Membership Not Completed</b>\n\n"
            "Please join all required channels and groups, "
            "then press Verify Membership again.",
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.force_join_keyboard()
        )

        return

    await query.message.reply_text(
        "✅ <b>Membership Verified Successfully!</b>",
        parse_mode=ParseMode.HTML
    )

    await show_main_menu(update, context)


# ==========================================
# CANCEL
# ==========================================

async def cancel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    if query:
        await query.answer()

        user_id = query.from_user.id

        await query.message.reply_text(
            "❌ Operation cancelled."
        )

    else:
        user_id = update.effective_user.id

        await update.message.reply_text(
            "❌ Operation cancelled."
        )

    clear_state(user_id)


# ==========================================
# CREATE REPORT
# ==========================================

async def create_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    if not await check_membership(context, user_id):

        await query.message.reply_text(
            "⚠️ Please complete membership verification first.",
            reply_markup=keyboards.force_join_keyboard()
        )

        return

    set_state(user_id, {
        "step": "username",
        "report": {}
    })

    await query.message.reply_text(
        "🚨 <b>CREATE A REPORT</b>\n\n"
        "Enter the Telegram username of the person.\n\n"
        "You can skip this step if unavailable.",
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.skip_keyboard()
    )


# ==========================================
# REPORT TEXT INPUT
# ==========================================

async def process_report_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user_id = update.effective_user.id

    state = get_state(user_id)

    if not state or state.get("step") not in [
        "username",
        "chat_id",
        "display_name",
        "amount",
        "description",
        "proof_link"
    ]:
        return

    value = update.message.text.strip()

    step = state["step"]
    report = state["report"]

    if step == "username":

        report["username"] = value.lstrip("@")

        state["step"] = "chat_id"

        await update.message.reply_text(
            "🆔 Enter the Telegram Chat ID:",
            reply_markup=keyboards.cancel_keyboard()
        )

    elif step == "chat_id":

        if not value.isdigit():

            await update.message.reply_text(
                "⚠️ Please enter a valid numeric Telegram Chat ID."
            )

            return

        report["chat_id"] = value

        state["step"] = "display_name"

        await update.message.reply_text(
            "👤 Enter the display name:"
        )

    elif step == "display_name":

        report["display_name"] = value

        state["step"] = "amount"

        await update.message.reply_text(
            "💰 Enter the reported amount:"
        )

    elif step == "amount":

        try:

            amount = float(value)

            if amount <= 0:
                raise ValueError

        except ValueError:

            await update.message.reply_text(
                "⚠️ Enter a valid amount greater than zero."
            )

            return

        report["amount"] = amount

        state["step"] = "currency"

        await update.message.reply_text(
            "💱 Select the currency:",
            reply_markup=keyboards.currency_keyboard()
        )

    elif step == "description":

        report["description"] = value

        state["step"] = "proof_link"

        await update.message.reply_text(
            "🔗 Send the proof channel link.\n\n"
            "Example: https://t.me/example/123"
        )

    elif step == "proof_link":

        if not re.match(
            r"^https?://t\.me/[^\s]+$",
            value
        ):

            await update.message.reply_text(
                "⚠️ Please provide a valid Telegram proof link."
            )

            return

        report["proof_link"] = value

        await show_report_confirmation(
            update,
            context,
            user_id
        )


# ==========================================
# REPORT SKIP
# ==========================================

async def skip_report_field(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    state = get_state(user_id)

    if not state or state.get("step") != "username":
        return

    state["report"]["username"] = ""

    state["step"] = "chat_id"

    await query.message.reply_text(
        "🆔 Enter the Telegram Chat ID:",
        reply_markup=keyboards.cancel_keyboard()
    )


# ==========================================
# CURRENCY SELECTION
# ==========================================

async def select_currency(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    state = get_state(user_id)

    if not state or state.get("step") != "currency":
        return

    currency = query.data.replace(
        "currency_", ""
    )

    if currency not in ("INR", "USDT"):
        return

    state["report"]["currency"] = currency

    state["step"] = "description"

    await query.message.reply_text(
        "📝 Describe the incident clearly:"
    )


# ==========================================
# REPORT CONFIRMATION
# ==========================================

async def show_report_confirmation(
    update,
    context,
    user_id
):

    state = get_state(user_id)

    if not state:
        return

    report = state["report"]

    text = (
        "📋 <b>REPORT PREVIEW</b>\n\n"
        f"Username: @{html.escape(report.get('username') or 'Not Provided')}\n"
        f"Chat ID: {html.escape(report['chat_id'])}\n"
        f"Display Name: {html.escape(report['display_name'])}\n"
        f"Amount: {report['amount']} {report['currency']}\n"
        f"Description: {html.escape(report['description'])}\n"
        f"Proof: {html.escape(report['proof_link'])}\n\n"
        "Please review the information before submitting."
    )

    state["step"] = "confirmation"

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.report_confirmation_keyboard()
    )


# ==========================================
# SUBMIT REPORT
# ==========================================

async def submit_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    user = query.from_user

    state = get_state(user.id)

    if not state or state.get("step") != "confirmation":

        await query.message.reply_text(
            "⚠️ No active report found."
        )

        return

    report = state["report"]

    try:

        scammer_id = database.get_or_create_scammer(
            chat_id=report["chat_id"],
            username=report.get("username"),
            display_name=report["display_name"]
        )

        database.create_report(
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

        clear_state(user.id)

        await query.message.reply_text(
            "✅ <b>REPORT SUBMITTED</b>\n\n"
            "Your report has been submitted for review.\n"
            "You will be notified after moderation.",
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.main_menu_keyboard()
        )

    except Exception:

        logger.exception("Report submission failed.")

        await query.message.reply_text(
            "⚠️ Could not submit your report. Please try again later."
        )


# ==========================================
# APPEAL MENU
# ==========================================

async def appeal_menu(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    reports = database.get_user_reports(user_id)

    approved_reports = [
        report for report in reports
        if report.get("status") == "Approved"
    ]

    if not approved_reports:

        await query.message.reply_text(
            "⚖️ <b>NO ELIGIBLE REPORTS FOUND</b>\n\n"
            "You currently have no approved reports available for appeal.",
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.back_keyboard()
        )

        return

    await query.message.reply_text(
        "⚖️ <b>SELECT A REPORT TO APPEAL</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.appeal_report_keyboard(
            approved_reports
        )
    )


# ==========================================
# START APPEAL
# ==========================================

async def start_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    report_id = query.data.replace(
        "appeal_", "", 1
    )

    report = database.get_scammer_by_chat_id(
        report_id
    )

    # Verify ownership using the user's report history.
    reports = database.get_user_reports(user_id)

    selected = next(
        (
            item for item in reports
            if item.get("report_id") == report_id
            and item.get("status") == "Approved"
        ),
        None
    )

    if not selected:

        await query.message.reply_text(
            "⚠️ This report is not available for your appeal."
        )

        return

    set_state(user_id, {
        "step": "appeal_description",
        "appeal": {
            "report_id": report_id
        }
    })

    await query.message.reply_text(
        "⚖️ <b>SUBMIT AN APPEAL</b>\n\n"
        "Explain why you are appealing this report:",
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.cancel_keyboard()
    )


# ==========================================
# SEARCH SCAMMER
# ==========================================

async def search_scammer(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    set_state(
        query.from_user.id,
        {"step": "search"}
    )

    await query.message.reply_text(
        "🔍 <b>SEARCH REPORT</b>\n\n"
        "Enter the Telegram username or Chat ID:",
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.search_keyboard()
    )


# ==========================================
# GENERAL TEXT DISPATCHER
# ==========================================

async def text_dispatcher(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not update.message or not update.message.text:
        return

    if update.effective_chat.type != "private":
        return

    user_id = update.effective_user.id

    state = get_state(user_id)

    if not state:
        return

    step = state.get("step")

    if step in [
        "username",
        "chat_id",
        "display_name",
        "amount",
        "description",
        "proof_link"
    ]:

        await process_report_text(
            update,
            context
        )

    elif step == "appeal_description":

        state["appeal"]["description"] = update.message.text.strip()

        state["step"] = "appeal_exposure_link"

        await update.message.reply_text(
            "🔗 Send the existing public exposure post link:"
        )

    elif step == "appeal_exposure_link":

        link = update.message.text.strip()

        if not re.match(
            r"^https?://t\.me/[^\s]+$",
            link
        ):

            await update.message.reply_text(
                "⚠️ Please send a valid Telegram post link."
            )

            return

        state["appeal"]["exposure_link"] = link

        state["step"] = "appeal_confirmation"

        await update.message.reply_text(
            "⚖️ Confirm your appeal submission.",
            reply_markup=keyboards.appeal_confirmation_keyboard()
        )

    elif step == "search":

        search_value = update.message.text.strip()

        try:

            scammer = database.get_scammer_by_chat_id(
                search_value
            )

            if not scammer:

                await update.message.reply_text(
                    "🔍 No matching profile found."
                )

                return

            await update.message.reply_text(
                "🔍 <b>PROFILE FOUND</b>\n\n"
                f"Username: @{html.escape(scammer.get('username') or 'Not Provided')}\n"
                f"Display Name: {html.escape(scammer.get('display_name') or 'Unknown')}\n"
                f"Chat ID: {html.escape(str(scammer.get('chat_id') or 'Unknown'))}\n"
                f"Approved Reports: {scammer.get('total_approved_reports', 0)}\n"
                f"YD Score: {scammer.get('yd_score', 0)}",
                parse_mode=ParseMode.HTML
            )

        except Exception:

            logger.exception("Scammer search failed.")

            await update.message.reply_text(
                "⚠️ Search failed. Please try again."
            )

        clear_state(user_id)


# ==========================================
# SUBMIT APPEAL
# ==========================================

async def submit_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    state = get_state(user_id)

    if not state or state.get("step") != "appeal_confirmation":
        return

    appeal = state["appeal"]

    try:

        database.create_appeal(
            report_id=appeal["report_id"],
            user_id=user_id,
            description=appeal["description"],
            exposure_link=appeal["exposure_link"]
        )

        clear_state(user_id)

        await query.message.reply_text(
            "✅ <b>APPEAL SUBMITTED</b>\n\n"
            "Your appeal has been sent for review.",
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.main_menu_keyboard()
        )

    except Exception:

        logger.exception("Appeal submission failed.")

        await query.message.reply_text(
            "⚠️ Could not submit your appeal."
        )


# ==========================================
# BACK TO MENU
# ==========================================

async def back_to_menu(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    clear_state(query.from_user.id)

    await show_main_menu(
        update,
        context
    )


# ==========================================
# ADD TO GROUP
# ==========================================

async def add_to_group(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    await query.message.reply_text(
        "➕ <b>ADD EXPOSE MAFIA TO YOUR GROUP</b>\n\n"
        "Add the bot to your Telegram group using the button below.",
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.add_to_group_keyboard()
    )


# ==========================================
# REGISTER HANDLERS
# ==========================================

def register_handlers(application):

    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CallbackQueryHandler(
            verify_membership,
            pattern="^check_join$"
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
            skip_report_field,
            pattern="^skip$"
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
            add_to_group,
            pattern="^add_to_group$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            back_to_menu,
            pattern="^back_to_menu$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel,
            pattern="^cancel$"
        )
    )

    # One dispatcher handles all user text states.
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            text_dispatcher
        ),
        group=0
    )

    logger.info("User handlers registered.")

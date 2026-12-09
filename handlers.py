import logging
import html
import re
import sqlite3

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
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
import keyboards


logger = logging.getLogger(__name__)


# =====================================================
# HELPERS
# =====================================================

def escape(value):
    return html.escape(
        str(value if value is not None else "N/A")
    )


def get_state(context):
    return context.user_data.get("state")


def set_state(context, state):
    context.user_data["state"] = state


def clear_state(context):
    context.user_data.pop("state", None)


def back_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "⬅️ BACK TO MENU",
                callback_data="back_to_menu"
            )
        ]
    ])


def cancel_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✖️ CANCEL",
                callback_data="cancel"
            )
        ]
    ])


def skip_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "⏭ SKIP",
                callback_data="skip_field"
            )
        ],
        [
            InlineKeyboardButton(
                "✖️ CANCEL",
                callback_data="cancel"
            )
        ]
    ])


def currency_keyboard():
    return keyboards.currency_keyboard()


def report_confirmation_keyboard():
    return keyboards.report_confirmation_keyboard()


def appeal_confirmation_keyboard():
    return keyboards.appeal_confirmation_keyboard()


async def edit_or_reply(query, text, reply_markup=None):
    try:
        await query.edit_message_text(
            text=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

    except TelegramError:
        logger.exception("Message edit failed")

        try:
            await query.message.reply_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )
        except TelegramError:
            logger.exception("Fallback reply failed")


def save_prompt_message(context, message):
    context.user_data["prompt_chat_id"] = message.chat_id
    context.user_data["prompt_message_id"] = message.message_id


async def edit_prompt(context, text, reply_markup=None):
    """
    Edit the same bot prompt throughout the form.
    """

    chat_id = context.user_data.get("prompt_chat_id")
    message_id = context.user_data.get("prompt_message_id")

    if not chat_id or not message_id:
        logger.error("Prompt message information missing")
        return False

    try:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )
        return True

    except TelegramError:
        logger.exception("Could not edit prompt message")
        return False


async def private_only(update):
    if update.effective_chat.type != "private":
        await update.effective_message.reply_text(
            "Please continue in Personal DM to use Expose Mafia Bot."
        )
        return False

    return True


def valid_telegram_link(value):
    return bool(
        re.fullmatch(
            r"https://t\.me/[A-Za-z0-9_+/=?-]+",
            value
        )
    )


# =====================================================
# MEMBERSHIP CHECK
# =====================================================

async def check_membership(user_id, context):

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

            if member.status in ["left", "kicked"]:
                return False

        except TelegramError:
            logger.exception(
                "Membership check failed for chat %s",
                chat_id
            )
            return False

    return True


# =====================================================
# MAIN MENU
# =====================================================

async def show_main_menu(update, context):

    user = update.effective_user

    text = (
        f"Welcome <b>{escape(user.first_name)}</b>!\n\n"
        "<b>EXPOSE MAFIA</b>\n"
        "Select an option below."
    )

    banner = getattr(config, "WELCOME_BANNER", "")

    if banner:
        try:
            await context.bot.send_photo(
                chat_id=user.id,
                photo=banner,
                caption=text,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboards.main_menu_keyboard()
            )
            return

        except TelegramError:
            logger.exception("Welcome banner error")

    if update.callback_query:
        await edit_or_reply(
            update.callback_query,
            text,
            keyboards.main_menu_keyboard()
        )

    else:
        await update.effective_message.reply_text(
            text,
            reply_markup=keyboards.main_menu_keyboard(),
            parse_mode=ParseMode.HTML
        )


async def start(update, context):

    if not await private_only(update):
        return

    user = update.effective_user

    database.add_user(
        user_id=user.id,
        username=user.username,
        first_name=user.first_name
    )

    joined = await check_membership(user.id, context)

    if not joined:

        text = (
            "<b>WELCOME TO EXPOSE MAFIA</b>\n\n"
            "Please join all required channels and groups "
            "to continue."
        )

        await update.message.reply_text(
            text,
            reply_markup=keyboards.force_join_keyboard(),
            parse_mode=ParseMode.HTML
        )
        return

    database.set_user_verified(user.id, True)

    await show_main_menu(update, context)


async def report_command(update, context):

    if not await private_only(update):
        return

    await update.message.reply_text(
        "Please use the CREATE REPORT option from the main menu."
    )


# =====================================================
# MEMBERSHIP VERIFICATION
# =====================================================

async def verify_membership(update, context):

    query = update.callback_query
    await query.answer()

    joined = await check_membership(
        query.from_user.id,
        context
    )

    if not joined:
        await query.answer(
            "Please join all required channels and groups.",
            show_alert=True
        )
        return

    database.set_user_verified(query.from_user.id, True)

    await show_main_menu(update, context)


# =====================================================
# NAVIGATION
# =====================================================

async def back_to_menu(update, context):

    query = update.callback_query
    await query.answer()

    context.user_data.clear()

    await show_main_menu(update, context)


async def cancel(update, context):

    query = update.callback_query

    if query:
        await query.answer()

        context.user_data.clear()

        await edit_or_reply(
            query,
            "<b>Process Cancelled</b>\n\n"
            "You can start again from the main menu.",
            back_keyboard()
        )

    elif update.message:
        context.user_data.clear()

        await update.message.reply_text(
            "Process cancelled.",
            reply_markup=keyboards.main_menu_keyboard()
        )


# =====================================================
# CREATE REPORT
# =====================================================

async def create_report(update, context):

    query = update.callback_query
    await query.answer()

    joined = await check_membership(
        query.from_user.id,
        context
    )

    if not joined:
        await query.answer(
            "Please join all required channels and groups first.",
            show_alert=True
        )
        return

    context.user_data.clear()

    context.user_data["report_data"] = {}

    save_prompt_message(context, query.message)

    set_state(context, "username")

    await edit_prompt(
        context,
        "<b>📝 CREATE REPORT</b>\n\n"
        "<b>Step 1/8 — Telegram Username</b>\n\n"
        "Enter the reported person's Telegram username.\n"
        "Example: <code>@username</code>\n\n"
        "If unavailable, you can skip this step.",
        skip_keyboard()
    )


# =====================================================
# REPORT TEXT PROCESSING
# =====================================================

async def process_report(update, context):

    state = get_state(context)
    text = (update.message.text or "").strip()

    data = context.user_data.setdefault(
        "report_data",
        {}
    )

    if state == "username":

        if text.lower() == "skip":
            data["scammer_username"] = None

        else:
            username = text.lstrip("@")

            if not re.fullmatch(
                r"[A-Za-z0-9_]{5,32}",
                username
            ):
                await edit_prompt(
                    context,
                    "<b>Invalid Username</b>\n\n"
                    "Enter a valid Telegram username or skip.",
                    skip_keyboard()
                )
                return

            data["scammer_username"] = username

        set_state(context, "chat_id")

        await edit_prompt(
            context,
            "<b>Step 2/8 — Telegram Chat ID</b>\n\n"
            "Enter the Telegram Chat ID, if available.",
            skip_keyboard()
        )
        return

    if state == "chat_id":

        if text.lower() == "skip":
            data["scammer_chat_id"] = None

        else:
            try:
                data["scammer_chat_id"] = int(text)

            except ValueError:
                await edit_prompt(
                    context,
                    "<b>Invalid Chat ID</b>\n\n"
                    "Enter a numeric Chat ID or skip.",
                    skip_keyboard()
                )
                return

        if (
            not data.get("scammer_username")
            and not data.get("scammer_chat_id")
        ):
            set_state(context, "username")

            await edit_prompt(
                context,
                "<b>Username or Chat ID Required</b>\n\n"
                "At least one of these details is required.\n"
                "Please enter a username.",
                skip_keyboard()
            )
            return

        set_state(context, "display_name")

        await edit_prompt(
            context,
            "<b>Step 3/8 — Display Name</b>\n\n"
            "Enter the person's Telegram display name.",
            skip_keyboard()
        )
        return

    if state == "display_name":

        data["scammer_name"] = (
            None if text.lower() == "skip"
            else text[:100]
        )

        set_state(context, "amount")

        await edit_prompt(
            context,
            "<b>Step 4/8 — Disputed Amount</b>\n\n"
            "Enter the disputed amount.\n"
            "You can skip if it is not applicable.",
            skip_keyboard()
        )
        return

    if state == "amount":

        if text.lower() == "skip":
            data["amount"] = 0

        else:
            try:
                amount = float(text.replace(",", ""))

                if amount <= 0:
                    raise ValueError

                data["amount"] = amount

            except ValueError:
                await edit_prompt(
                    context,
                    "<b>Invalid Amount</b>\n\n"
                    "Enter a valid positive amount or skip.",
                    skip_keyboard()
                )
                return

        set_state(context, "currency")

        await edit_prompt(
            context,
            "<b>Step 5/8 — Currency</b>\n\n"
            "Select the currency of the disputed amount.",
            currency_keyboard()
        )
        return

    if state == "description":

        if len(text) < 10:
            await edit_prompt(
                context,
                "<b>Description Too Short</b>\n\n"
                "Please provide at least 10 characters.",
                cancel_keyboard()
            )
            return

        data["description"] = text[:3000]

        set_state(context, "proof_link")

        await edit_prompt(
            context,
            "<b>Step 7/8 — Proof Link</b>\n\n"
            "Send a Telegram link containing relevant proof.\n"
            "You can skip if no link is available.",
            skip_keyboard()
        )
        return

    if state == "proof_link":

        if text.lower() == "skip":
            data["proof_link"] = None

        else:
            if not valid_telegram_link(text):
                await edit_prompt(
                    context,
                    "<b>Invalid Proof Link</b>\n\n"
                    "Please send a valid Telegram link or skip.",
                    skip_keyboard()
                )
                return

            data["proof_link"] = text

        set_state(context, "confirm")

        await show_report_confirmation(update, context)


# =====================================================
# SKIP REPORT FIELD
# =====================================================

async def skip_field(update, context):

    query = update.callback_query
    await query.answer()

    state = get_state(context)

    data = context.user_data.setdefault(
        "report_data",
        {}
    )

    if state == "username":

        data["scammer_username"] = None
        set_state(context, "chat_id")

        message = (
            "<b>Step 2/8 — Telegram Chat ID</b>\n\n"
            "Enter the Telegram Chat ID, if available."
        )

        reply_markup = skip_keyboard()

    elif state == "chat_id":

        data["scammer_chat_id"] = None

        if not data.get("scammer_username"):
            await query.answer(
                "A username or Chat ID is required.",
                show_alert=True
            )
            return

        set_state(context, "display_name")

        message = (
            "<b>Step 3/8 — Display Name</b>\n\n"
            "Enter the person's Telegram display name."
        )

        reply_markup = skip_keyboard()

    elif state == "display_name":

        data["scammer_name"] = None
        set_state(context, "amount")

        message = (
            "<b>Step 4/8 — Disputed Amount</b>\n\n"
            "Enter the disputed amount."
        )

        reply_markup = skip_keyboard()

    elif state == "amount":

        data["amount"] = 0
        set_state(context, "currency")

        message = (
            "<b>Step 5/8 — Currency</b>\n\n"
            "Select the currency of the disputed amount."
        )

        reply_markup = currency_keyboard()

    elif state == "proof_link":

        data["proof_link"] = None
        set_state(context, "confirm")

        await show_report_confirmation(update, context)
        return

    else:
        return

    await edit_prompt(
        context,
        message,
        reply_markup
    )


# =====================================================
# SELECT CURRENCY
# =====================================================

async def select_currency(update, context):

    query = update.callback_query
    await query.answer()

    currency = query.data.replace(
        "currency_",
        "",
        1
    )

    allowed = [
        "INR",
        "USD",
        "USDT",
        "EUR",
        "GBP"
    ]

    if currency not in allowed:
        return

    data = context.user_data.setdefault(
        "report_data",
        {}
    )

    data["currency"] = currency

    set_state(context, "description")

    await edit_prompt(
        context,
        "<b>Step 6/8 — Report Description</b>\n\n"
        "Provide a clear description of the incident.\n"
        "Include relevant facts and details only.",
        cancel_keyboard()
    )


# =====================================================
# REPORT CONFIRMATION
# =====================================================

async def show_report_confirmation(update, context):

    data = context.user_data.get(
        "report_data",
        {}
    )

    username = data.get("scammer_username")

    if username:
        username = "@" + username

    text = (
        "<b>📋 REVIEW YOUR REPORT</b>\n\n"
        f"<b>Username:</b> {escape(username)}\n"
        f"<b>Chat ID:</b> {escape(data.get('scammer_chat_id'))}\n"
        f"<b>Display Name:</b> {escape(data.get('scammer_name'))}\n"
        f"<b>Amount:</b> {escape(data.get('amount'))} "
        f"{escape(data.get('currency'))}\n\n"
        f"<b>Description:</b>\n"
        f"{escape(data.get('description'))}\n\n"
        f"<b>Proof Link:</b> {escape(data.get('proof_link'))}\n\n"
        "<i>Your report will be reviewed by the moderation team.</i>"
    )

    if update.callback_query:
        await edit_prompt(
            context,
            text,
            report_confirmation_keyboard()
        )

    else:
        await edit_prompt(
            context,
            text,
            report_confirmation_keyboard()
        )


# =====================================================
# SUBMIT REPORT
# =====================================================

async def submit_report(update, context):

    query = update.callback_query
    await query.answer()

    if get_state(context) != "confirm":
        await query.answer(
            "Report session expired. Please start again.",
            show_alert=True
        )
        return

    data = context.user_data.get(
        "report_data",
        {}
    )

    try:
        report_id = database.create_report(
            reporter_id=query.from_user.id,
            scammer_chat_id=data.get("scammer_chat_id"),
            scammer_username=data.get("scammer_username"),
            scammer_name=data.get("scammer_name"),
            amount=data.get("amount", 0),
            currency=data.get("currency"),
            description=data.get("description"),
            proof_link=data.get("proof_link")
        )

        report = database.get_report(report_id)

        if not report:
            raise RuntimeError(
                "Report was saved but could not be retrieved."
            )

        username = data.get("scammer_username")

        if username:
            username = "@" + username

        proof_link = data.get("proof_link")

        log_text = (
            "🆕 <b>NEW REPORT SUBMITTED</b>\n\n"
            f"<b>Report ID:</b> <code>{escape(report_id)}</code>\n"
            f"<b>Reporter:</b> {escape(query.from_user.first_name)}\n"
            f"<b>Reporter ID:</b> <code>{query.from_user.id}</code>\n\n"
            f"<b>Reported Username:</b> {escape(username)}\n"
            f"<b>Chat ID:</b> <code>{escape(data.get('scammer_chat_id'))}</code>\n"
            f"<b>Display Name:</b> {escape(data.get('scammer_name'))}\n"
            f"<b>Amount:</b> {escape(data.get('amount'))} "
            f"{escape(data.get('currency'))}\n\n"
            f"<b>Description:</b>\n{escape(data.get('description'))}\n\n"
            f"<b>Proof:</b> {escape(proof_link)}\n\n"
            "<b>Status:</b> Pending Approval"
        )

        # Admin log must succeed before user gets success confirmation.
        await context.bot.send_message(
            chat_id=config.ADMIN_LOG_CHANNEL_ID,
            text=log_text,
            reply_markup=keyboards.admin_report_notification_keyboard(report),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

        context.user_data.clear()

        await edit_or_reply(
            query,
            "<b>✅ REPORT SUBMITTED</b>\n\n"
            f"<b>Report ID:</b> <code>{escape(report_id)}</code>\n"
            "<b>Status:</b> Pending Approval\n\n"
            "Your report has been forwarded to the moderation team.",
            back_keyboard()
        )

    except Exception:
        logger.exception("Report submission or admin notification failed")

        await edit_or_reply(
            query,
            "<b>⚠️ SUBMISSION NOT CONFIRMED</b>\n\n"
            "Your report could not be fully forwarded to the "
            "moderation team.\n\n"
            "Please contact the support team before submitting "
            "another report.",
            back_keyboard()
        )


# =====================================================
# APPEAL MENU
# =====================================================

async def appeal_menu(update, context):

    query = update.callback_query
    await query.answer()

    reports = database.get_user_reports(
        query.from_user.id
    )

    approved = [
        report for report in reports
        if report.get("status") == "Approved"
    ]

    if not approved:
        await edit_or_reply(
            query,
            "<b>NO ELIGIBLE REPORTS</b>\n\n"
            "You currently have no approved reports eligible for appeal.",
            back_keyboard()
        )
        return

    await edit_or_reply(
        query,
        "<b>⚖️ SELECT A REPORT TO APPEAL</b>\n\n"
        "Choose one of your approved reports.",
        keyboards.appeal_list_keyboard(approved)
    )


# =====================================================
# START APPEAL
# =====================================================

async def start_appeal(update, context):

    query = update.callback_query
    await query.answer()

    report_id = query.data.replace(
        "appeal_",
        "",
        1
    )

    report = database.get_report(report_id)

    if not report:
        await query.answer(
            "Report not found.",
            show_alert=True
        )
        return

    if report.get("reporter_id") != query.from_user.id:
        await query.answer(
            "You can only appeal your own report.",
            show_alert=True
        )
        return

    if report.get("status") != "Approved":
        await query.answer(
            "Only approved reports can be appealed.",
            show_alert=True
        )
        return

    context.user_data.clear()

    context.user_data["appeal_data"] = {
        "report_id": report_id
    }

    save_prompt_message(
        context,
        query.message
    )

    set_state(context, "appeal_description")

    await edit_prompt(
        context,
        f"<b>⚖️ APPEAL — {escape(report_id)}</b>\n\n"
        "<b>Step 1/2 — Appeal Reason</b>\n\n"
        "Explain why this report should be reviewed again.",
        cancel_keyboard()
    )


# =====================================================
# APPEAL TEXT PROCESSING
# =====================================================

async def process_appeal(update, context):

    state = get_state(context)
    text = (update.message.text or "").strip()

    data = context.user_data.setdefault(
        "appeal_data",
        {}
    )

    if state == "appeal_description":

        if len(text) < 10:
            await edit_prompt(
                context,
                "<b>Appeal Description Too Short</b>\n\n"
                "Please provide at least 10 characters.",
                cancel_keyboard()
            )
            return

        data["description"] = text[:3000]

        set_state(context, "appeal_link")

        await edit_prompt(
            context,
            "<b>Step 2/2 — Exposure Post Link</b>\n\n"
            "Send the Telegram link of the relevant exposure post.",
            cancel_keyboard()
        )
        return

    if state == "appeal_link":

        if not valid_telegram_link(text):
            await edit_prompt(
                context,
                "<b>Invalid Telegram Link</b>\n\n"
                "Please send a valid Telegram post link.",
                cancel_keyboard()
            )
            return

        data["exposure_link"] = text

        set_state(context, "appeal_confirm")

        confirmation_text = (
            "<b>📋 REVIEW YOUR APPEAL</b>\n\n"
            f"<b>Report ID:</b> {escape(data.get('report_id'))}\n\n"
            f"<b>Reason:</b>\n{escape(data.get('description'))}\n\n"
            f"<b>Exposure Link:</b> {escape(text)}\n\n"
            "Submit your appeal for moderation review."
        )

        await edit_prompt(
            context,
            confirmation_text,
            appeal_confirmation_keyboard()
        )


# =====================================================
# SUBMIT APPEAL
# =====================================================

async def submit_appeal(update, context):

    query = update.callback_query
    await query.answer()

    if get_state(context) != "appeal_confirm":
        await query.answer(
            "Appeal session expired.",
            show_alert=True
        )
        return

    data = context.user_data.get(
        "appeal_data",
        {}
    )

    try:
        appeal_id = database.create_appeal(
            report_id=data["report_id"],
            user_id=query.from_user.id,
            description=data["description"],
            exposure_link=data["exposure_link"]
        )

        appeal_log = (
            "📩 <b>NEW APPEAL SUBMITTED</b>\n\n"
            f"<b>Appeal ID:</b> <code>{escape(appeal_id)}</code>\n"
            f"<b>Report ID:</b> <code>{escape(data['report_id'])}</code>\n"
            f"<b>User ID:</b> <code>{query.from_user.id}</code>\n\n"
            f"<b>Description:</b>\n{escape(data['description'])}\n\n"
            f"<b>Exposure Link:</b> {escape(data['exposure_link'])}\n\n"
            "<b>Status:</b> Pending"
        )

        await context.bot.send_message(
            chat_id=config.ADMIN_LOG_CHANNEL_ID,
            text=appeal_log,
            reply_markup=keyboards.appeal_review_keyboard(appeal_id),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

        context.user_data.clear()

        await edit_or_reply(
            query,
            "<b>✅ APPEAL SUBMITTED</b>\n\n"
            f"<b>Appeal ID:</b> <code>{escape(appeal_id)}</code>\n"
            "<b>Status:</b> Pending\n\n"
            "Your appeal has been forwarded to the moderation team.",
            back_keyboard()
        )

    except Exception:
        logger.exception("Appeal submission or notification failed")

        await edit_or_reply(
            query,
            "<b>⚠️ SUBMISSION NOT CONFIRMED</b>\n\n"
            "Your appeal could not be fully forwarded to the "
            "moderation team.\n\n"
            "Please contact the support team before submitting again.",
            back_keyboard()
        )


# =====================================================
# SEARCH USERNAME
# =====================================================

async def search_scammer(update, context):

    query = update.callback_query
    await query.answer()

    context.user_data.clear()

    save_prompt_message(
        context,
        query.message
    )

    set_state(context, "search_scammer")

    await edit_prompt(
        context,
        "<b>🔎 SEARCH USERNAME</b>\n\n"
        "Enter a Telegram username or Chat ID.\n"
        "Example: <code>@username</code>",
        cancel_keyboard()
    )


def search_by_username(username):

    connection = sqlite3.connect(
        config.DATABASE_FILE
    )

    connection.row_factory = sqlite3.Row

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT *
            FROM scammers
            WHERE LOWER(username) = LOWER(?)
            LIMIT 1
            """,
            (username,)
        )

        result = cursor.fetchone()

        return dict(result) if result else None

    finally:
        connection.close()


async def process_search(update, context):

    value = (update.message.text or "").strip()

    scammer = None

    try:
        if value.lstrip("-").isdigit():

            scammer = database.get_scammer_by_chat_id(
                int(value)
            )

        else:
            username = value.lstrip("@")

            if re.fullmatch(
                r"[A-Za-z0-9_]{5,32}",
                username
            ):
                scammer = search_by_username(username)

    except Exception:
        logger.exception("Search failed")

    clear_state(context)

    if not scammer:
        await edit_prompt(
            context,
            "<b>NO MATCHING RECORD FOUND</b>\n\n"
            "No matching record is currently available.",
            back_keyboard()
        )
        return

    reports = database.get_scammer_reports(
        scammer["id"]
    )

    username = scammer.get("username")

    if username:
        username = "@" + username

    result_text = (
        "<b>🔎 SEARCH RESULT</b>\n\n"
        f"<b>Username:</b> {escape(username)}\n"
        f"<b>Display Name:</b> {escape(scammer.get('display_name'))}\n"
        f"<b>Approved Reports:</b> "
        f"{escape(scammer.get('total_approved_reports', 0))}\n"
        f"<b>YD Score:</b> {escape(scammer.get('yd_score', 0))}\n"
        f"<b>Total Records:</b> {len(reports)}\n\n"
        "<i>Records are based on user-submitted reports. "
        "They are not independent proof of wrongdoing.</i>"
    )

    await edit_prompt(
        context,
        result_text,
        back_keyboard()
    )


# =====================================================
# PUBLIC STATISTICS
# =====================================================

async def public_statistics(update, context):

    query = update.callback_query
    await query.answer()

    stats = database.get_public_stats() or {}

    text = (
        "<b>📊 EXPOSE MAFIA STATISTICS</b>\n\n"
        f"👥 Total Users: <b>{stats.get('total_users', 0)}</b>\n"
        f"📄 Total Reports: <b>{stats.get('total_reports', 0)}</b>\n"
        f"⏳ Pending: <b>{stats.get('pending_reports', 0)}</b>\n"
        f"✅ Approved: <b>{stats.get('approved_reports', 0)}</b>\n"
        f"❌ Rejected: <b>{stats.get('rejected_reports', 0)}</b>\n"
        f"🛡 Appeal Cleared: "
        f"<b>{stats.get('appeal_cleared_reports', 0)}</b>"
    )

    await edit_or_reply(
        query,
        text,
        keyboards.public_statistics_keyboard()
    )


# =====================================================
# ADD BOT TO GROUP
# =====================================================

async def add_to_group(update, context):

    query = update.callback_query
    await query.answer()

    await edit_or_reply(
        query,
        "<b>➕ ADD EXPOSE MAFIA TO YOUR GROUP</b>\n\n"
        "Use the button below to add the bot to your Telegram group.",
        keyboards.add_to_group_keyboard()
    )


# =====================================================
# TEXT MESSAGE ROUTER
# =====================================================

async def process_text_message(update, context):

    if not update.message or not update.message.text:
        return

    if update.effective_chat.type != "private":
        return

    state = get_state(context)

    if state in [
        "username",
        "chat_id",
        "display_name",
        "amount",
        "description",
        "proof_link"
    ]:
        await process_report(update, context)
        return

    if state in [
        "appeal_description",
        "appeal_link"
    ]:
        await process_appeal(update, context)
        return

    if state == "search_scammer":
        await process_search(update, context)
        return


# =====================================================
# REGISTER HANDLERS
# =====================================================

def register_handlers(application):

    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("report", report_command)
    )

    application.add_handler(
        CommandHandler("cancel", cancel)
    )

    application.add_handler(
        CallbackQueryHandler(
            verify_membership,
            pattern=r"^check_join$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            create_report,
            pattern=r"^create_report$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            skip_field,
            pattern=r"^skip_field$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            select_currency,
            pattern=r"^currency_(INR|USD|USDT|EUR|GBP)$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            submit_report,
            pattern=r"^submit_report$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            appeal_menu,
            pattern=r"^appeal_menu$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            start_appeal,
            pattern=r"^appeal_[A-Za-z0-9-]+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            submit_appeal,
            pattern=r"^submit_appeal$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            search_scammer,
            pattern=r"^search_scammer$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            public_statistics,
            pattern=r"^public_statistics$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            add_to_group,
            pattern=r"^add_to_group$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            back_to_menu,
            pattern=r"^back_to_menu$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel,
            pattern=r"^cancel$"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            process_text_message
        )
    )

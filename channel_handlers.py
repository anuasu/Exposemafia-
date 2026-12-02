import logging
import html
import sqlite3

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.constants import ParseMode

import config
import database


logger = logging.getLogger(__name__)


# ==========================================
# DATABASE HELPER
# ==========================================

def save_exposure_message_id(report_id, message_id):

    conn = database.get_connection()

    try:
        conn.execute(
            """
            UPDATE reports
            SET exposure_message_id = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE report_id = ?
            """,
            (message_id, report_id)
        )

        conn.commit()

    finally:
        conn.close()


# ==========================================
# EXPOSURE BUTTONS
# ==========================================

def get_exposure_keyboard(report):

    username = report.get("scammer_username")
    chat_id = report.get("scammer_chat_id")
    proof_link = report.get("proof_link")

    buttons = []

    # View Profile
    if username:
        profile_link = f"https://t.me/{username.lstrip('@')}"
    else:
        profile_link = f"tg://user?id={chat_id}"

    buttons.append([
        InlineKeyboardButton(
            "👤 View Profile",
            url=profile_link
        )
    ])

    # View Proof
    if proof_link and proof_link.startswith(("https://", "http://")):
        buttons.append([
            InlineKeyboardButton(
                "📎 View Proof",
                url=proof_link
            )
        ])

    # Official MM
    buttons.append([
        InlineKeyboardButton(
            "🤝 Official MM",
            url=config.OFFICIAL_MM_LINK
        )
    ])

    # Community
    buttons.append([
        InlineKeyboardButton(
            "🌐 Community",
            url=config.COMMUNITY_LINK
        )
    ])

    return InlineKeyboardMarkup(buttons)


# ==========================================
# PUBLISH EXPOSURE
# ==========================================

async def publish_exposure(context, report):

    channel_id = config.EXPOSURE_LIVE_CHANNEL_ID

    if not channel_id:
        raise ValueError(
            "EXPOSURE_LIVE_CHANNEL_ID is not configured."
        )

    report_id = report["report_id"]

    username = report.get("scammer_username") or "Not Provided"
    display_name = report.get("scammer_name") or "Unknown"
    chat_id = report.get("scammer_chat_id")
    amount = report.get("amount", "Not Provided")
    currency = report.get("currency", "")
    description = report.get("description") or "No description provided."

    text = (
        "🚨 <b>REPORT OF THIS GUY</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"🆔 <b>Report ID:</b> "
        f"<code>{html.escape(str(report_id))}</code>\n"
        f"👤 <b>Username:</b> @{html.escape(str(username).lstrip('@'))}\n"
        f"📛 <b>Name:</b> {html.escape(str(display_name))}\n"
        f"🆔 <b>Chat ID:</b> <code>{html.escape(str(chat_id))}</code>\n"
        f"💰 <b>Reported Amount:</b> "
        f"{html.escape(str(amount))} {html.escape(str(currency))}\n\n"
        "📝 <b>Report Details:</b>\n"
        f"{html.escape(str(description))}\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "⚠️ <i>This post contains a user-submitted allegation. "
        "Please review the available evidence independently. "
        "Do not harass or contact anyone based on this post.</i>\n\n"
        "🛡️ <b>EXPOSE MAFIA</b>"
    )

    message = await context.bot.send_message(
        chat_id=channel_id,
        text=text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_exposure_keyboard(report),
        disable_web_page_preview=True
    )

    save_exposure_message_id(
        report_id,
        message.message_id
    )

    logger.info(
        "Exposure published for report %s",
        report_id
    )

    return message


# ==========================================
# APPEAL CLEARED BUTTON
# ==========================================

def get_appeal_cleared_keyboard():

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🤝 Official MM",
                url=config.OFFICIAL_MM_LINK
            )
        ]
    ])


# ==========================================
# PUBLISH APPEAL CLEARED
# ==========================================

async def publish_appeal_cleared(context, report):

    channel_id = config.EXPOSURE_LIVE_CHANNEL_ID
    message_id = report.get("exposure_message_id")

    if not channel_id:
        raise ValueError(
            "EXPOSURE_LIVE_CHANNEL_ID is not configured."
        )

    if not message_id:
        raise ValueError(
            "Original exposure message ID not found."
        )

    text = (
        "✅ <b>THIS GUY IS NOT A SCAMMER</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"🆔 <b>Report ID:</b> "
        f"<code>{html.escape(str(report['report_id']))}</code>\n\n"
        "The appeal for this report has been reviewed "
        "and approved by the administration.\n\n"
        "The previous report details and proof are no longer displayed.\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🛡️ <b>EXPOSE MAFIA</b>"
    )

    try:

        message = await context.bot.edit_message_text(
            chat_id=channel_id,
            message_id=message_id,
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_appeal_cleared_keyboard(),
            disable_web_page_preview=True
        )

        logger.info(
            "Exposure post updated after appeal: %s",
            report["report_id"]
        )

        return message

    except Exception:

        logger.exception(
            "Could not update exposure post after appeal."
        )

        raise


# ==========================================
# GET EXPOSURE MESSAGE ID
# ==========================================

def get_exposure_message_id(report_id):

    conn = database.get_connection()

    try:

        row = conn.execute(
            """
            SELECT exposure_message_id
            FROM reports
            WHERE report_id = ?
            """,
            (report_id,)
        ).fetchone()

        if row:
            return row[0]

        return None

    finally:
        conn.close()


logger.info("Channel handlers loaded.")

from telegram import Update
from telegram.ext import ContextTypes

import config
import database
import keyboards


# ==========================================
# EXPOSURE CHANNEL POST
# ==========================================

async def publish_exposure(
    context: ContextTypes.DEFAULT_TYPE,
    report
):
    """
    Publishes an approved report to the exposure channel.
    """

    chat_id = report["scammer_chat_id"]
    proof_link = report["proof_link"]

    username = report.get("scammer_username")
    display_name = report.get("scammer_name", "Unknown")

    total_reports = report.get("total_approved_reports", 1)
    yd_score = report.get("yd_score", 0)

    username_text = f"@{username}" if username else "Not available"

    text = (
        "🚨 <b>REPORT OF THIS GUY</b>\n\n"
        f"👤 <b>Name:</b> {display_name}\n"
        f"🔖 <b>Username:</b> {username_text}\n\n"
        f"📊 <b>Total Reports:</b> {total_reports}\n"
        f"⚠️ <b>YD Score:</b> {yd_score}\n\n"
        "⚠️ Avoid making deals without proper verification. "
        "Review the available proof and stay alert.\n\n"
        f"<code>Report ID: {report['report_id']}</code>"
    )

    reply_markup = keyboards.exposure_keyboard(
        chat_id=chat_id,
        proof_link=proof_link,
        mm_link=config.OFFICIAL_MM_LINK,
        community_link=config.COMMUNITY_LINK
    )

    banner = config.EXPOSURE_BANNER

    if banner:

        message = await context.bot.send_photo(
            chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
            photo=banner,
            caption=text,
            parse_mode="HTML",
            reply_markup=reply_markup
        )

    else:

        message = await context.bot.send_message(
            chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
            text=text,
            parse_mode="HTML",
            reply_markup=reply_markup
        )

    return message.message_id


# ==========================================
# APPEAL CLEARED POST
# ==========================================

async def publish_appeal_cleared(
    context: ContextTypes.DEFAULT_TYPE,
    report
):
    """
    Edits the existing exposure post after a successful appeal.
    """

    message_id = report.get("exposure_message_id")

    if not message_id:
        raise ValueError("Exposure message ID not found.")

    chat_id = report["scammer_chat_id"]

    username = report.get("scammer_username")
    display_name = report.get("scammer_name", "Unknown")

    username_text = f"@{username}" if username else "Not available"

    text = (
        "⚖️ <b>THIS GUY IS NOT A SCAMMER.</b>\n\n"
        f"👤 <b>Name:</b> {display_name}\n"
        f"🔖 <b>Username:</b> {username_text}\n"
        f"🆔 <b>Chat ID:</b> <code>({chat_id})</code>"
    )

    keyboard = keyboards.appeal_cleared_keyboard(
        config.OFFICIAL_MM_LINK
    )

    banner = config.APPEAL_CLEARED_BANNER

    if banner:

        await context.bot.edit_message_media(
            chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
            message_id=message_id,
            media={
                "type": "photo",
                "media": banner,
                "caption": text,
                "parse_mode": "HTML"
            },
            reply_markup=keyboard
        )

    else:

        await context.bot.edit_message_caption(
            chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
            message_id=message_id,
            caption=text,
            parse_mode="HTML",
            reply_markup=keyboard
        )


# ==========================================
# REMOVE EXPOSURE POST BUTTONS
# ==========================================

async def remove_exposure_buttons(
    context: ContextTypes.DEFAULT_TYPE,
    message_id
):

    await context.bot.edit_message_reply_markup(
        chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
        message_id=message_id,
        reply_markup=None
    )

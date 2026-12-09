import logging
from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.error import TelegramError

import config
import database


logger = logging.getLogger(__name__)


# -------------------- EXPOSURE KEYBOARD --------------------

def get_exposure_keyboard(report):
    """Four public buttons: profile/proof, then official MM/community."""
    scammer_chat_id = report.get("scammer_chat_id")
    username = (report.get("scammer_username") or "").strip().lstrip("@")

    if scammer_chat_id:
        profile_url = f"tg://openmessage?user_id={scammer_chat_id}"
    elif username:
        profile_url = f"https://t.me/{username}"
    else:
        profile_url = None

    proof_link = report.get("proof_link")

    profile_button = InlineKeyboardButton(
        "👤 View Profile",
        url=profile_url or config.COMMUNITY_LINK,
        style="primary"
    )
    proof_button = InlineKeyboardButton(
        "📎 View Proof",
        url=proof_link or config.COMMUNITY_LINK,
        style="success"
    )
    official_button = InlineKeyboardButton(
        "🛡 Official MM",
        url=config.OFFICIAL_MM_LINK,
        style="danger"
    )
    community_button = InlineKeyboardButton(
        "🌐 Community",
        url=config.COMMUNITY_LINK,
        style="success"
    )

    return InlineKeyboardMarkup([
        [profile_button, proof_button],
        [official_button],
        [community_button]
    ])


# -------------------- EXPOSURE MESSAGE --------------------

def build_exposure_text(report):
    username = (report.get("scammer_username") or "").strip().lstrip("@")
    username_display = f"@{escape(username)}" if username else "N/A"
    chat_id = report.get("scammer_chat_id") or "N/A"

    # get_report() supplies this count from the scammers table.
    total_reports = report.get("total_approved_reports")
    if total_reports is None:
        total_reports = report.get("yd_score")
    if total_reports is None:
        total_reports = 1

    return (
        "⚠️ <b>THIS ACCOUNT IS EXPOSED</b>\n\n"
        f"👤 <b>Username:</b> {username_display}\n"
        f"🆔 <b>Chat ID:</b> {escape(str(chat_id))}\n"
        f"📊 <b>Total Reports:</b> {escape(str(total_reports))}\n\n"
        "<blockquote>"
        "This account has been reported and exposed by <b>Expose Mafia</b>. "
        "Please review and verify the available proof before dealing with this account."
        "</blockquote>"
    )


# -------------------- PUBLISH EXPOSURE --------------------

async def publish_exposure(context, report):
    """Publish the concise approved report card with optional banner."""
    if not config.EXPOSURE_LIVE_CHANNEL_ID:
        logger.error("EXPOSURE_LIVE_CHANNEL_ID is not configured.")
        return False

    try:
        text = build_exposure_text(report)
        banner = database.get_setting("exposure_banner") or getattr(config, "EXPOSURE_BANNER", "")
        if banner:
            message = await context.bot.send_photo(
                chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                photo=banner,
                caption=text,
                parse_mode="HTML",
                reply_markup=get_exposure_keyboard(report)
            )
        else:
            message = await context.bot.send_message(
                chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                text=text,
                parse_mode="HTML",
                reply_markup=get_exposure_keyboard(report),
                disable_web_page_preview=True
            )

        database.set_exposure_message_id(report["id"], message.message_id)
        return True
    except TelegramError:
        logger.exception("Failed to publish exposure for report %s", report.get("id"))
        return False
    except Exception:
        logger.exception("Unexpected exposure publication error for report %s", report.get("id"))
        return False


# -------------------- APPEAL CLEARED MESSAGE --------------------

def build_appeal_cleared_text(report):
    report_id = report.get("id", "N/A")

    return (
        "✅ *REPORT CLEARED AFTER APPEAL*\n\n"
        f"🆔 Report ID: `{report_id}`\n\n"
        "The appeal for this report has been reviewed and approved "
        "by the moderation team.\n\n"
        "The original allegation should no longer be treated as "
        "an active report.\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🛡 This update reflects the outcome of the appeal review."
    )


# -------------------- UPDATE EXPOSURE AFTER APPEAL --------------------

async def publish_appeal_cleared(context, report):
    """
    Edits the existing exposure post after an appeal is approved.
    """

    message_id = report.get("exposure_message_id")

    if not message_id:
        logger.warning(
            "No exposure message ID found for report %s",
            report.get("id")
        )
        return False

    try:
        caption = build_appeal_cleared_text(report)
        appeal_banner = database.get_setting("appeal_banner") or getattr(config, "APPEAL_BANNER", "")
        appeal_markup = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🛡 Official MM",
                    url=config.OFFICIAL_MM_LINK,
                    style="danger"
                )
            ],
            [
                InlineKeyboardButton(
                    "🌐 Community",
                    url=config.COMMUNITY_LINK,
                    style="success"
                )
            ]
        ])

        if appeal_banner:
            try:
                await context.bot.edit_message_media(
                    chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                    message_id=message_id,
                    media=InputMediaPhoto(
                        media=appeal_banner,
                        caption=caption,
                        parse_mode="Markdown"
                    ),
                    reply_markup=appeal_markup
                )
            except TelegramError:
                # Text-only old posts cannot be converted to photo in-place.
                logger.warning(
                    "Could not replace media for cleared report %s; trying caption edit.",
                    report.get("id")
                )
                await context.bot.edit_message_caption(
                    chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                    message_id=message_id,
                    caption=caption,
                    parse_mode="Markdown",
                    reply_markup=appeal_markup
                )
        else:
            await context.bot.edit_message_caption(
                chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                message_id=message_id,
                caption=caption,
                parse_mode="Markdown",
                reply_markup=appeal_markup
            )

        return True

    except TelegramError:
        logger.exception(
            "Failed to edit exposure post for report %s",
            report.get("id")
        )
        return False

    except Exception:
        logger.exception(
            "Unexpected error while clearing report %s",
            report.get("id")
        )
        return False

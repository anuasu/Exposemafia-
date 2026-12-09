import logging
from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.error import TelegramError

import config
import database


logger = logging.getLogger(__name__)


# -------------------- EXPOSURE KEYBOARD --------------------

def get_exposure_keyboard(report):
    """Build the four-button layout used on the original exposure card."""
    rows = []

    chat_id = report.get("scammer_chat_id")
    username = (report.get("scammer_username") or "").strip().lstrip("@")

    if chat_id:
        profile_url = f"tg://openmessage?user_id={chat_id}"
    elif username:
        profile_url = f"https://t.me/{username}"
    else:
        profile_url = None

    # Row 1: Profile and proof side by side.
    first_row = []
    if profile_url:
        first_row.append(InlineKeyboardButton(
            "👤 View Profile", url=profile_url, style="primary"
        ))

    proof_link = report.get("proof_link")
    if proof_link:
        first_row.append(InlineKeyboardButton(
            "📎 View Proof", url=proof_link, style="success"
        ))
    if first_row:
        rows.append(first_row)

    # Keep Official MM and Community on separate full-width rows.
    rows.append([
        InlineKeyboardButton(
            "🛡️ Official MM", url=config.OFFICIAL_MM_LINK, style="danger"
        )
    ])
    rows.append([
        InlineKeyboardButton(
            "🌐 Community", url=config.COMMUNITY_LINK, style="success"
        )
    ])
    return InlineKeyboardMarkup(rows)


# -------------------- EXPOSURE MESSAGE --------------------

def build_exposure_text(report):
    """Return the original professional exposure-card caption."""
    username = (report.get("scammer_username") or "").strip().lstrip("@")
    username_value = f"@{escape(username)}" if username else "N/A"
    chat_id = report.get("scammer_chat_id") or "N/A"

    # get_report() supplies this count after the report is approved.
    total_reports = report.get("total_approved_reports")
    if total_reports is None:
        total_reports = report.get("yd_score", 0)

    return (
        "⚠️ <b>THIS ACCOUNT IS EXPOSED</b>\n\n"
        f"👤 <b>Username:</b> {username_value}\n"
        f"🆔 <b>Chat ID:</b> {escape(str(chat_id))}\n"
        f"📊 <b>Total Reports:</b> {escape(str(total_reports))}\n\n"
        "<blockquote>This account has been reported and exposed by "
        "<b>Expose Mafia</b>. Please review and verify the available proof "
        "before dealing with this account.</blockquote>"
    )


# -------------------- PUBLISH EXPOSURE --------------------

async def publish_exposure(context, report):
    """Publish the concise approved report card with optional banner."""
    if not config.EXPOSURE_LIVE_CHANNEL_ID:
        logger.error("EXPOSURE_LIVE_CHANNEL_ID is not configured.")
        return False

    try:
        text = build_exposure_text(report)
        banner = database.get_banner("exposure") or getattr(config, "EXPOSURE_BANNER", "")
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
        markup = InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "🛡️ OFFICIAL MM",
                url=config.OFFICIAL_MM_LINK,
                style="success"
            )],
            [InlineKeyboardButton(
                "🌐 COMMUNITY",
                url=config.COMMUNITY_LINK,
                style="success"
            )]
        ])
        appeal_banner = database.get_banner("appeal") or getattr(config, "APPEAL_CLEARED_BANNER", "")

        if appeal_banner:
            # Replace the image as well as the caption when the original exposure post is a photo.
            try:
                await context.bot.edit_message_media(
                    chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                    message_id=message_id,
                    media=InputMediaPhoto(
                        media=appeal_banner,
                        caption=build_appeal_cleared_text(report),
                        parse_mode="HTML"
                    ),
                    reply_markup=markup
                )
            except TelegramError:
                # Older exposure posts may be text-only; update their text instead.
                await context.bot.edit_message_text(
                    chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                    message_id=message_id,
                    text=build_appeal_cleared_text(report),
                    parse_mode="HTML",
                    reply_markup=markup,
                    disable_web_page_preview=True
                )
        else:
            await context.bot.edit_message_caption(
                chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                message_id=message_id,
                caption=build_appeal_cleared_text(report),
                parse_mode="HTML",
                reply_markup=markup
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

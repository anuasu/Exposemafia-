import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import TelegramError

import config
import database


logger = logging.getLogger(__name__)


# -------------------- EXPOSURE KEYBOARD --------------------

def get_exposure_keyboard(report):
    buttons = []

    username = report.get("scammer_username")

    if username:
        username = username.lstrip("@")
        buttons.append([
            InlineKeyboardButton(
                "👤 View Username",
                url=f"https://t.me/{username}"
            )
        ])

    proof_link = report.get("proof_link")

    if proof_link:
        buttons.append([
            InlineKeyboardButton(
                "📎 View Submitted Proof",
                url=proof_link
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            "🛡 Official MM",
            url=config.OFFICIAL_MM_LINK
        ),
        InlineKeyboardButton(
            "🌐 Community",
            url=config.COMMUNITY_LINK
        )
    ])

    return InlineKeyboardMarkup(buttons)


# -------------------- EXPOSURE MESSAGE --------------------

def build_exposure_text(report):
    report_id = report.get("id", "N/A")
    username = report.get("scammer_username") or "Not provided"
    display_name = report.get("scammer_name") or "Not provided"
    amount = report.get("amount") or "Not provided"
    currency = report.get("currency") or ""
    description = report.get("description") or "Not provided"

    if username != "Not provided":
        username = "@" + username.lstrip("@")

    return (
        "⚠️ *COMMUNITY REPORT*\n\n"
        f"🆔 Report ID: `{report_id}`\n"
        f"👤 Username: {username}\n"
        f"📛 Display Name: {display_name}\n"
        f"💰 Reported Amount: {amount} {currency}\n\n"
        "📝 *Submitted Details:*\n"
        f"{description}\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "⚠️ *Important Notice*\n"
        "This post contains a user-submitted allegation "
        "reviewed by the moderation team. It is not independent "
        "proof of wrongdoing. Please verify information carefully "
        "before making any decision.\n\n"
        "If you are the person named in this report, use the bot's "
        "Appeal option to request a review."
    )


# -------------------- PUBLISH EXPOSURE --------------------

async def publish_exposure(context, report):
    """
    Publishes an approved report to the exposure live channel.
    """

    if not config.EXPOSURE_LIVE_CHANNEL_ID:
        logger.error("EXPOSURE_LIVE_CHANNEL_ID is not configured.")
        return False

    try:
        text = build_exposure_text(report)

        message = await context.bot.send_message(
            chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
            text=text,
            parse_mode="Markdown",
            reply_markup=get_exposure_keyboard(report),
            disable_web_page_preview=True
        )

        database.set_exposure_message_id(
            report["id"],
            message.message_id
        )

        return True

    except TelegramError:
        logger.exception(
            "Failed to publish exposure for report %s",
            report.get("id")
        )
        return False

    except Exception:
        logger.exception(
            "Unexpected error while publishing report %s",
            report.get("id")
        )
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
        await context.bot.edit_message_text(
            chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
            message_id=message_id,
            text=build_appeal_cleared_text(report),
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🛡 Official MM",
                        url=config.OFFICIAL_MM_LINK
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🌐 Community",
                        url=config.COMMUNITY_LINK
                    )
                ]
            ]),
            disable_web_page_preview=True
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

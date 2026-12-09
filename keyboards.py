# ==========================================
# EXPOSE MAFIA - KEYBOARDS
# ==========================================

from telegram import InlineKeyboardButton, InlineKeyboardMarkup


# ==========================================
# BUTTON HELPERS
# ==========================================

def button(text, callback=None, url=None, style=None):

    kwargs = {}

    if callback:
        kwargs["callback_data"] = callback

    if url:
        kwargs["url"] = url

    if style:
        kwargs["style"] = style

    return InlineKeyboardButton(text, **kwargs)


def markup(rows):

    return InlineKeyboardMarkup(rows)


# ==========================================
# FORCE JOIN
# ==========================================

def force_join_keyboard():

    import config

    return markup([
        [
            button("📢 Main Channel", url=config.MAIN_CHANNEL_LINK, style="primary")
        ],
        [
            button("🛡 Expose Mafia", url=config.EXPOSE_CHANNEL_LINK, style="danger")
        ],
        [
            button("👥 Main Group", url=config.MAIN_GROUP_LINK, style="success")
        ],
        [
            button(
                "✅ CHECK MEMBERSHIP",
                callback="check_join",
                style="success"
            )
        ]
    ])


get_force_join_keyboard = force_join_keyboard


# ==========================================
# PUBLIC MAIN MENU
# ==========================================

def main_menu_keyboard():

    import config

    return markup([
        [
            button(
                "📝 CREATE REPORT",
                callback="create_report",
                style="success"
            )
        ],
        [
            button(
                "⚖️ APPEAL",
                callback="appeal_menu",
                style="danger"
            )
        ],
        [
            button(
                "🔎 SEARCH USER",
                callback="search_scammer",
                style="primary"
            )
        ],
        [
            button(
                "🤝 OFFICIAL MM",
                url=config.OFFICIAL_MM_LINK,
                style="success"
            ),
            button(
                "👥 ADD GROUP",
                callback="add_to_group",
                style="primary"
            )
        ],
        [
            button(
                "📊 STATISTICS",
                callback="public_statistics",
                style="danger"
            )
        ]
    ])


get_main_menu = main_menu_keyboard


# ==========================================
# BACK / CANCEL
# ==========================================

def back_button(callback="back_to_menu"):

    return [
        button(
            "⬅ BACK",
            callback=callback,
            style="primary"
        )
    ]


def cancel_keyboard():

    return markup([
        [
            button(
                "✖ CANCEL",
                callback="cancel",
                style="danger"
            )
        ]
    ])


def back_cancel_keyboard(back_callback="back_to_menu"):

    return markup([
        [
            button(
                "⬅ BACK",
                callback=back_callback,
                style="primary"
            ),
            button(
                "✖ CANCEL",
                callback="cancel",
                style="danger"
            )
        ]
    ])


# ==========================================
# PUBLIC STATISTICS
# ==========================================

def public_statistics_keyboard():

    return markup([
        [
            button(
                "🔄 REFRESH",
                callback="public_statistics",
                style="success"
            )
        ],
        back_button()
    ])


# ==========================================
# REPORT FORM
# ==========================================

def report_skip_keyboard():

    return markup([
        [
            button(
                "⏭ SKIP",
                callback="skip_report_field",
                style="success"
            )
        ],
        [
            button(
                "✖ CANCEL",
                callback="cancel",
                style="danger"
            )
        ]
    ])


def currency_keyboard():

    currencies = [
        ["INR", "USD"],
        ["USDT", "BTC"],
        ["ETH", "OTHER"]
    ]

    rows = []

    for row in currencies:

        rows.append([
            button(
                currency,
                callback=f"currency_{currency}",
                style="primary"
            )
            for currency in row
        ])

    rows.append([
        button(
            "✖ CANCEL",
            callback="cancel",
            style="danger"
        )
    ])

    return markup(rows)


def report_confirmation_keyboard():

    return markup([
        [
            button(
                "✅ SUBMIT REPORT",
                callback="submit_report",
                style="success"
            )
        ],
        [
            button(
                "✖ CANCEL",
                callback="cancel",
                style="danger"
            )
        ]
    ])


# ==========================================
# APPEAL MENU
# ==========================================

def appeal_list_keyboard(reports):

    rows = []

    for report in reports:

        report_id = report.get("report_id")

        if not report_id:
            continue

        rows.append([
            button(
                f"📄 {report_id}",
                callback=f"appeal_{report_id}",
                style="primary"
            )
        ])

    rows.append(back_button())

    return markup(rows)


def appeal_confirmation_keyboard():

    return markup([
        [
            button(
                "✅ SUBMIT APPEAL",
                callback="submit_appeal",
                style="success"
            )
        ],
        [
            button(
                "✖ CANCEL",
                callback="cancel",
                style="danger"
            )
        ]
    ])


def appeal_review_keyboard(appeal_id):

    return markup([
        [
            button(
                "✅ APPROVE APPEAL",
                callback=f"approve_appeal_{appeal_id}",
                style="success"
            )
        ],
        [
            button(
                "❌ REJECT APPEAL",
                callback=f"reject_appeal_{appeal_id}",
                style="danger"
            )
        ],
        [
            button(
                "📄 VIEW REPORT",
                callback=f"view_appeal_report_{appeal_id}",
                style="primary"
            )
        ]
    ])


# ==========================================
# SEARCH
# ==========================================

def search_keyboard():

    return markup([
        [
            button(
                "⬅ MAIN MENU",
                callback="back_to_menu",
                style="primary"
            )
        ]
    ])


# ==========================================
# ADD GROUP
# ==========================================

def add_to_group_keyboard():
    """Let a user add this bot to any group where they can add bots."""
    import config

    bot_username = getattr(config, "BOT_USERNAME", "sfmafiabot").lstrip("@")
    add_to_group_url = f"https://t.me/{bot_username}?startgroup=true"

    return markup([
        [
            button(
                "🟢 ADD BOT TO YOUR GROUP",
                url=add_to_group_url,
                style="success"
            )
        ],
        [
            button(
                "👥 OPEN OFFICIAL COMMUNITY",
                url=config.MAIN_GROUP_LINK,
                style="primary"
            )
        ],
        back_button()
    ])


# ==========================================
# ADMIN PANEL
# ==========================================

def admin_panel_keyboard(super_admin=True):

    rows = [
        [
            button(
                "📊 DASHBOARD",
                callback="admin_dashboard",
                style="primary"
            )
        ],
        [
            button(
                "📋 REPORT MANAGEMENT",
                callback="report_management",
                style="success"
            )
        ],
        [
            button(
                "⚖️ APPEAL MANAGEMENT",
                callback="appeal_management",
                style="danger"
            )
        ],
        [
            button(
                "📢 BROADCAST",
                callback="broadcast_menu",
                style="success"
            )
        ]
    ]

    if super_admin:

        rows.extend([
            [
                button(
                    "🛡 MODERATOR MANAGEMENT",
                    callback="admin_management",
                    style="primary"
                )
            ],
            [
                button(
                    "🖼 BANNER MANAGEMENT",
                    callback="banner_management",
                    style="danger"
                )
            ],
            [
                button(
                    "👥 GROUP MANAGEMENT",
                    callback="group_management",
                    style="success"
                )
            ],
            [
                button(
                    "💾 BACKUP & RESTORE",
                    callback="backup_menu",
                    style="primary"
                )
            ]
        ])

    rows.append([
        button(
            "✖ CLOSE PANEL",
            callback="close_admin",
            style="danger"
        )
    ])

    return markup(rows)


admin_keyboard = admin_panel_keyboard
get_admin_keyboard = admin_panel_keyboard


# ==========================================
# ADMIN DASHBOARD
# ==========================================

def dashboard_keyboard():

    return markup([
        [
            button(
                "🔄 REFRESH",
                callback="admin_dashboard",
                style="success"
            )
        ],
        [
            button(
                "⬅ ADMIN PANEL",
                callback="admin_panel",
                style="primary"
            )
        ]
    ])


# ==========================================
# REPORT MANAGEMENT
# ==========================================

def report_management_keyboard():

    return markup([
        [
            button(
                "⏳ PENDING REPORTS",
                callback="pending_reports",
                style="primary"
            )
        ],
        [
            button(
                "✅ APPROVED REPORTS",
                callback="approved_reports",
                style="success"
            )
        ],
        [
            button(
                "❌ REJECTED REPORTS",
                callback="rejected_reports",
                style="danger"
            )
        ],
        [
            button(
                "⬅ ADMIN PANEL",
                callback="admin_panel",
                style="primary"
            )
        ]
    ])


def report_review_keyboard(report_id):

    return markup([
        [
            button(
                "✅ APPROVE",
                callback=f"approve_report_{report_id}",
                style="success"
            ),
            button(
                "❌ REJECT",
                callback=f"reject_report_{report_id}",
                style="danger"
            )
        ],
        [
            button(
                "📄 VIEW DETAILS",
                callback=f"view_report_{report_id}",
                style="primary"
            )
        ],
        [
            button(
                "⬅ REPORT LIST",
                callback="pending_reports",
                style="primary"
            )
        ]
    ])


# ==========================================
# ADMIN REPORT NOTIFICATION
# ==========================================

def admin_report_notification_keyboard(report):

    report_id = report["report_id"]
    proof_link = report.get("proof_link")

    rows = [
        [
            button(
                "✅ APPROVE REPORT",
                callback=f"approve_report_{report_id}",
                style="success"
            )
        ],
        [
            button(
                "❌ REJECT REPORT",
                callback=f"reject_report_{report_id}",
                style="danger"
            )
        ],
        [
            button(
                "📄 VIEW FULL DETAILS",
                callback=f"view_report_{report_id}",
                style="primary"
            )
        ],
        [
            button(
                "👤 VIEW REPORTER",
                callback=f"view_reporter_{report_id}",
                style="success"
            )
        ]
    ]

    scammer_chat_id = report.get("scammer_chat_id")
    if scammer_chat_id:
        rows.append([
            button(
                "🔎 VIEW SCAMMER ACCOUNT",
                url=f"tg://openmessage?user_id={scammer_chat_id}",
                style="primary"
            )
        ])

    if proof_link and proof_link.startswith(("https://", "http://")):

        rows.append([
            button(
                "📎 VIEW PROOF",
                url=proof_link,
                style="primary"
            )
        ])

    return markup(rows)


# ==========================================
# APPEAL MANAGEMENT
# ==========================================

def appeal_management_keyboard():

    return markup([
        [
            button(
                "⏳ PENDING APPEALS",
                callback="pending_appeals",
                style="primary"
            )
        ],
        [
            button(
                "⬅ ADMIN PANEL",
                callback="admin_panel",
                style="primary"
            )
        ]
    ])


# ==========================================
# MODERATOR MANAGEMENT
# ==========================================

def admin_management_keyboard():

    return markup([
        [
            button(
                "➕ ADD MODERATOR",
                callback="add_moderator",
                style="success"
            )
        ],
        [
            button(
                "➖ REMOVE MODERATOR",
                callback="remove_moderator",
                style="danger"
            )
        ],
        [
            button(
                "👥 MODERATOR LIST",
                callback="moderator_list",
                style="primary"
            )
        ],
        [
            button(
                "🛡 SUPER ADMIN LIST",
                callback="super_admin_list",
                style="primary"
            )
        ],
        [
            button(
                "⬅ ADMIN PANEL",
                callback="admin_panel",
                style="primary"
            )
        ]
    ])


def remove_moderator_keyboard(moderators):

    rows = []

    for moderator in moderators:

        user_id = moderator.get("user_id")

        if user_id is None:
            continue

        rows.append([
            button(
                f"➖ {user_id}",
                callback=f"select_remove_moderator_{user_id}",
                style="danger"
            )
        ])

    rows.append([
        button(
            "⬅ MODERATOR MANAGEMENT",
            callback="admin_management",
            style="primary"
        )
    ])

    return markup(rows)


# ==========================================
# MODERATOR CONFIRMATION
# ==========================================

def moderator_confirmation_keyboard():

    return markup([
        [
            button(
                "✅ CONFIRM ADD",
                callback="confirm_add_moderator",
                style="success"
            )
        ],
        [
            button(
                "✖ CANCEL",
                callback="cancel_add_moderator",
                style="danger"
            )
        ]
    ])


# ==========================================
# BACKUP & RESTORE
# ==========================================

def backup_keyboard():

    return markup([
        [
            button(
                "💾 CREATE BACKUP",
                callback="create_backup",
                style="success"
            )
        ],
        [
            button(
                "♻️ RESTORE BACKUP",
                callback="restore_backup",
                style="primary"
            )
        ],
        [
            button(
                "⬅ ADMIN PANEL",
                callback="admin_panel",
                style="primary"
            )
        ]
    ])


def backup_restore_confirmation_keyboard():

    return markup([
        [
            button(
                "✅ CONFIRM RESTORE",
                callback="confirm_restore_backup",
                style="success"
            )
        ],
        [
            button(
                "✖ CANCEL",
                callback="cancel_restore_backup",
                style="danger"
            )
        ]
    ])


# ==========================================
# BROADCAST
# ==========================================

def broadcast_keyboard():

    return markup([
        [
            button(
                "📢 START BROADCAST",
                callback="start_broadcast",
                style="success"
            )
        ],
        [
            button(
                "⬅ ADMIN PANEL",
                callback="admin_panel",
                style="primary"
            )
        ]
    ])


def broadcast_confirmation_keyboard():

    return markup([
        [
            button(
                "✅ CONFIRM BROADCAST",
                callback="confirm_broadcast",
                style="success"
            )
        ],
        [
            button(
                "✖ CANCEL",
                callback="cancel_broadcast",
                style="danger"
            )
        ]
    ])


# ==========================================
# BANNER MANAGEMENT
# ==========================================

def banner_management_keyboard():

    return markup([
        [
            button(
                "🖼 SET WELCOME BANNER",
                callback="set_welcome_banner",
                style="primary"
            )
        ],
        [
            button(
                "🖼 SET EXPOSURE BANNER",
                callback="set_exposure_banner",
                style="primary"
            )
        ],
        [
            button(
                "🖼 SET APPEAL CLEARED BANNER",
                callback="set_appeal_banner",
                style="primary"
            )
        ],
        [
            button(
                "🗑 REMOVE WELCOME BANNER",
                callback="remove_welcome_banner",
                style="danger"
            )
        ],
        [
            button(
                "⬅ ADMIN PANEL",
                callback="admin_panel",
                style="primary"
            )
        ]
    ])


# ==========================================
# GROUP MANAGEMENT
# ==========================================

def group_management_keyboard():

    return markup([
        [
            button(
                "➕ ADD GROUP",
                callback="add_group",
                style="success"
            )
        ],
        [
            button(
                "➖ REMOVE GROUP",
                callback="remove_group",
                style="danger"
            )
        ],
        [
            button(
                "👥 GROUP LIST",
                callback="group_list",
                style="primary"
            )
        ],
        [
            button(
                "⬅ ADMIN PANEL",
                callback="admin_panel",
                style="primary"
            )
        ]
    ])


# ==========================================
# CLOSE
# ==========================================

def close_keyboard():

    return markup([
        [
            button(
                "✖ CLOSE",
                callback="close_admin",
                style="danger"
            )
        ]
    ])

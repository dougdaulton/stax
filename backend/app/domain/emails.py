"""Email bodies Stax sends (invites, notifications), ported from the old lib/email.ts.

Pure string builders, so every domain's mail looks the same. Anything a person
typed (a name, a notification body) is HTML-escaped: the old templates pasted
it in raw, which let a name like ``<a href=...>`` put a link in someone's inbox.
"""

from __future__ import annotations

from html import escape

BRAND_BLUE = "#1668e3"


def shell(body: str) -> str:
    """The frame every Stax email shares: logo bar, content, footer."""
    return (
        '<div style="background:#f7f8fa;padding:32px 16px;font-family:-apple-system,'
        "BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;\">"
        '<div style="max-width:480px;margin:0 auto;background:#ffffff;border-radius:12px;'
        'border:1px solid #e5e7eb;overflow:hidden;">'
        '<div style="padding:20px 28px;border-bottom:1px solid #f0f1f3;">'
        f'<span style="font-size:20px;font-weight:700;color:{BRAND_BLUE};'
        'letter-spacing:-0.02em;">Stax</span></div>'
        f'<div style="padding:28px;">{body}</div>'
        '<div style="padding:16px 28px;border-top:1px solid #f0f1f3;">'
        '<p style="margin:0;font-size:12px;color:#9ca3af;">'
        "Stax — household work, assigned, tracked, and paid.</p></div>"
        "</div></div>"
    )


def button(url: str, label: str) -> str:
    return (
        f'<a href="{escape(url, quote=True)}" style="display:inline-block;'
        f"background:{BRAND_BLUE};color:#ffffff;text-decoration:none;font-weight:600;"
        f'font-size:15px;padding:12px 24px;border-radius:8px;">{escape(label)}</a>'
    )


def invite_email(inviter_name: str, url: str, days: int) -> str:
    who = escape(inviter_name)
    return shell(
        f'<h1 style="margin:0 0 12px;font-size:18px;color:#111827;">{who} invited you to Stax</h1>'
        '<p style="margin:0 0 24px;font-size:14px;line-height:1.6;color:#4b5563;">'
        "Stax is where your jobs get assigned, tracked, and paid. Accept the invite to see "
        "what's on your list and how you'll get paid for it.</p>"
        f'<p style="margin:0 0 24px;">{button(url, "Accept your invite")}</p>'
        '<p style="margin:0;font-size:12px;line-height:1.6;color:#9ca3af;">'
        f"This invite expires in {days} days. If you weren't expecting it, you can ignore "
        "this email.</p>"
    )


def notification_email(body: str, link: str) -> str:
    """The default email for a notification: its text and an "Open Stax" button."""
    return shell(
        '<p style="margin:0 0 24px;font-size:14px;line-height:1.6;color:#4b5563;">'
        f"{escape(body)}</p>"
        f'<p style="margin:0;">{button(link, "Open Stax")}</p>'
    )


def first_name(name: str | None) -> str:
    """How an email names the sender: their first name, else "Someone"."""
    parts = (name or "").split()
    return parts[0] if parts else "Someone"

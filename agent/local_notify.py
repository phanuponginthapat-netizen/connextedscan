"""
FaceGate standalone notifications (email + LINE)
------------------------------------------------
The offline twin of the cloud "แจ้งเตือนอัตโนมัติ" page. Staff add recipients
once; the kiosk then emails them (through the school's own mail account) and
pushes LINE messages when something needs attention.

Everything runs in a background thread and never raises into the scan loop: if
the internet is down the message is simply skipped, scanning carries on.
"""

from __future__ import annotations

import smtplib
import threading
import uuid
from email.message import EmailMessage
from email.utils import formataddr

import localdb as db

EVENTS = {
    "absent": "ขาด / ยังไม่มา",
    "late": "มาสาย",
    "failed_streak": "สแกนไม่ผ่านต่อเนื่อง",
    "device_offline": "ตู้สแกนออฟไลน์",
    "daily_summary": "สรุปประจำวัน",
}


def list_recipients(event: str | None = None) -> list[dict]:
    rows = db.query(
        "SELECT id, name, email, line_user_id, events, is_active, created_at"
        " FROM notification_recipients ORDER BY created_at DESC"
    )
    items = []
    for row in rows:
        row["events"] = [e for e in str(row.get("events") or "").split(",") if e]
        items.append(row)
    if event is None:
        return items
    return [r for r in items if r["is_active"] and (not r["events"] or event in r["events"])]


def save_recipient(name: str, email: str, line_user_id: str, events: list[str]) -> dict:
    email = (email or "").strip()
    line_user_id = (line_user_id or "").strip()
    if not email and not line_user_id:
        raise ValueError("ต้องใส่อีเมลหรือ LINE user ID อย่างน้อยหนึ่งช่อง")
    row_id = str(uuid.uuid4())
    db.run(
        "INSERT INTO notification_recipients (id, name, email, line_user_id, events,"
        " is_active, created_at) VALUES (?,?,?,?,?,1,?)",
        (row_id, (name or "").strip() or email or line_user_id, email, line_user_id,
         ",".join(e for e in events if e in EVENTS), db.now_iso()),
    )
    db.add_audit("เพิ่มผู้รับแจ้งเตือน", row_id)
    return {"id": row_id}


def delete_recipient(row_id: str) -> None:
    db.run("DELETE FROM notification_recipients WHERE id = ?", (row_id,))
    db.add_audit("ลบผู้รับแจ้งเตือน", row_id)


def _send_email(settings: dict, to_list: list[str], subject: str, body: str) -> None:
    host = str(settings.get("smtp_host") or "").strip()
    if not host or not to_list:
        return
    sender = str(settings.get("smtp_from") or settings.get("smtp_user") or "").strip()
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr((str(settings.get("school_name") or "FaceGate"), sender))
    message["To"] = ", ".join(to_list)
    message.set_content(body)
    port = int(settings.get("smtp_port") or 587)
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=20)
    else:
        server = smtplib.SMTP(host, port, timeout=20)
    try:
        if port != 465:
            try:
                server.starttls()
            except Exception:  # noqa: BLE001 - some internal servers are plain
                pass
        user = str(settings.get("smtp_user") or "").strip()
        password = str(settings.get("smtp_password") or "")
        if user and password:
            server.login(user, password)
        server.send_message(message)
    finally:
        try:
            server.quit()
        except Exception:  # noqa: BLE001
            pass


def _send_line(settings: dict, user_ids: list[str], text: str) -> None:
    token = str(settings.get("line_channel_token") or "").strip()
    if not token or not user_ids:
        return
    import requests  # local import: keeps the kiosk boot fast

    for user_id in user_ids:
        try:
            requests.post(
                "https://api.line.me/v2/bot/message/push",
                headers={"authorization": f"Bearer {token}",
                         "content-type": "application/json"},
                json={"to": user_id, "messages": [{"type": "text", "text": text[:4900]}]},
                timeout=15,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[notify] line push failed: {exc}")


def send(event: str, subject: str, body: str) -> dict:
    """Send one notification now; returns how many people were reached."""
    settings = db.get_settings()
    if not settings.get(f"notify_{event}", True) and event != "daily_summary":
        return {"email": 0, "line": 0, "skipped": True}
    recipients = list_recipients(event)
    emails = [r["email"] for r in recipients if r.get("email")]
    lines = [r["line_user_id"] for r in recipients if r.get("line_user_id")]
    if settings.get("notify_email_enabled", True):
        try:
            _send_email(settings, emails, subject, body)
        except Exception as exc:  # noqa: BLE001
            print(f"[notify] email failed: {exc}")
            emails = []
    else:
        emails = []
    if settings.get("notify_line_enabled", True):
        _send_line(settings, lines, f"{subject}\n{body}")
    else:
        lines = []
    return {"email": len(emails), "line": len(lines)}


def send_async(event: str, subject: str, body: str) -> None:
    threading.Thread(target=lambda: send(event, subject, body), daemon=True).start()

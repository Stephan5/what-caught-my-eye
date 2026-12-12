#!/usr/bin/env python3
"""Turn emails in a mailbox into Jekyll posts.

  mail_to_posts.py fetch    write a post for each email in INBOX
  mail_to_posts.py archive  once those posts are pushed, move their emails to Posted

Reads IMAP_HOST, IMAP_USER, IMAP_PASSWORD and ALLOWED_SENDERS (comma-separated) from the environment.
"""
import email
import email.policy
import hashlib
import html
import imaplib
import json
import os
import re
import ssl
import sys
from datetime import datetime, timezone
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "mail_to_posts.json"
IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
URL = re.compile(r"<?(https?://[^\s<>]+)>?")
SIGNATURE = re.compile(r"^(?:-- ?|Sent from my .*)$", re.M)


def to_post(msg):
    """Return (post path, post file text, {photo path: bytes}) for one email."""
    try:
        date = parsedate_to_datetime(msg["Date"])
    except (TypeError, ValueError):
        date = datetime.now(timezone.utc)
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    key = hashlib.sha1(str(msg["Message-ID"] or msg).encode()).hexdigest()[:8]
    stem = f"{date:%Y-%m-%d-%H%M%S}-{key}"

    subject = " ".join((msg["Subject"] or "").split())
    # shortcut: only reads the plain-text part, which iPhone and Gmail always send; add an HTML fallback if a client doesn't.
    text = "\n".join(
        p.get_content() for p in msg.walk()
        if p.get_content_type() == "text/plain" and p.get_content_disposition() != "attachment"
    ).replace("\r\n", "\n")
    text = SIGNATURE.split(text, 1)[0]
    link = None
    if m := URL.search(text):
        link = m.group(1).rstrip(".,)")
        text = text.replace(m.group(0), "", 1)
    text = text.strip()

    photos = {}
    for part in msg.walk():
        if part.get_content_maintype() != "image":
            continue
        ext = IMAGE_TYPES.get(part.get_content_type())
        if not ext:
            raise ValueError(f"browsers can't show {part.get_content_type()} photos; send it as a JPEG")
        photos[f"photos/{stem}-{len(photos) + 1}.{ext}"] = part.get_content()

    if not (text or link or photos):
        raise ValueError("it has no text, link or photo")

    parts = []
    if link:
        parts.append(f'<a href="{html.escape(link)}">{html.escape(subject or link)}</a>')
    parts += [f'<img src="/{p}" alt="">' for p in photos]
    if text:
        parts.append(text)
    title = subject or text.split("\n", 1)[0][:60] or ("Photo" if photos else link)
    post = (
        "---\n"
        f"title: {json.dumps(title, ensure_ascii=False)}\n"  # a JSON string is valid YAML
        f"date: {date:%Y-%m-%d %H:%M:%S %z}\n"
        "---\n"
        # raw stops Jekyll treating {{ or {% in what he writes as template code
        "{% raw %}\n" + "\n\n".join(parts) + "\n{% endraw %}\n"
    )
    return f"_posts/{stem}.md", post, photos


def dmarc_pass(msg):
    # The receiving server puts its verdict at the top; any lower down could have been written by the sender.
    results = msg.get_all("Authentication-Results") or []
    return bool(results) and re.search(r"\bdmarc=pass\b", str(results[0])) is not None


def move(imap, uids, folder):
    if uids:
        typ, data = imap.uid("MOVE", ",".join(uids), folder)
        if typ != "OK":
            raise RuntimeError(f"couldn't move emails to {folder}: {data}")


def fetch(imap):
    allowed = {a.strip().lower() for a in os.environ["ALLOWED_SENDERS"].split(",")}
    _, data = imap.uid("SEARCH", None, "ALL")
    done, failed = [], 0
    for uid in (u.decode() for u in data[0].split()):
        _, fetched = imap.uid("FETCH", uid, "(BODY.PEEK[])")
        msg = email.message_from_bytes(fetched[0][1], policy=email.policy.default)
        sender = parseaddr(str(msg["From"]))[1].lower()
        if sender not in allowed or not dmarc_pass(msg):
            print(f"Moved an email from {sender} to Rejected: not an allowed sender, or it failed DMARC")
            move(imap, [uid], "Rejected")
            continue
        try:
            path, post, photos = to_post(msg)
        except Exception as e:  # one bad email mustn't hold up the rest
            print(f"::error::Couldn't post {msg['Subject']!r} ({msg['Date']}): {e}. Moved it to Failed.")
            move(imap, [uid], "Failed")
            failed += 1
            continue
        if not (ROOT / path).exists():  # already posted on a run that failed before archiving
            for photo, data in photos.items():
                (ROOT / photo).parent.mkdir(exist_ok=True)
                (ROOT / photo).write_bytes(data)
            (ROOT / path).parent.mkdir(exist_ok=True)
            (ROOT / path).write_text(post)
            print(f"Wrote {path}")
        done.append(uid)
    STATE.write_text(json.dumps({"done": done, "failed": failed}))


def archive(imap):
    state = json.loads(STATE.read_text())
    move(imap, state["done"], "Posted")
    if state["failed"]:
        sys.exit(f"{state['failed']} email(s) couldn't be posted; they're in the Failed folder")


def main():
    command = {"fetch": fetch, "archive": archive}[sys.argv[1]]
    # imaplib skips certificate checks unless given a context; without one the password could be intercepted
    imap = imaplib.IMAP4_SSL(os.environ["IMAP_HOST"], ssl_context=ssl.create_default_context())
    imap.login(os.environ["IMAP_USER"], os.environ["IMAP_PASSWORD"])
    for folder in ("Posted", "Rejected", "Failed"):
        imap.create(folder)  # answers NO, harmlessly, once it exists
    imap.select("INBOX")
    command(imap)
    imap.logout()


if __name__ == "__main__":
    main()

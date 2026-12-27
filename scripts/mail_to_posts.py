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
import io
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()  # iPhones send HEIC

ROOT = Path(__file__).resolve().parent.parent
STATE = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "mail_to_posts.json"
MAX_SIDE = 2000  # pixels; plenty for a blog, a fraction of a phone photo's size
# GitHub refuses files over 100MB, and a refused push would hold up every post after it
MAX_VIDEO_BYTES = 50_000_000
# A full address, or a bare domain such as example.co.uk/page; not the domain in an email address.
URL = re.compile(r"<?(https?://[^\s<>]+|(?<![@\w.-])(?:[A-Za-z0-9-]+\.)+[a-z]{2,}(?![\w@-])(?:/[^\s<>]*)?)>?")
# "-- ", or a line of dashes or underscores such as his "----------" above his address
SIGNATURE = re.compile(r"^(?:[-\u2013\u2014_]{2,}[ \t]*|Sent from my .*)$", re.M)


def to_post(msg):
    """Return (post path, post file text, {photo, video or poster path: bytes}) for one email."""
    try:
        date = parsedate_to_datetime(msg["Date"])
    except (TypeError, ValueError):
        date = datetime.now(timezone.utc)
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    stem = f"{date:%Y-%m-%d-%H%M%S}-{key(msg)}"

    subject = " ".join((msg["Subject"] or "").split())
    # shortcut: only reads the plain-text part, which iPhone and Gmail always send; add an HTML fallback if a client doesn't.
    text = "\n".join(
        plain(p) for p in msg.walk()
        if p.get_content_type() == "text/plain" and p.get_content_disposition() != "attachment"
    )
    text = SIGNATURE.split(text, 1)[0]
    # his name signed on the last line, which reads oddly on his own blog
    if name := parseaddr(str(msg["From"] or ""))[0].split()[:1]:
        text = re.sub(rf"(?:^|\n)[ \t]*{re.escape(name[0])}[ \t.!,]*$", "", text.rstrip(), flags=re.I)
    link = None
    if m := URL.search(text):
        shown = m.group(1).rstrip(".,)")
        link = shown if "://" in shown else "https://" + shown
        text = text.replace(m.group(0), "", 1)
    # keep his line breaks, which Markdown would otherwise run together
    text = text.strip()
    body = "\n\n".join("<br>\n".join(p.strip().split("\n")) for p in re.split(r"\n\s*\n", text))

    # iPhone Mail's preview card for a link embeds a picture of the page; he didn't send it as a photo
    previews = {
        cid for p in msg.walk() if p.get_content_type() == "text/html"
        for tag in re.findall(r"<img\b[^>]*>", p.get_content()) if "lp-rich-link" in tag
        for cid in re.findall(r'src="cid:([^"]+)"', tag)
    }
    media, n = {}, 0
    for part in msg.walk():
        # anything that isn't text or a video must be a photo, so an attachment is never dropped without anyone knowing
        if part.get_content_maintype() in ("multipart", "text") or (part["Content-ID"] or "").strip("<>") in previews:
            continue
        n += 1
        if part.get_content_maintype() == "video":
            media[f"videos/{stem}-{n}.mp4"] = mp4 = to_mp4(part.get_content())
            media[f"videos/{stem}-{n}.jpg"] = to_poster(mp4)
        else:
            media[f"photos/{stem}-{n}.jpg"] = to_jpeg(part.get_content())

    if not (text or link or media):
        raise ValueError("it has no text, link, photo or video")

    def raw(s):  # stops Jekyll treating {{ or {% in what he writes as template code
        return "{% raw %}\n" + s + "\n{% endraw %}"

    parts = []
    if link:
        a = f'<a href="{html.escape(link)}">{html.escape(subject or shown)}</a>'
        parts.append(raw(f"<h2>{a}</h2>" if subject else a))
    elif subject:
        parts.append(raw(f"<h2>{html.escape(subject)}</h2>"))
    # relative_url adds the site's folder, such as /what-caught-my-eye/ on github.io
    for p in media:
        src = "{{ '/%s' | relative_url }}" % p
        if p.endswith(".mp4"):
            poster = src.replace(".mp4", ".jpg")  # without one, an iPhone shows an empty box until it's played
            parts.append(f'<video src="{src}" poster="{poster}" controls playsinline preload="metadata"></video>')
        elif p.startswith("photos/"):
            parts.append(f'<img src="{src}" alt="">')
    if text:
        parts.append(raw(body))
    kind = next(("Video" if p.endswith(".mp4") else "Photo" for p in media), None)
    title = subject or text.split("\n", 1)[0][:60] or kind or link
    post = (
        "---\n"
        f"title: {json.dumps(title, ensure_ascii=False)}\n"  # a JSON string is valid YAML
        f"date: {date:%Y-%m-%d %H:%M:%S %z}\n"
        "---\n"
        + "\n\n".join(parts) + "\n"
    )
    return f"_posts/{stem}.md", post, media


def key(msg):
    """A short id for an email that stays the same each time it's read."""
    return hashlib.sha1(str(msg["Message-ID"] or msg).encode()).hexdigest()[:8]


def is_delete(msg):
    return (msg["Subject"] or "").strip().lower() == "delete"


def delete_latest(msg, root=ROOT):
    """Delete the newest post and its photos and videos; return its path, or None if this email already did."""
    log = root / "_deleted.txt"  # the delete emails acted on, so a run retried before archiving can't delete a second post
    done = log.read_text() if log.exists() else ""
    if any(line.split()[0] == key(msg) for line in done.splitlines()):
        return None
    posts = sorted((root / "_posts").glob("*.md"))  # named by date, so the last is the newest
    if not posts:
        raise ValueError("there's no post to delete")
    post = posts[-1]
    for f in [post, *(root / "photos").glob(post.stem + "-*"), *(root / "videos").glob(post.stem + "-*")]:
        f.unlink()
    path = str(post.relative_to(root))
    log.write_text(done + f"{key(msg)} {path}\n")
    return path


def plain(part):
    """The text of a text/plain part, with lines a mail app split for width joined back up."""
    text = part.get_content().replace("\r\n", "\n")
    if part.get_param("format", "").lower() == "flowed":
        # RFC 3676: a leading space is padding; a trailing space means the line carries on, except in "-- "
        text = re.sub(r"(?m)^ ", "", text)
        text = re.sub(r"(?m)(?<!^--) \n", "" if part.get_param("delsp", "").lower() == "yes" else " ", text)
    # iPhone Mail writes a link's preview card as the link, U+FFFC, then the page's title and its site on their own lines
    text = re.sub(r"(https?://(?:www\.)?([^/\s\ufffc]+)[^\s\ufffc]*)\ufffc(?:\n[^\n]*)?\n\2(?=\n|$)", r"\1", text)
    return text.replace("\ufffc", "")  # left in, it ends up inside the link


def to_jpeg(data):
    """Re-encode a photo as a JPEG a browser can show, upright, at most MAX_SIDE, without its metadata.

    Dropping the metadata matters: a phone records where each photo was taken.
    """
    try:
        with Image.open(io.BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
    except Exception as e:
        raise ValueError(f"an attachment isn't a photo that can be read ({e})") from e
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def to_mp4(data):
    """Copy a video into an MP4 as it is, HDR and all, without its metadata.

    As with photos, the metadata includes where it was filmed. The video isn't re-encoded: an iPhone's HEVC or H.264
    plays in Safari, Edge, Chrome (except on Linux) and recent Firefox.
    """
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp, "in"), Path(tmp, "out.mp4")  # files, not pipes: a phone's video has its index at the end
        src.write_bytes(data)
        # only the first video and audio track: an iPhone's other tracks are metadata, location included
        run = subprocess.run([
            get_ffmpeg_exe(), "-v", "error", "-i", src,
            "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
            "-c", "copy", "-movflags", "+faststart", out,
        ], capture_output=True, text=True, timeout=600)
        if run.returncode:
            raise ValueError(f"an attachment isn't a video that can be read ({run.stderr.strip()[-300:]})")
        if out.stat().st_size > MAX_VIDEO_BYTES:
            raise ValueError(f"a video is too big to post ({out.stat().st_size // 1_000_000}MB)")
        return out.read_bytes()


def to_poster(mp4):
    """The first frame of a video as a JPEG, to show until it's played."""
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp, "in.mp4"), Path(tmp, "out.png")
        src.write_bytes(mp4)
        info = subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-i", src], capture_output=True, text=True, timeout=60).stderr
        # a JPEG isn't HDR, so an HDR frame's colours have to be converted or they come out washed out
        hdr = re.search(r"Video: .*(?:arib-std-b67|smpte2084)", info)
        convert = ["-vf", "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=clip,"
                          "zscale=t=bt709:m=bt709:r=tv,format=yuv420p"] if hdr else []
        run = subprocess.run([
            get_ffmpeg_exe(), "-v", "error", "-i", src, "-map", "0:v:0", *convert, "-frames:v", "1", "-update", "1", out,
        ], capture_output=True, text=True, timeout=600)
        if run.returncode or not out.exists():
            raise ValueError(f"a video's first frame can't be read ({run.stderr.strip()[-300:]})")
        return to_jpeg(out.read_bytes())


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
            why = "isn't in ALLOWED_SENDERS" if sender not in allowed else "failed DMARC, so may not really be from them"
            print(f"Moved an email from {sender} to Rejected: the sender {why}")
            move(imap, [uid], "Rejected")
            continue
        try:
            if is_delete(msg):
                gone = delete_latest(msg)
                print(f"Deleted {gone}" if gone else "Already deleted the post for this email")
                done.append(uid)
                continue
            path, post, media = to_post(msg)
        except Exception as e:  # one bad email mustn't hold up the rest
            print(f"::error::Couldn't act on {msg['Subject']!r} ({msg['Date']}): {e}. Moved it to Failed.")
            move(imap, [uid], "Failed")
            failed += 1
            continue
        if not (ROOT / path).exists():  # already posted on a run that failed before archiving
            for file, data in media.items():
                (ROOT / file).parent.mkdir(exist_ok=True)
                (ROOT / file).write_bytes(data)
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

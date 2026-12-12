import sys
import unittest
from email.message import EmailMessage
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from mail_to_posts import dmarc_pass, to_post  # noqa: E402


def mail(body="", subject="", photos=(), auth="mx.google.com; dkim=pass; dmarc=pass header.from=icloud.com"):
    msg = EmailMessage()
    msg["Authentication-Results"] = auth
    msg["From"] = "Dad <dad@icloud.com>"
    msg["Subject"] = subject
    msg["Date"] = "Sat, 12 Dec 2026 09:14:05 +0000"
    msg["Message-ID"] = "<abc@icloud.com>"
    msg.set_content(body)
    for ctype in photos:
        maintype, subtype = ctype.split("/")
        msg.add_attachment(b"\xff\xd8fake", maintype=maintype, subtype=subtype, filename="IMG_0001", disposition="inline")
    return msg


class ToPost(unittest.TestCase):
    def test_link_from_safari(self):
        path, post, photos = to_post(mail("Worth a read.\n\n<https://example.com/a?b=1&c=2>\n\nSent from my iPhone", "Some Article"))
        self.assertEqual(path, "_posts/2026-12-12-091405-" + path[-11:-3] + ".md")
        self.assertIn('title: "Some Article"', post)
        self.assertIn('<a href="https://example.com/a?b=1&amp;c=2">Some Article</a>', post)
        self.assertIn("Worth a read.", post)
        self.assertNotIn("iPhone", post)
        self.assertNotIn("<https", post)
        self.assertEqual(photos, {})

    def test_photo_without_subject(self):
        path, post, photos = to_post(mail("The garden this morning", photos=["image/jpeg", "image/png"]))
        stem = path[len("_posts/"):-3]
        self.assertEqual(list(photos), [f"photos/{stem}-1.jpg", f"photos/{stem}-2.png"])
        self.assertIn(f'<img src="/photos/{stem}-1.jpg" alt="">', post)
        self.assertIn('title: "The garden this morning"', post)

    def test_template_code_is_left_alone(self):
        _, post, _ = to_post(mail('He said "{{ hello }}"', 'Quote "this"'))
        self.assertIn('title: "Quote \\"this\\""', post)
        self.assertIn("{% raw %}\nHe said", post)

    def test_heic_is_refused(self):
        with self.assertRaisesRegex(ValueError, "image/heic"):
            to_post(mail("hi", photos=["image/heic"]))

    def test_empty_is_refused(self):
        with self.assertRaisesRegex(ValueError, "no text"):
            to_post(mail("\nSent from my iPhone"))

    def test_same_email_gives_same_path(self):
        self.assertEqual(to_post(mail("a"))[0], to_post(mail("a"))[0])


class Dmarc(unittest.TestCase):
    def test_pass(self):
        self.assertTrue(dmarc_pass(mail()))

    def test_fail(self):
        self.assertFalse(dmarc_pass(mail(auth="mx.google.com; dmarc=fail header.from=icloud.com")))

    def test_forged_header_lower_down_is_ignored(self):
        msg = mail(auth="mx.google.com; dmarc=fail header.from=icloud.com")
        msg["Authentication-Results"] = "evil; dmarc=pass"  # appended, so below the real one
        self.assertFalse(dmarc_pass(msg))

    def test_missing(self):
        msg = mail()
        del msg["Authentication-Results"]
        self.assertFalse(dmarc_pass(msg))


if __name__ == "__main__":
    unittest.main()

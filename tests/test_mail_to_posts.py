import io
import subprocess
import sys
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image
from pillow_heif import register_heif_opener

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from mail_to_posts import delete_latest, dmarc_pass, is_delete, to_post  # noqa: E402

register_heif_opener()


def photo(fmt="JPEG", size=(40, 30), orientation=1):
    """An image as a phone would send it: with its camera, place and rotation in the metadata."""
    exif = Image.Exif()
    exif[0x010F] = "Apple"  # Make
    exif[0x0112] = orientation
    exif[0x8825] = {1: "N", 2: (51.0, 30.0, 0.0)}  # GPSInfo: latitude
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, fmt, exif=exif.tobytes())
    return out.getvalue()


def video(size="1920x1080"):
    """A phone-style video: filmed sideways with a rotation flag, and tagged with where it was filmed."""
    with tempfile.TemporaryDirectory() as tmp:
        flat, turned = Path(tmp, "a.mov"), Path(tmp, "b.mov")
        ffmpeg = [get_ffmpeg_exe(), "-v", "error"]
        subprocess.run(ffmpeg + ["-f", "lavfi", "-i", f"testsrc=size={size}:duration=1", "-f", "lavfi", "-i", "sine=duration=1",
                                 "-metadata", "location=+51.5000-000.1000/", "-c:v", "libx264", "-c:a", "aac", flat], check=True)
        subprocess.run(ffmpeg + ["-display_rotation", "90", "-i", flat, "-c", "copy", turned], check=True)
        return turned.read_bytes()


def hdr_video(colour):
    """A clip of one colour as an iPhone films it by default: HDR (HLG), 10-bit HEVC."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp, "hdr.mov")
        subprocess.run([
            get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", f"color=c={colour}:size=320x240:duration=1", "-vf",
            "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv,zscale=t=linear:npl=100,format=gbrpf32le,"
            "zscale=p=bt2020:t=arib-std-b67:m=bt2020nc:r=tv:npl=100,format=yuv420p10le",
            "-c:v", "libx265", "-x265-params", "log-level=error", "-tag:v", "hvc1", out,
        ], check=True)
        return out.read_bytes()


def probe(data):
    """What ffmpeg says about a video."""
    with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
        f.write(data)
        f.flush()
        return subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-i", f.name], capture_output=True, text=True).stderr


def mail(body="", subject="", photos=(), auth="mx.google.com; dkim=pass; dmarc=pass header.from=icloud.com"):
    msg = EmailMessage()
    msg["Authentication-Results"] = auth
    msg["From"] = "Dad <dad@icloud.com>"
    msg["Subject"] = subject
    msg["Date"] = "Sat, 12 Dec 2026 09:14:05 +0000"
    msg["Message-ID"] = "<abc@icloud.com>"
    msg.set_content(body)
    for ctype, data in photos:
        maintype, subtype = ctype.split("/")
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename="IMG_0001", disposition="inline")
    return msg


class ToPost(unittest.TestCase):
    def test_link_from_safari(self):
        path, post, photos = to_post(mail("Worth a read.\n\n<https://example.com/a?b=1&c=2>\n\nSent from my iPhone", "Some Article"))
        self.assertEqual(path, "_posts/2026-12-12-091405-" + path[-11:-3] + ".md")
        self.assertIn('title: "Some Article"', post)
        self.assertIn('<h2><a href="https://example.com/a?b=1&amp;c=2">Some Article</a></h2>', post)
        self.assertIn("Worth a read.", post)
        self.assertNotIn("iPhone", post)
        self.assertNotIn("<https", post)
        self.assertEqual(photos, {})

    def test_photo_without_subject(self):
        path, post, photos = to_post(mail("The garden this morning", photos=[("image/jpeg", photo()), ("image/png", photo("PNG"))]))
        stem = path[len("_posts/"):-3]
        self.assertEqual(list(photos), [f"photos/{stem}-1.jpg", f"photos/{stem}-2.jpg"])
        self.assertIn(f"<img src=\"{{{{ '/photos/{stem}-1.jpg' | relative_url }}}}\" alt=\"\">", post)
        self.assertIn('title: "The garden this morning"', post)

    def test_bare_domain_is_a_link(self):
        for body, link, shown in [
            ("Hello world!\nexample.co.uk", "https://example.co.uk", "example.co.uk"),
            ("See example.com/a-page.", "https://example.com/a-page", "example.com/a-page"),
        ]:
            with self.subTest(body):
                _, post, _ = to_post(mail(body))
                self.assertIn(f'<a href="{link}">{shown}</a>', post)

    def test_link_preview_placeholder_is_dropped(self):
        # iPhone Mail puts U+FFFC in the plain text where it shows a link preview
        _, post, _ = to_post(mail("https://example.com/page\ufffc\nNice \ufffc one", "Hello"))
        self.assertIn('<a href="https://example.com/page">Hello</a>', post)
        self.assertIn("Nice  one", post)
        self.assertNotIn("\ufffc", post)

    def test_link_preview_card_is_dropped(self):
        # as iPhone Mail sends a pasted link: the card's title and site follow it in the text, and its picture is in the HTML
        msg = mail("A test post.\n\nhttps://github.com/Stephan5/what-caught-my-eye\ufffc\nStephan5/what-caught-my-eye\ngithub.com", "Hello")
        msg.add_alternative('<div class="apple-rich-link"><a class="lp-rich-link" href="https://github.com/Stephan5/what-caught-my-eye">'
                            '<img class="lp-rich-link-mediaImage" alt="what-caught-my-eye.png" src="cid:CARD-1"></a></div>', subtype="html")
        msg.get_payload()[1].add_related(photo("PNG"), maintype="image", subtype="png", cid="<CARD-1>")
        _, post, media = to_post(msg)
        self.assertIn('<a href="https://github.com/Stephan5/what-caught-my-eye">Hello</a>', post)
        self.assertNotIn("Stephan5/what-caught-my-eye\n", post)
        self.assertNotIn("github.com\n{% endraw", post)
        self.assertEqual(media, {})

    def test_link_preview_card_with_www_is_dropped(self):
        _, post, _ = to_post(mail("https://www.bbc.co.uk/news/x\ufffc\nA headline\nbbc.co.uk\n\nGood read"))
        self.assertNotIn("A headline", post)
        self.assertIn("Good read", post)

    def test_photo_shown_in_the_html_is_kept(self):
        msg = mail("Look")
        msg.add_alternative('<p>Look</p><img src="cid:PHOTO-1">', subtype="html")
        msg.get_payload()[1].add_related(photo(), maintype="image", subtype="jpeg", cid="<PHOTO-1>")
        _, _, media = to_post(msg)
        self.assertEqual(len(media), 1)

    def test_email_address_is_not_a_link(self):
        _, post, _ = to_post(mail("Write to dad@example.com about it"))
        self.assertNotIn("<a ", post)
        self.assertIn("dad@example.com", post)

    def test_line_breaks_are_kept(self):
        _, post, _ = to_post(mail("Line one\nLine two\n\nNew paragraph"))
        self.assertIn("Line one<br>\nLine two\n\nNew paragraph", post)
        self.assertIn('title: "Line one"', post)

    def test_signature_under_a_line_of_dashes_is_dropped(self):
        for line in ("----------------------------------", "\u2014\u2014\u2014\u2014-", "________"):
            msg = mail(f"The town pump\n\nKen\n\n{line}\nKen Blakeslee\nTel: +44 1234 567890")
            msg.replace_header("From", "Ken Blakeslee <ken@example.com>")
            _, post, _ = to_post(msg)
            self.assertIn("The town pump\n{% endraw %}", post)
            self.assertNotIn("Tel:", post)

    def test_signed_name_on_the_last_line_is_dropped(self):
        for body in ("The town pump\n\nKen", "The town pump\nken.\n"):
            msg = mail(body)
            msg.replace_header("From", "Ken Blakeslee <ken@example.com>")
            _, post, _ = to_post(msg)
            self.assertIn("The town pump\n{% endraw %}", post)
        msg = mail("Met Ken\nToday I saw Ken")
        msg.replace_header("From", "Ken Blakeslee <ken@example.com>")
        self.assertIn("Today I saw Ken", to_post(msg)[1])

    def test_flowed_lines_are_joined(self):
        msg = mail("A long sentence that the \nmail app split.\nA real break.\n-- \nsig")
        msg.get_body().set_param("format", "flowed")
        _, post, _ = to_post(msg)
        self.assertIn("A long sentence that the mail app split.<br>\nA real break.\n", post)
        self.assertNotIn("sig", post)

    def test_subject_is_a_heading_without_a_link(self):
        _, post, _ = to_post(mail("Hello", "My First Post"))
        self.assertIn("<h2>My First Post</h2>", post)

    def test_template_code_is_left_alone(self):
        _, post, _ = to_post(mail('He said "{{ hello }}"', 'Quote "this"'))
        self.assertIn('title: "Quote \\"this\\""', post)
        self.assertIn("{% raw %}\nHe said", post)

    def test_photos_become_upright_jpegs_without_location(self):
        for ctype, data in [("image/jpeg", photo(orientation=6)), ("image/heic", photo("HEIF", orientation=6))]:
            with self.subTest(ctype):
                self.assertTrue(Image.open(io.BytesIO(data)).getexif())
                _, _, photos = to_post(mail("hi", photos=[(ctype, data)]))
                out = Image.open(io.BytesIO(next(iter(photos.values()))))
                self.assertEqual(out.format, "JPEG")
                self.assertEqual(out.size, (30, 40))  # turned the right way up
                self.assertEqual(dict(out.getexif()), {})

    def test_video_is_kept_as_it_is_without_location(self):
        source = video()
        self.assertIn("location", probe(source))
        path, post, media = to_post(mail(photos=[("video/quicktime", source)]))
        stem = path[len("_posts/"):-3]
        self.assertEqual(list(media), [f"videos/{stem}-1.mp4", f"videos/{stem}-1.jpg"])
        self.assertIn(f"<video src=\"{{{{ '/videos/{stem}-1.mp4' | relative_url }}}}\" poster=\"{{{{ '/videos/{stem}-1.jpg' | relative_url }}}}\""
                      " controls playsinline preload=\"metadata\"></video>", post)
        self.assertNotIn("<img", post)
        self.assertIn('title: "Video"', post)
        info = probe(media[f"videos/{stem}-1.mp4"])
        self.assertIn("Video: h264", info)
        self.assertIn("Audio: aac", info)
        self.assertIn(" 1920x1080", info)
        self.assertIn("rotation of 90", info)  # browsers turn it the right way up as they play it
        self.assertNotIn("location", info)

    def test_hdr_video_stays_hdr(self):
        _, _, media = to_post(mail(photos=[("video/quicktime", hdr_video("0xC04020"))]))
        info = probe(next(iter(media.values())))
        self.assertIn("Video: hevc (Main 10) (hvc1", info)  # Safari only plays HEVC tagged hvc1
        self.assertIn("bt2020nc/bt2020/arib-std-b67", info)

    def test_video_poster_is_upright(self):
        _, _, media = to_post(mail(photos=[("video/quicktime", video())]))
        poster = Image.open(io.BytesIO(list(media.values())[1]))
        self.assertEqual(poster.format, "JPEG")
        self.assertEqual(poster.size, (1080, 1920))
        self.assertEqual(dict(poster.getexif()), {})

    def test_hdr_video_poster_has_the_right_colours(self):
        _, _, media = to_post(mail(photos=[("video/quicktime", hdr_video("0xC04020"))]))
        pixel = Image.open(io.BytesIO(list(media.values())[1])).getpixel((160, 120))
        for got, want in zip(pixel, (0xC0, 0x40, 0x20)):
            self.assertAlmostEqual(got, want, delta=12)

    def test_photos_and_videos_keep_their_order(self):
        _, _, media = to_post(mail("hi", photos=[("image/jpeg", photo()), ("video/mp4", video("320x240")), ("image/jpeg", photo())]))
        self.assertEqual([p.split("-")[-1] for p in media], ["1.jpg", "2.mp4", "2.jpg", "3.jpg"])

    def test_attachment_that_isnt_a_video_is_refused(self):
        with self.assertRaisesRegex(ValueError, "isn't a video"):
            to_post(mail("hi", photos=[("video/quicktime", b"not a video")]))

    def test_big_photos_are_shrunk(self):
        _, _, photos = to_post(mail("hi", photos=[("image/jpeg", photo(size=(4032, 3024)))]))
        self.assertEqual(Image.open(io.BytesIO(next(iter(photos.values())))).size, (2000, 1500))

    def test_attachment_that_isnt_a_photo_is_refused(self):
        with self.assertRaisesRegex(ValueError, "isn't a photo"):
            to_post(mail("hi", photos=[("application/pdf", b"%PDF-1.4 nope")]))

    def test_empty_is_refused(self):
        with self.assertRaisesRegex(ValueError, "no text"):
            to_post(mail("\nSent from my iPhone"))

    def test_same_email_gives_same_path(self):
        self.assertEqual(to_post(mail("a"))[0], to_post(mail("a"))[0])


class Delete(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for stem in ("2026-12-12-090000-aaaaaaaa", "2026-12-13-090000-bbbbbbbb"):
            for f in (f"_posts/{stem}.md", f"photos/{stem}-1.jpg", f"videos/{stem}-2.mp4", f"videos/{stem}-2.jpg"):
                (self.root / f).parent.mkdir(exist_ok=True)
                (self.root / f).write_text("x")

    def files(self):
        return sorted(str(f.relative_to(self.root)) for f in self.root.rglob("*") if f.is_file() and f.name != "_deleted.txt")

    def test_subject_delete_in_any_case(self):
        for subject in ("Delete", "delete", " DELETE "):
            self.assertTrue(is_delete(mail(subject=subject)))
        for subject in ("", "Deleted", "Delete this", "Postbox"):
            self.assertFalse(is_delete(mail(subject=subject)))

    def test_deletes_the_latest_post_and_its_media(self):
        self.assertEqual(delete_latest(mail(subject="Delete"), self.root), "_posts/2026-12-13-090000-bbbbbbbb.md")
        self.assertEqual(self.files(), ["_posts/2026-12-12-090000-aaaaaaaa.md", "photos/2026-12-12-090000-aaaaaaaa-1.jpg",
                                        "videos/2026-12-12-090000-aaaaaaaa-2.jpg", "videos/2026-12-12-090000-aaaaaaaa-2.mp4"])

    def test_same_email_twice_deletes_only_one_post(self):
        # a run that pushed the deletion but failed before archiving the email sees it again
        delete_latest(mail(subject="Delete"), self.root)
        self.assertIsNone(delete_latest(mail(subject="Delete"), self.root))
        self.assertIn("_posts/2026-12-12-090000-aaaaaaaa.md", self.files())

    def test_another_delete_email_deletes_the_next(self):
        delete_latest(mail(subject="Delete"), self.root)
        msg = mail(subject="Delete")
        msg.replace_header("Message-ID", "<other@icloud.com>")
        self.assertEqual(delete_latest(msg, self.root), "_posts/2026-12-12-090000-aaaaaaaa.md")

    def test_nothing_to_delete(self):
        empty = self.root / "empty"
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, "no post to delete"):
            delete_latest(mail(subject="Delete"), empty)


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

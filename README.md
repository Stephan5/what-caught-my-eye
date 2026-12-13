# Blog

Email a photo, a video, a link or a few words to the blog's address and it appears on the site, and in its RSS feed, usually within 5–15 minutes.

https://github.com/user-attachments/assets/33d293f0-c22d-4396-938f-bf50c499871a

## Posting

Send an email to the blog's address. From an iPhone: **Share → Mail** from Photos or Safari, type a comment, send.

- **Subject**: optional. For a link, it's the link's text (Safari fills in the page title).
- **Body**: the comment. The first web address in it becomes the link. "Sent from my iPhone" and anything after it is dropped.
- **Photos**: attach any number, at any size, HEIC included. Each is saved as a JPEG at most 2000px across, turned the right way up, with its metadata removed. That metadata includes where the photo was taken, so it never ends up on the site.
- **Videos**: attach them the same way. Each is saved as an MP4 as filmed, HDR included, with its metadata (and so where it was filmed) removed. It plays in Safari, Edge, Chrome (except on Linux) and recent Firefox. A video over 50MB goes to **Failed**. Mail on an iPhone sends a big video as a Mail Drop link rather than an attachment, which won't post as a video, so keep videos short.

Only emails from the addresses in `ALLOWED_SENDERS` that pass DMARC (that is, really came from that address) are posted. Anything else goes to the mailbox's **Rejected** folder. An email that can't be posted, such as one with an attachment that isn't a photo, goes to **Failed** and the run fails, so GitHub emails the repo's owner. Posted emails go to **Posted**.

To fix or delete a post, edit or delete its file in `_posts/` on GitHub. The site republishes on its own.

## Setting it up

1. **A mailbox for posts.** Create a new Gmail account just for this. Turn on 2-Step Verification, then create an app password at <https://myaccount.google.com/apppasswords>.
2. **Settings → Secrets and variables → Actions**:
   - Variables: `IMAP_HOST` = `imap.gmail.com`, `IMAP_USER` = the Gmail address, `ALLOWED_SENDERS` = the address(es) posts come from, separated by commas.
   - Secret: `IMAP_PASSWORD` = the app password, without spaces.
3. **Settings → Pages → Source: GitHub Actions.**
4. Edit `title` and `description` in `_config.yml`. The site's address comes from the Pages settings, so it follows the custom domain once one is set.
5. **Actions → Publish → Run workflow**, then send a test email and run it again (or wait 5 minutes).
6. **The domain**, once it works on `<user>.github.io/<repo>`: put the domain in **Settings → Pages → Custom domain**, then follow GitHub's [DNS instructions](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site) and tick **Enforce HTTPS**. Also [verify the domain](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages) so nobody else can claim it. Don't touch the domain's MX records; its email is unaffected.

## Things to know

- **GitHub turns off the 5-minute check after 60 days without a commit.** It emails a warning first. If posting stops after a quiet spell, re-enable the workflow under **Actions**.
- The repo has to be public for GitHub Pages and the Actions minutes to be free. Everything in it is on the public site anyway.
- Only Gmail's way of reporting DMARC has been checked. Another provider may need `dmarc_pass` in `scripts/mail_to_posts.py` adjusting.

## Tests

```shell
python3 -m unittest discover tests
```

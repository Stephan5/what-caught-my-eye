# Blog

Email a photo, a video, a link or a few words to the blog's address and it appears on the site, and in its RSS feed, usually within a few minutes.

https://github.com/user-attachments/assets/33d293f0-c22d-4396-938f-bf50c499871a

## Posting

Send an email to the blog's address. From an iPhone: **Share → Mail** from Photos or Safari, type a comment, send.

- **Subject**: optional. For a link, it's the link's text (Safari fills in the page title).
- **Body**: the comment. The first web address in it becomes the link. "Sent from my iPhone" and anything after it is dropped.
- **Photos**: attach any number, at any size, HEIC included. Each is saved as a JPEG at most 2000px across, turned the right way up, with its metadata removed. That metadata includes where the photo was taken, so it never ends up on the site.
- **Videos**: attach them the same way. Each is saved as an MP4 as filmed, HDR included, with its metadata (and so where it was filmed) removed. Its first frame is saved too, to show until it's played. The video plays in Safari, Edge, Chrome (except on Linux) and recent Firefox. A video over 50MB goes to **Failed**. Mail on an iPhone sends a big video as a Mail Drop link rather than an attachment, which won't post as a video, so keep videos short.

Only emails from the addresses in `ALLOWED_SENDERS` that pass DMARC (that is, really came from that address) are posted. Anything else goes to the mailbox's **Rejected** folder. An email that can't be posted, such as one with an attachment that isn't a photo, goes to **Failed** and the run fails, so GitHub emails the repo's owner. Posted emails go to **Posted**.

To delete the newest post, email the blog with the subject **Delete** (any case). Its photos and videos go with it. To fix or delete an older post, edit or delete its file in `_posts/` on GitHub (and its files in `photos/` and `videos/`). The site republishes on its own.

## Setting it up

1. **A mailbox for posts.** Create a new Gmail account just for this. Turn on 2-Step Verification, then create an app password at <https://myaccount.google.com/apppasswords>. Then, in Gmail on a computer, make a filter from the address(es) posts come from (**Show search options → From → Create filter**) and tick **Never send it to Spam**: a new account sends a sender's first emails to Spam, where nothing reads them.
2. **Settings → Secrets and variables → Actions**:
   - Variables: `IMAP_HOST` = `imap.gmail.com`, `IMAP_USER` = the Gmail address, `ALLOWED_SENDERS` = the address(es) posts come from, separated by commas.
   - Secret: `IMAP_PASSWORD` = the app password, without spaces.
3. **Settings → Pages → Source: GitHub Actions.**
4. Edit `title` and `description` in `_config.yml`. The site's address comes from the Pages settings, so it follows the custom domain once one is set.
5. **Something to start Publish when mail arrives.** GitHub's own schedule has never fired in this repo, so a script on the Gmail account does it instead:
   1. At <https://github.com/settings/personal-access-tokens/new>, make a fine-grained token: **Only select repositories** → this repo, **Permissions → Actions: Read and write**, and the longest expiry offered.
   2. Signed in as the blog's Gmail account, open <https://script.google.com> → **New project**, and replace its code with `scripts/start_publish.gs`.
   3. **Project Settings → Script Properties → Add script property**: `GITHUB_TOKEN` = the token.
   4. Back in **Editor**, choose `setUp` and press **Run**. Allow it access when asked; Google warns that the app isn't verified, so choose **Advanced → Go to (project name)**.
   5. Send a test email. Within about a minute a run appears under **Actions → Publish**.
6. **Actions → Publish → Run workflow** whenever you want to publish without waiting.
7. **The domain**, once it works on `<user>.github.io/<repo>`: put the domain in **Settings → Pages → Custom domain**, then follow GitHub's [DNS instructions](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site) and tick **Enforce HTTPS**. Also [verify the domain](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages) so nobody else can claim it. Don't touch the domain's MX records; its email is unaffected.

## Things to know

- **The token expires.** GitHub emails a reminder first. Make a new one the same way and replace `GITHUB_TOKEN` in the script's properties. Until then, nothing posts, and Google emails the blog's Gmail account about the script failing.
- The repo has to be public for GitHub Pages and the Actions minutes to be free. Everything in it is on the public site anyway.
- Only Gmail's way of reporting DMARC has been checked. Another provider may need `dmarc_pass` in `scripts/mail_to_posts.py` adjusting.

## Tests

```shell
python3 -m unittest discover tests
```

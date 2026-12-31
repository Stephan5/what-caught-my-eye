---
layout: default
title: Subscribe
permalink: /subscribe/
---
{% assign feed = '/feed.xml' | absolute_url %}{% assign encoded = feed | url_encode %}
# Subscribe

When something catches my eye, it can turn up in your feed reader. You may need to sign in first.

<ul class="readers">
<li><a class="primary" href="feed:{{ feed }}">Your device’s default reader</a></li>
<li><a href="https://feedly.com/i/subscription/feed/{{ encoded }}">Feedly</a></li>
<li><a href="https://www.inoreader.com/?add_feed={{ encoded }}">Inoreader</a></li>
<li><a href="https://www.newsblur.com/?url={{ encoded }}">NewsBlur</a></li>
<li><a href="https://feedbin.com/?subscribe={{ encoded }}">Feedbin</a></li>
</ul>

If yours isn't here, or the button doesn't work, paste this address into it:

[{{ feed }}]({{ feed }})
{: .address}

**New to feed readers?** They collect new posts from the sites you like in one place, with no algorithm deciding what you see. Inoreader has a free version to start with.

---
layout: default
title: Subscribe
permalink: /subscribe/
---
{% assign feed = '/feed.xml' | absolute_url %}{% assign encoded = feed | url_encode %}
# Subscribe

New posts can come to you in a feed reader. Pick yours:

<ul class="readers">
<li><a href="https://feedly.com/i/subscription/feed/{{ encoded }}">Feedly</a></li>
<li><a href="https://www.inoreader.com/?add_feed={{ encoded }}">Inoreader</a></li>
<li><a href="https://www.newsblur.com/?url={{ encoded }}">NewsBlur</a></li>
<li><a href="https://feedbin.com/?subscribe={{ encoded }}">Feedbin</a></li>
<li><a href="feed:{{ feed }}">Reader app on this device</a></li>
</ul>

The last one needs an app that opens feed links, such as NetNewsWire. For any other reader, paste in this address:

[{{ feed }}]({{ feed }})
{: .address}

"""Local source checks for agent-selected reference images. No network access."""
from urllib.parse import urlsplit, unquote
import re

BLOCKED = """wikimedia.org wikimedia.com wikimediafoundation.org wikipedia.org wikidata.org
wikimediacommons.org pexels.com pixels.com pixabay.com pixabay.org unsplash.com unsplash.it
picsum.photos freepik.com freepik.es freepik.net freeimages.com vecteezy.com shutterstock.com
istockphoto.com gettyimages.com gettyimages.co.uk gettyimages.fr stock.adobe.com ftcdn.net
dreamstime.com depositphotos.com 123rf.com alamy.com stocksy.com stocksnap.io
pxhere.com pxfuel.com publicdomainpictures.net rawpixel.com pngtree.com""".split()

RULE = ("Visual references: use user originals first. Never search Wikimedia, Wikipedia, Pexels, "
        "Pixels.com, Pixabay, Unsplash or similar stock/placeholder libraries for references. "
        "Exclude them in queries and reject their results, mirrors, thumbnails and redirects. "
        "Check the original page and final image before use. Prefer exact model, variant and angle "
        "from makers, creators or specialist reviews. Skip unknown sources. See AGENT.md.")

def check_source(source):
    if source in ("user", "project"):
        return
    if not isinstance(source, list) or len(source) < 2:
        raise ValueError("reference_sources needs [original page URL, final image URL] or user/project")
    for url in source:
        if not isinstance(url, str) or len(url)>8192 or any(c.isspace() for c in url) or chr(92) in url:
            raise ValueError("Invalid reference URL")
        parts=urlsplit(url)
        if parts.scheme not in ("http","https") or not parts.hostname or parts.username is not None or "%" in parts.netloc:
            raise ValueError("Use the direct original reference URL")
        # Inspect nested URLs in search links as well as direct CDN hosts.
        value=url
        for _ in range(5):
            decoded=unquote(value)
            if decoded==value:
                break
            value=decoded
        else:
            raise ValueError("Use a direct reference URL")
        for link in [url, *re.findall(r"https?://[^/?#&\s]+",value,re.I)]:
            host=urlsplit(link).hostname
            if not host:
                raise ValueError("Missing reference host")
            host=host.encode("idna").decode("ascii").lower().rstrip(".")
            if any(host==domain or host.endswith("."+domain) for domain in BLOCKED):
                raise ValueError("Excluded reference source. Choose a primary source instead.")

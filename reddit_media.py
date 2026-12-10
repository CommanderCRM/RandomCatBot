"""Select photo URLs from recent Reddit submissions."""

from html import unescape
from pathlib import PurePosixPath
from time import time
from urllib.parse import urlsplit

PHOTO_MAX_AGE_DAYS = 90
PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png"}


def photo_suffix(url):
    parsed = urlsplit(url)
    suffix = PurePosixPath(parsed.path).suffix.lower()
    if parsed.scheme in {"http", "https"} and parsed.netloc and suffix in PHOTO_SUFFIXES:
        return suffix
    return None


def _post_photo_url(post):
    fields = vars(post)
    if fields.get("is_gallery"):
        gallery = fields.get("gallery_data") or {}
        metadata = fields.get("media_metadata") or {}
        for item in gallery.get("items") or []:
            media = metadata.get(item.get("media_id")) or {}
            if media.get("status") != "valid" or media.get("e") != "Image":
                continue
            url = unescape((media.get("s") or {}).get("u") or "")
            if photo_suffix(url):
                return url
        return None

    url = fields.get("url") or ""
    return url if photo_suffix(url) else None


def recent_photo_urls(reddit, subreddits, *, now=None):
    """Return one candidate per recent post, without deduplicating the pool."""
    # Reddit has no 90-day filter; search a broader window and enforce the cutoff here.
    cutoff = (time() if now is None else now) - PHOTO_MAX_AGE_DAYS * 86400
    urls = []
    for name in subreddits:
        posts = reddit.subreddit(name).search(
            'author:"CommanderCRM"', sort="new", time_filter="year", limit=100,
        )
        for post in posts:
            if post.created_utc >= cutoff:
                url = _post_photo_url(post)
                if url:
                    urls.append(url)
    return urls

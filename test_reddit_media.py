import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from reddit_media import recent_photo_urls

NOW = 2_000_000_000
DAY = 86400


def post(url, age=0, **kwargs):
    return SimpleNamespace(url=url, created_utc=NOW - age * DAY, **kwargs)


class RecentPhotoTests(unittest.TestCase):
    def collect(self, *posts):
        reddit = Mock()
        reddit.subreddit.return_value.search.return_value = iter(posts)
        result = recent_photo_urls(reddit, ["cats"], now=NOW)
        reddit.subreddit.assert_called_once_with("cats")
        reddit.subreddit.return_value.search.assert_called_once_with(
            'author:"CommanderCRM"', sort="new", time_filter="year", limit=100,
        )
        return result

    def test_old_posts_are_not_a_fallback(self):
        self.assertEqual(self.collect(post("https://i.redd.it/old.jpg", age=91)), [])

    def test_includes_post_exactly_90_days_old(self):
        url = "https://i.redd.it/at-cutoff.jpg"
        self.assertEqual(self.collect(post(url, age=90)), [url])

    def test_excludes_post_just_past_90_days(self):
        url = "https://i.redd.it/past-cutoff.jpg"
        self.assertEqual(self.collect(post(url, age=90 + 1 / DAY)), [])

    def test_includes_recent_direct_images_without_stripping_query(self):
        url = "https://i.redd.it/cat.JPEG?token=abc#display"
        self.assertEqual(self.collect(post(url, age=29)), [url])

    def test_skips_videos_and_post_pages(self):
        self.assertEqual(self.collect(
            post("https://v.redd.it/video"),
            post("https://www.reddit.com/r/cats/comments/abc/cat/"),
        ), [])

    def test_gallery_provides_one_static_image_in_gallery_order(self):
        gallery = post(
            "https://www.reddit.com/gallery/abc",
            is_gallery=True,
            gallery_data={"items": [
                {"media_id": "missing"}, {"media_id": "animated"},
                {"media_id": "first"}, {"media_id": "second"},
            ]},
            media_metadata={
                "second": {"status": "valid", "e": "Image", "s": {"u": "https://i.redd.it/second.jpg"}},
                "animated": {"status": "valid", "e": "AnimatedImage", "s": {"gif": "https://i.redd.it/a.gif"}},
                "first": {
                    "status": "valid", "e": "Image",
                    "s": {"u": "https://preview.redd.it/first.png?width=900&amp;s=abc"},
                },
            },
        )
        self.assertEqual(self.collect(gallery), ["https://preview.redd.it/first.png?width=900&s=abc"])

    def test_gallery_without_image_does_not_send_the_gallery_page(self):
        gallery = post("https://www.reddit.com/gallery/abc", is_gallery=True)
        self.assertEqual(self.collect(gallery), [])

    def test_does_not_deduplicate_the_existing_random_pool(self):
        url = "https://i.redd.it/cat.jpg"
        self.assertEqual(self.collect(post(url), post(url)), [url, url])


if __name__ == "__main__":
    unittest.main()

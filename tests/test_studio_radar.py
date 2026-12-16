"""Fast offline unit tests for `studio/radar.py` Discovery Radar."""

from __future__ import annotations

import unittest

from studio import radar

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Test Science Feed</title>
    <item>
      <title>Astronomers Discover Never-Before-Seen Structure at Edge of Sun's Heliosphere</title>
      <link>https://www.smithsonianmag.com/smart-news/heliosphere-structure-123/</link>
      <description>New IMAP data reveals plasma reaching 5.4 million degrees across 15 billion kilometers.</description>
      <pubDate>Wed, 16 Dec 2026 10:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Agency Advisory Committee Budget Webinar Registration</title>
      <link>https://www.nasa.gov/news-release/budget-webinar/</link>
      <description>Administrative budget committee workshop registration details.</description>
    </item>
  </channel>
</rss>
"""

SAMPLE_ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>NAOJ Science Feed</title>
  <entry>
    <title>Massive Galaxy Cluster in Early Universe Challenges Cosmology at 210 Trillion Solar Masses</title>
    <link href="https://phys.org/news/2026-12-massive-galaxy-cluster.html" rel="alternate"/>
    <summary>Discovered just 2.2 billion years after the Big Bang.</summary>
    <updated>2026-12-16T09:00:00Z</updated>
  </entry>
</feed>
"""

SAMPLE_ARTICLE_HTML = """
<html><body><article>
  <p>Read the primary NASA release at
     <a href="https://science.nasa.gov/science-research/heliophysics/nasas-imap-reveals-new-structures/">NASA IMAP</a>
     and preprint <a href="https://doi.org/10.48550/arXiv.2611.38344">arXiv:2611.38344</a>.
  </p>
</article></body></html>
"""


class DiscoveryRadarTests(unittest.TestCase):
    def test_parse_rss_filters_admin_noise_and_scores_novelty_plus_magnitude(self):
        src = radar.FeedSource("smith", "Smithsonian", "https://example.com/rss", "scout", "astro")
        items = radar.parse_feed_xml(SAMPLE_RSS, src)
        self.assertEqual(len(items), 1)
        self.assertIn("Heliosphere", items[0].title)
        self.assertGreaterEqual(items[0].ras_score, 40.0)
        self.assertEqual(items[0].footage_query, "heliosphere")

    def test_parse_atom_and_resolve_scout_links_to_primary_domains_and_arxiv(self):
        f_rss = radar.FeedSource("smith", "Smithsonian", "https://example.com/rss", "scout", "astro")
        f_atom = radar.FeedSource("phys", "Phys.org", "https://example.com/atom", "scout", "astro")

        def fake_get(url: str) -> str:
            if url.endswith("/rss"):
                return SAMPLE_RSS
            if url.endswith("/atom"):
                return SAMPLE_ATOM
            return SAMPLE_ARTICLE_HTML

        ranked = radar.scan_radar(
            feeds=(f_rss, f_atom),
            limit=5,
            resolve_scouts=True,
            http_get=fake_get,
        )
        self.assertEqual(len(ranked), 2)
        for item in ranked:
            self.assertIn(
                "https://science.nasa.gov/science-research/heliophysics/nasas-imap-reveals-new-structures/",
                item.primary_urls,
            )
            self.assertIn("https://arxiv.org/abs/2611.38344", item.primary_urls)

    def test_domain_allowed_matches_exact_and_subdomains_only(self):
        self.assertTrue(radar.domain_allowed("https://science.nasa.gov/sun/facts/"))
        self.assertTrue(radar.domain_allowed("https://chandra.harvard.edu/press/"))
        self.assertTrue(radar.domain_allowed("https://www.eso.org/public/news/"))
        self.assertFalse(radar.domain_allowed("https://fakenasa.gov.evil.com/page"))


if __name__ == "__main__":
    unittest.main()

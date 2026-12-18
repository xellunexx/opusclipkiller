"""2026-12-18: a render spent 2 hours on beats whose queries had 0-2 cleared NASA records ('Venera 13', 'HD 189733b').
`studio check` now counts cleared records per footage query (metadata only) and advises before the render."""
import unittest
from unittest import mock

from studio import cli, footage


class PictureSupply(unittest.TestCase):
    def advise(self, counts):
        seen = []

        def supply(q, sources):
            seen.append(q)
            if isinstance(counts[q], Exception):
                raise counts[q]
            return counts[q]
        return footage.scarcity_advice(list(counts) + list(counts), ["nasa_images"], supply=supply), seen

    def test_a_query_with_few_cleared_records_is_advised_with_its_count(self):
        adv, _ = self.advise({"Venera 13": 0, "HD 189733b": 2, "Solar System": 42})
        self.assertEqual(len(adv), 2)
        self.assertTrue(adv[0].startswith("PICTURES_SCARCE:") and "'Venera 13'" in adv[0] and ":0 " in adv[0], adv)
        self.assertIn("'HD 189733b'", adv[1])

    def test_each_query_is_measured_once(self):
        _, seen = self.advise({"Venera 13": 0, "Solar System": 42})
        self.assertEqual(seen, ["Venera 13", "Solar System"])

    def test_a_failed_search_is_not_measured_rather_than_scarce(self):
        adv, _ = self.advise({"Venera 13": ConnectionError("down")})
        self.assertTrue(adv[0].startswith("PICTURES_NOT_MEASURED:"), adv)

    def test_check_puts_it_in_advice_never_in_problems(self):
        self.assertIn("scarcity_advice", cli.cmd_check.__code__.co_names)


if __name__ == "__main__":
    unittest.main()

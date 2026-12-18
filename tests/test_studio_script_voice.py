import unittest
from types import SimpleNamespace

from studio import cli
from studio.script import Script


class ScriptVoice(unittest.TestCase):
    ch = SimpleNamespace(voice="am_michael", voice_pool=[])

    def test_a_script_may_name_its_own_voice(self):
        self.assertIn("voice", Script.model_fields)
        self.assertEqual(cli.script_voice(self.ch, SimpleNamespace(voice="af_heart", topic_key="t")), "af_heart")

    def test_without_one_the_channel_voice_speaks(self):
        self.assertEqual(cli.script_voice(self.ch, SimpleNamespace(voice=None, topic_key="t")), "am_michael")


if __name__ == "__main__":
    unittest.main()

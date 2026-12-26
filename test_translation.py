import unittest
from unittest.mock import patch
import app
from translation import chunks, translate


class TranslationTests(unittest.TestCase):
    def test_structure_and_context(self):
        calls = []
        def ask(previous, source):
            calls.append((previous, source))
            return '译文'
        text = '【00:00:01】 发言人 1\nHello.\n\n【00:00:03】 发言人 2 World.\n中文'
        result = translate(text, ask, lambda _: None)
        self.assertEqual(result, text.replace('Hello.', '译文').replace('World.', '译文'))
        self.assertEqual(calls, [('', 'Hello.'), ('Hello.', 'World.')])

    def test_long_text(self):
        text = 'Hello world. ' * 300 + 'a' * 3000
        parts = list(chunks(text))
        self.assertEqual(''.join(parts), text)
        self.assertLessEqual(max(map(len, parts)), 1300)
        with self.assertRaises(ValueError):
            translate(text, lambda *_: '', lambda _: None)

    def test_queue(self):
        client = app.app.test_client()
        def send(path):
            return client.post(path, data='Hello', base_url='http://'+app.host, headers={'X-Local':'1'}).json
        with patch.dict(app.translations, clear=True), patch.object(app.translator, 'submit') as submit:
            self.assertFalse(send('/translate?lookup=1')['found'])
            first = send('/translate')
            self.assertEqual(first, send('/translate'))
            self.assertTrue(send('/translate?lookup=1')['found'])
            submit.assert_called_once()
            app.translations[first['id']] = dict(error='failed',done=True)
            send('/translate')
            self.assertEqual(submit.call_count, 2)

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

    def test_language(self):
        from translation import is_english
        self.assertTrue(is_english('【00:00:02】 发言人 1\nWe will be back soon.'))
        self.assertFalse(is_english('我们来聊一聊 AI 和 API 的区别。'))
        self.assertFalse(is_english('Bonjour tout le monde.'))

    def test_persistent_pairs(self):
        import tempfile
        from pathlib import Path
        from translation import auto_translate
        text = '【00:00:00】 发言人 1\nHello world.\nWe are here.'
        result = '【00:00:00】 发言人 1\n你好，世界。\n我们在这里。'
        with tempfile.TemporaryDirectory() as temp, patch.object(app, 'STORE', Path(temp)):
            task = 'a'*24
            directory = Path(temp)/task
            (directory/'out').mkdir(parents=True)
            app.save(directory/'state', dict(done=True))
            with patch('translation.generate_translation', return_value=result):
                self.assertIn('中英对照',auto_translate(directory/'out', text, print))
            def lookup(body):
                return app.app.test_client().post('/translate?lookup=1&task='+task,
                    base_url='http://'+app.host, headers={'X-Local':'1'},data=body).json
            with patch.dict(app.translations, clear=True):
                self.assertEqual(lookup(text)['text'], result)
                self.assertFalse(lookup(text+' More.')['found'])
                with patch('translation.generate_translation', side_effect=RuntimeError):
                    self.assertIn('重试',auto_translate(directory/'out', text, print))
                self.assertEqual(lookup(text)['text'],result)

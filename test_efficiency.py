import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from docx import Document
import app
from proofreading import needs_proof


class EfficiencyTests(unittest.TestCase):
    def test_proof_selection(self):
        header='【00:00:02】  发言人待确认　'
        self.assertFalse(needs_proof(header+'The meeting starts now.'))
        self.assertTrue(needs_proof(header+'The meeting 现在开始。'))

    def test_subtitle_fast_path(self):
        with tempfile.TemporaryDirectory() as root:
            d=Path(root)
            (d/'temp').mkdir()
            (d/'out').mkdir()
            url='https://www.bilibili.com/video/BV1234567890'
            (d/'title').write_text(url)
            app.save(d/'serial',1)
            app.save(d/'state',{})
            app.save(d/'temp'/'args',dict(url=url,mode='outputs',ai='full',fast_subtitles='1'))
            client=MagicMock()
            client.extract_info.return_value=dict(title='测试',subtitles={'zh':[dict(ext='srt',data='1\n00:00:03,000 --> 00:00:06,000\n这是第一段。\n')]})
            with patch('download_support.ScopedDL') as dl, patch.object(sys,'argv',['worker.py',str(d)]), patch('speakers.speaker_available',return_value=True):
                dl.return_value.__enter__.return_value=client
                runpy.run_path('worker.py')
            client.extract_info.assert_called_once_with(url,download=False)
            self.assertIn('直接提取',app.read(d/'state')['msg'])
            word=Document(next((d/'out').glob('*.docx')))
            self.assertIn('00:00:03',word.paragraphs[1].text)
            self.assertIn('这是第一段。',word.paragraphs[1].text)

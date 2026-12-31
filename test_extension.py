import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app as a

class PopupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'library'
        self.root.mkdir()
        mock = patch.multiple(a,STORE=self.root,pending=self.root,enqueue=lambda *args:None)
        mock.start()
        self.addCleanup(mock.stop)

    def send(self,url,origin=a.EXTENSION_ORIGIN):
        return a.app.test_client().post('/extension/mp4',base_url='http://'+a.host,
            headers={'Origin':origin,'X-Media-Download':'1','Sec-Fetch-Site':'cross-site'},
            json=dict(url=url,ai='brief',browser='chrome'))

    def test_selected_mp4(self):
        r=self.send('https://www.youtube-nocookie.com/embed/sample')
        self.assertEqual(r.status_code,200)
        self.assertEqual(a.read(self.root/r.json['id']/'temp'/'args'),
            dict(url='https://www.youtube.com/watch?v=sample',mode='outputs',ai='mp4',quality='',browser=''))
        self.assertEqual(self.send('https://youtu.be/sample').status_code,409)
        self.assertEqual(self.send('https://www.bilibili.com/video/BV1234567890/').status_code,200)
        self.assertEqual(len(a.current_states()),2)

    def test_origin_and_work_only(self):
        self.assertEqual(self.send('https://youtu.be/sample','https://example.org').status_code,403)
        for url in ['https://www.youtube.com/','file:///private/test','http://127.0.0.1/a.mp4','https://www.xiaoyuzhoufm.com/episode/abc']:
            self.assertEqual(self.send(url).status_code,400)
        self.assertFalse(a.current_states())

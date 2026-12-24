import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as a


class ChromeSubmitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Path(temp.name) / 'library'
        self.store.mkdir()
        mocks = patch.multiple(a, STORE=self.store, pending=self.store, enqueue=lambda *args: None)
        mocks.start()
        self.addCleanup(mocks.stop)
        self.client = a.app.test_client()
        self.base = 'http://' + a.host
        self.headers = {'Origin': a.CHROME_ORIGIN, 'X-Tingjian-Chrome': '1', 'Sec-Fetch-Site': 'cross-site'}

    def send(self, **body):
        return self.client.post('/chrome-submit', base_url=self.base, headers=self.headers, json=body)

    def test_video_click_uses_frame_and_fixed_defaults(self):
        video = 'https://www.youtube.com/watch?v=sample'
        payload = dict(urls=['https://www.youtube-nocookie.com/embed/sample',
                             'blob:https://example.com/media', 'https://example.com'],
                       ai='mp4', browser='chrome')
        response = self.send(**payload)
        self.assertEqual(response.status_code, 200)
        args = a.read(self.store / response.json['id'] / 'temp' / 'args')
        self.assertEqual(args, dict(url=video, mode='outputs', ai='full,brief', browser=''))
        repeat = self.send(urls=[video + '&t=3'])
        self.assertEqual(repeat.status_code, 409)
        self.assertEqual(repeat.json['id'], response.json['id'])
        self.assertEqual(len(a.current_states()), 1)

    def test_page_and_embedded_selection(self):
        page = 'https://www.bilibili.com/video/BV1234567890?p=2'
        player = 'https://player.bilibili.com/player.html?bvid=BV1234567890&p=2'
        response = self.send(urls=[page])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.send(embedded=[player, page]).json['id'], response.json['id'])
        missing = self.send(urls=['https://www.bilibili.com/', 'https://example.com/clip.mp4'])
        self.assertEqual(missing.json['code'], 'no_work')
        self.assertEqual(self.send(embedded=[player, 'https://youtu.be/other']).status_code, 422)
        self.assertEqual(len(a.current_states()), 1)

    def test_origin_and_other_routes(self):
        body = dict(urls=['https://youtu.be/sample'])
        for headers in ({}, {'Origin': 'https://example.com', 'X-Tingjian-Chrome': '1'},
                        {'Origin': a.CHROME_ORIGIN}):
            response = self.client.post('/chrome-submit', base_url=self.base, headers=headers, json=body)
            self.assertEqual(response.status_code, 403)
        response = self.client.post('/submit?url=https://youtu.be/sample', base_url=self.base,
                                    headers=dict(self.headers, **{'X-Local': '1'}))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.send(urls='https://youtu.be/sample').status_code, 400)
        self.assertEqual(a.current_states(), [])

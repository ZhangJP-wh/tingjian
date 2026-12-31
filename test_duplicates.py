import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app as a
from platforms import media_key

URL='https://www.bilibili.com/video/BV1234567890?t=3'

class DuplicateTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'store'
        self.root.mkdir()
        mocks=patch.multiple(a,STORE=self.root,pending=self.root,enqueue=lambda *args:None)
        mocks.start()
        self.addCleanup(mocks.stop)
        self.client=a.app.test_client()

    def post(self,path='/submit',url=URL,ai='mp4',replace='',data=None,name=''):
        headers={'X-Local':'1','X-Replace':replace}
        return self.client.post(path,base_url='http://'+a.host,headers=headers,data=data,
            query_string=dict(url=url,mode='outputs',ai=ai,name=name))

    def finish(self,d,error=False):
        shutil.rmtree(d/'temp')
        a.save(d/'state',dict(done=True,error=error,msg='测试'))
        a.publish(d)

    def test_keys(self):
        self.assertEqual(media_key(URL),media_key(URL.split('?')[0]+'?p=1&share_source=copy'))
        self.assertNotEqual(media_key(URL),media_key(URL+'&p=2'))
        self.assertEqual(media_key('https://youtu.be/abc?t=1'),media_key('https://youtube.com/watch?v=abc'))

    def test_media_only(self):
        self.assertEqual(self.post(ai='full').status_code,400)
        self.assertEqual(self.post(ai='brief').status_code,400)
        self.assertEqual(self.post('/chrome-submit').status_code,404)
        self.assertEqual(self.post(ai='mp3').status_code,200)
        self.assertTrue(a.library()['rows'][0]['mediaOnly'])

    def test_local(self):
        def upload(name,data):
            return self.post(url='',name=name,data=data)
        self.assertEqual(upload('a.wav',b'abc').status_code,200)
        self.assertTrue(upload('b.wav',b'abc').json['busy'])
        self.assertEqual(upload('a.wav',b'abd').status_code,200)

    def test_replace(self):
        i=self.post().json['id']
        old=self.root/i
        self.assertTrue(self.post(replace=i).json['busy'])
        full=old/'out'/'1·视频·旧.mp4'
        full.write_bytes(b'old')
        self.finish(old)
        info=self.post(url=URL.split('?')[0],ai='mp3,mp4')
        self.assertEqual(info.status_code,409)
        self.assertEqual(self.post('/add/'+i+'/brief').status_code,400)
        brief=old/'out'/'1·总结·旧.docx'
        brief.write_bytes(b'brief')
        for action in ('stop','error','missing','restart','success'):
            new=self.root/self.post(replace=i).json['id']
            self.assertEqual(len(a.library()['rows']),1)
            self.assertTrue(self.post().json['busy'])
            self.assertEqual(self.post('/delete/'+i).status_code,409)
            if action!='missing':(new/'out'/'1·视频·新.mp4').write_bytes(b'new')
            if action=='stop':self.post('/stop/'+new.name)
            elif action=='restart':
                (new/'log').touch()
                a.recover_pending()
            else:self.finish(new,action=='error')
            self.assertEqual(full.read_bytes(),b'new' if action=='success' else b'old')
            self.assertEqual(brief.read_bytes(),b'brief')
            self.assertEqual(a.current_states(),[old/'state'])

    def test_queue_recovery(self):
        d=self.root/self.post().json['id']
        with patch.object(a,'tasks',a.queue.Queue()) as jobs:
            a.recover_pending()
            self.assertEqual(jobs.get_nowait(),d)
            self.assertEqual(a.read(d/'temp'/'args')['url'],URL)
            self.assertTrue(self.post().json['busy'])

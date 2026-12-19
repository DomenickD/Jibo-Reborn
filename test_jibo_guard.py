import unittest, time, json, threading, tempfile
from pathlib import Path
from unittest.mock import patch
import jibo_bridge as b
import jibo_guard as g
import requests

class Tests(unittest.TestCase):
    def setUp(self):
        b.UNCLEAR_INDEX.clear()
        g.contexts.clear()
        g.last_music.clear()
        g.music_enabled=True

    def reply(self,q,raw,**extra):
        row={'heard':q,'photo':False,**extra}
        return g.clean(raw,row,'robot'),row

    def plan(self,q,img=None):
        body={'messages':[{'role':'user','content':q,'images':[img] if img else []}]}
        row={}
        return b.plan(body,row,'robot'),row

    def test_incident(self):
        q='can you see how many fingers i am holding up'
        self.assertEqual(self.plan(q)[0],'LOOK')
        import io,base64
        from PIL import Image
        buf=io.BytesIO()
        Image.new('RGB',(200,200),'white').save(buf,'JPEG')
        photo=base64.b64encode(buf.getvalue()).decode()
        miss = dict(count=None, hands=[], variant='none', reason='no_hand')
        hit = dict(miss, count=2, reason='ok')
        with patch('jibo_hands.analyze',side_effect=[miss,hit]):
            self.assertIn("can't",self.plan(q,photo)[0])
            self.assertEqual(self.plan('try again')[0],'LOOK')
            self.assertEqual(self.plan('try again',photo)[0],'I see 2 fingers.')
        answer,r=self.reply('try again',"[You looked: Jibo took a photo.] You're holding up three fingers.\nDO: play some AC/DC radio")
        self.assertNotIn('three',answer)
        self.assertNotIn('DO:',answer)
        self.assertEqual(len(r['flags']),2)

    def test_photo_request(self):
        for q in ['what am i showing you','what color is my shirt','can you read this','look at this','what about now']:
            self.assertEqual(self.plan(q)[0],'LOOK')
        self.assertIsNone(self.plan('what is the capital of France')[0])
        self.assertIsNone(self.plan('try again')[0])
        self.assertIsNone(self.plan("don't look at this")[0])
        g.contexts['robot']=(time.monotonic()-80,True,'count fingers')
        self.assertIsNone(self.plan('try again')[0])

    def test_controls(self):
        self.assertEqual(self.reply('hello','Hello. BYE')[0],'Hello.')
        self.assertEqual(self.reply('goodbye','Goodbye!\nBYE')[0],'Goodbye!\nBYE')
        self.assertEqual(self.reply('please set a timer for five minutes','DO: set a timer for five minutes')[0],'DO: set a timer for five minutes')
        for raw in ['DO: start radio','DO: turn the lights off','LOOK','Do: open store','<do>exit</do>','BYE','DO: play music and then call mom']:
            self.assertTrue(self.reply('what color is it',raw)[1]['flags'])
        self.assertIn('happy',self.reply('hello',"<anim cat='happy'/> Hi!")[0])

    def test_music(self):
        radio='DO: play some AC/DC radio'
        self.assertNotIn('DO:',self.reply('this is fun',radio,visual=True)[0])
        self.assertNotIn('DO:',self.reply('no music',radio)[0])
        self.assertEqual(self.reply('this is fun',radio)[0],radio)
        self.assertNotIn('DO:',self.reply('this is fun',radio)[0])
        self.assertEqual(self.reply('play some AC/DC radio',radio)[0],radio)
        g.last_music.clear()
        g.music_enabled=False
        self.assertNotIn('DO:',self.reply('this is fun',radio)[0])

    def test_stream(self):
        srv=b.Server(('127.0.0.1',0),b.Relay)
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with tempfile.TemporaryDirectory() as tmp, patch.object(b,'DB',Path(tmp)/'turns.sqlite'),patch.object(b,'ROBOT','127.0.0.1'),patch.object(b,'http') as mock,patch.object(b,'get',return_value={}):
            r=mock.return_value.__enter__.return_value.post.return_value.__enter__.return_value
            r.status_code=200
            r.iter_lines.return_value=[json.dumps({'message':{'content':part,'tool_calls':[{'function':{'name':'play'}}]},'done':i==2}).encode() for i,part in enumerate(['Hi.\nD','O: start radio\nB','YE'])]
            res=requests.post('http://127.0.0.1:%d/api/chat'%srv.server_port,json={'model':b.MODEL,'messages':[dict(role='user',content='tell me a joke')],'stream':True},timeout=4)
            self.assertEqual(res.json()['message'],{'role':'assistant','content':'Hi.'})
            for _ in range(40):
                if b.recent():break
                time.sleep(.03)
            row=b.recent()[0]
            self.assertIn('DO: start radio',row['original'])
            self.assertEqual(len(row['flags']),3)
            self.assertNotIn(b'start radio',b.DB.read_bytes())

    def test_goodbye_route(self):
        self.assertEqual(self.plan("that's all for now")[0].splitlines()[-1], 'BYE')
        self.assertIsNone(self.plan("that's all for now but what time is it")[0])

    def test_goodbye_detection(self):
        for q in ["That's all for now","Thanks, that's all for now, Jibo.","All done for now","Talk to you later","Goodnight","That's all for now, thanks","We're done chatting"]:
            answer,r=self.reply(q,'Goodbye!\nBYE')
            self.assertEqual(answer,'Goodbye!\nBYE',msg=q)
            self.assertFalse(r.get('flags'),msg=q)
        for q in ['Hello','Tell me a joke','Are we done yet','What color is it']:
            answer,r=self.reply(q,'Okay.\nBYE')
            self.assertEqual(answer,'Okay.',msg=q)
            self.assertIn('Blocked unrequested BYE',r.get('flags',[]),msg=q)

    def test_varied_unclear_replies(self):
        b.UNCLEAR_INDEX.clear()
        replies=[b.unclear_hand_reply('no_hand','peer1') for _ in range(3)]
        self.assertEqual(len(set(replies)),3)
        self.assertIn("can't",replies[0])
        self.assertIn('closer',b.unclear_hand_reply('too_small','peer1').lower())
        self.assertIn('cut off',b.unclear_hand_reply('clipped','peer1').lower())
        self.assertIn('spread',b.unclear_hand_reply('ambiguous','peer1').lower())

    def test_hands_analyze_and_preview(self):
        import io,base64
        from PIL import Image
        import jibo_hands
        buf=io.BytesIO()
        Image.new('RGB',(640,360),(18,18,22)).save(buf,'JPEG')
        photo=base64.b64encode(buf.getvalue()).decode()
        res=jibo_hands.analyze(photo)
        self.assertIsNotNone(res)
        self.assertIsNone(res['count'])
        self.assertEqual(res['reason'],'no_hand')
        self.assertEqual(res['hands'],[])
        self.assertEqual(res['size'],(640,360))
        b.clear_preview()
        reply,row=self.plan('how many fingers am i holding up',photo)
        self.assertIn('no_hand',row['note'])
        with b.LOCK:
            self.assertIsNotNone(b.PREVIEW['image_bytes'])
            self.assertEqual(b.PREVIEW['size'],(640,360))
            self.assertEqual(b.PREVIEW['route'],'Finger count')
            self.assertEqual(b.PREVIEW['reason'],'no_hand')
            self.assertEqual(b.PREVIEW['answer'],reply)
        b.clear_preview()
        with b.LOCK:
            self.assertIsNone(b.PREVIEW['image_bytes'])
            self.assertEqual(b.PREVIEW['hands'],[])

    def test_boot_docker_fast_path(self):
        with patch.object(b,'get',return_value={'ok':True}),patch.object(b.subprocess,'run') as mock_run,patch.object(b.subprocess,'Popen') as mock_popen:
            self.assertEqual(b.boot_docker(),'Healthy')
            mock_run.assert_not_called()
            mock_popen.assert_not_called()

    def test_boot_docker_starts_desktop_and_compose(self):
        statuses=[]
        get_calls=[OSError('offline'),{'ok':True}]
        def fake_get(url,timeout=2):
            v=get_calls.pop(0)
            if isinstance(v,Exception): raise v
            return v
        class ProcRes:
            def __init__(self,rc): self.returncode=rc; self.stdout=b''; self.stderr=b''
        run_calls=[]
        def fake_run(cmd,**kw):
            run_calls.append((cmd,kw))
            if cmd[1]=='info':
                return ProcRes(1 if len([c for c,_ in run_calls if c[1]=='info'])==1 else 0)
            return ProcRes(0)
        with patch.object(b,'get',side_effect=fake_get), \
             patch.object(b.shutil,'which',return_value='docker'), \
             patch.object(b.subprocess,'Popen') as mock_popen, \
             patch.object(b.subprocess,'run',side_effect=fake_run), \
             patch.object(b.time,'sleep'):
            self.assertEqual(b.boot_docker(on_status=statuses.append),'Healthy')
            mock_popen.assert_called_once()
            compose_calls=[(c,k) for c,k in run_calls if c[1]=='compose']
            self.assertEqual(len(compose_calls),1)
            self.assertEqual(compose_calls[0][0],['docker','compose','up','-d','--wait','--wait-timeout','90'])
            self.assertEqual(compose_calls[0][1].get('cwd'),str(b.HERE))
            self.assertIn('Starting Docker…',statuses)
            self.assertIn('Starting BEefy…',statuses)

    def test_look_at_me_not_photo_hijack(self):
        self.assertIsNone(self.plan('can you look at me')[0])
        self.assertIsNone(self.plan('look at me')[0])
        self.assertEqual(self.plan('look at this')[0],'LOOK')
        self.assertEqual(self.plan('look at my hand')[0],'LOOK')
        answer,r=self.reply('can you look at me','DO: look at me')
        self.assertEqual(answer,'DO: look at me')
        self.assertFalse(r.get('flags'))
        answer,r=self.reply('hello','DO: look at me')
        self.assertNotIn('DO:',answer)
        self.assertTrue(r.get('flags'))

if __name__=='__main__': unittest.main()

"""Offline role checks. JavaScript runs against modeled existing DOM, never a browser trace."""
import base64,copy,io,json,hashlib,sys,subprocess,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent))
import launch
import font_roles as f
D=Path(__file__).resolve().parent
FONT=(D.parent/'font-ab-closed/assets/font.woff2').read_bytes()
def usage(ps,custom,count):return [dict(postScriptName=ps,isCustomFont=custom,glyphCount=count)]
class Tests(unittest.TestCase):
    def test_file_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'usr/share/fonts').mkdir(parents=True)
            f.install_font(root);p=root/'usr/share/fonts/NotoSansJP-Regular.otf'
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),f.PLATFORM_SHA)
            self.assertEqual(p.stat().st_mode&0o777,0o444)
            with self.assertRaises(f.Stop):f.install_font(root)
    def test_glyphs(self):
        for ps,custom,count in [(f.SYSTEM,False,16),('NotoSerifJP-Regular',True,4),('Damion',True,5),('DejaVuSans',True,3)]:
            correct=usage(ps,custom,count)
            self.assertTrue(f.glyphs(correct,ps,custom,count,count))
            for bad in (None,[],usage(ps,not custom,count),usage('unknown',custom,count),usage(ps,custom,count-1),
                        usage(ps,custom,0),correct+usage('unknown',False,1),usage(ps,custom,True)):
                self.assertFalse(f.glyphs(bad,ps,custom,count,count))
    def test_delivery(self):
        w=SimpleNamespace(fixture_burst=True,resources={},closed_dispatch={'h'},broker_replies={'h'})
        s=f.FIX[0];r=dict(type='Font',pauseType='Font',handle='h',method='GET',url=s[5],bytes=len(FONT),ack=True,finished=True,response=True)
        w.resources={'n':r};f.capture(w,r,{'body':base64.b64encode(FONT).decode()})
        self.assertTrue(f.delivered(w,s));self.assertFalse(any(f.delivered(w,x) for x in f.LIVE))
        second={k:v for k,v in r.items() if k!='fontBody'}
        f.capture(w,second,{'body':base64.b64encode(FONT).decode()})
        self.assertNotIn('fontBody',second)
        for variation in ({'ack':False},{'finished':False},{'response':False},{'bytes':0},{'fontBody':'eA=='},{'method':'POST'},{'pauseType':'Other'},{'handle':'unknown'}):
            w.resources={'n':dict(r,**variation)};self.assertFalse(f.delivered(w,s))
        w.resources={'n':r,'m':r};self.assertFalse(f.delivered(w,s))
    def test_projected_dom(self):
        for fixture in (False,True):
            payload=dict(expression=f.expression(fixture),fixture=fixture,items=[[f.HEADING,f.TITLE,'','']]+[list(r[:4]) for r in (f.FIX if fixture else f.LIVE)])
            if fixture:payload['items'].append([f.NEG,'使','Joint','sans-serif'])
            subprocess.run(['node',str(D/'font-dom-test.mjs')],input=json.dumps(payload).encode(),check=True)
    def test_fixture_audit(self):
        subprocess.run(['node','--test',str(D/'font-audit.test.mjs')],check=True,stdout=subprocess.DEVNULL)
if __name__=='__main__':unittest.main()

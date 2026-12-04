"""Use the existing owned-world read once; its CDP sequence and evaluation budget stay fixed."""
import json, os, shutil, subprocess
from pathlib import Path
import cold
from cold import require
HERE=Path(__file__).resolve().parent
def node(name,arg=None,body=None,seconds=50):
    proc=subprocess.run([shutil.which('node'),str(HERE/name),*([arg] if arg else [])],input=body,
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={'PATH':'/usr/bin:/bin','LANG':'C'},
        cwd='/',timeout=seconds,close_fds=True)
    return proc.returncode,proc.stdout

class Broker(cold.ScopedBroker):
    def __init__(self):
        g=self.grant
        require(g and type(g['index']) is int and g['index']==cold.INDEX and cold.INDEX==197 and g['head']==os.environ.get('GITHUB_SHA') and g['job']=='staging','JIT')
        r,w=os.pipe()
        with os.fdopen(w,'wb') as f:f.write(json.dumps(g,separators=(',',':')).encode())
        try:
            self.child=subprocess.Popen([shutil.which('node'),str(HERE/'broker.mjs')],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,pass_fds=(r,),cwd='/',
                env={'PATH':'/usr/bin:/bin','LANG':'C','PB_GRANT_FD':str(r),'PB_RUN':g['run'],'PB_HEAD':g['head']})
        finally:os.close(r)
        self.buf=bytearray();self.bound=False

class NavigationPage(cold.ColdPage):
    broker_class=Broker
    closed_control=False
    def __init__(self,*args):
        super().__init__(*args)
        status,script=(node('reference-expression.mjs') if self.closed_control and cold.INDEX==196 else
                       node('reading197-expression.mjs' if cold.INDEX==197 else 'expression.mjs',str(cold.INDEX)))
        require(status==0 and 0<len(script)<65536,'RENDER_WITNESS')
        self.nav_script=script.decode()
        base=(cold.HERE/'witness.mjs').read_text().split('export function readExistingHeading()',1)[1]
        self.heading_expression='(function()'+base+')()'
        self.nav_evaluations=0

    def call(self,method,params=None,session=None):
        if method=='Runtime.evaluate' and params and params.get('expression')==self.heading_expression:
            require(self.nav_evaluations==0 and self.trace_phase=='SEALED' and self.owner.granted and
                    not self.owner.closing and not self.cut and session==self.session,'RENDER_WITNESS')
            self.nav_evaluations+=1
            script=self.nav_script
            if self.closed_control:
                # The parent closes this real fixture using its own heading read even when
                # the stronger navigation witness correctly rejects the visible tool panel.
                script='(()=>{const nav='+script+';return {...'+self.heading_expression+',closedNav:nav,closedModule:document.documentElement.dataset.pbClosed==="ready"};})()'
            params={**params,'expression':script}
        return super().call(method,params,session)

def audit_artifacts(art,proof):
    data=json.dumps({**art,'browserProof':proof},allow_nan=False,separators=(',',':')).encode()
    require(0<len(data)<=40*1024*1024,'TRACE_LIMIT')
    status,out=node('audit_cli.mjs',str(cold.INDEX),data)
    require(0<len(out)<8192,'AUDITOR')
    result=json.loads(out)
    if status:raise cold.Stop(result.get('fault','AUDITOR'))
    return result

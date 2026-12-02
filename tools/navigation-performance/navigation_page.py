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

from render_evidence import BROWSER_REASONS, public_render, validated_pair

def read_reason(answer):
    if 'exceptionDetails' in answer:
        return 'CDP_EXCEPTION'
    obj=answer.get('result')
    value=obj.get('value') if isinstance(obj,dict) else None
    if not isinstance(value,dict):
        return 'READ_STATE'
    if value.get('state')!='READ':
        reason=value.get('reason')
        return reason if type(reason) is str and reason in BROWSER_REASONS else 'READ_STATE'
    return 'DOCUMENT_URL' if value.get('documentURL')!=cold.DOC else 'UNCLASSIFIED'

def failure_evidence(row,page,barrier):
    reason='AUDIT_PRESENTATION' if barrier else row.get('renderReason')
    document='UNPROVEN'
    if page is None and reason in ('GENERATOR_EXIT','GENERATOR_SIZE') and not row.get('inside_boundary'):
        document='PRE_GRANT'
    elif row.get('renderDocument') in ('DELIVERED','DELIVERED_ACK_TERMINAL'):
        document=row['renderDocument']
    elif page is not None:
        # This is the inherited local identity/body/delivery check. It issues no browser or broker call.
        try:
            if (page.command_binding is not None and page.command_binding==page.document_identity()
                    and page.navigate_sent and page.navigation==cold.DOC):
                document='NAV_COMMAND_CONFIRMED'
            if page.original_document():
                rec=page.resources[page.first_html_id]
                complete=all(rec.get(k) is True for k in ('ack','response','finished'))
                document='DELIVERED_ACK_TERMINAL' if complete else 'DELIVERED'
        except (AttributeError,KeyError,TypeError):
            pass
    return public_render(reason,document,row.get('overlapPair'))

class Broker(cold.ScopedBroker):
    def __init__(self):
        g=self.grant
        require(g and g['index']==cold.INDEX==196 and g['head']==os.environ.get('GITHUB_SHA') and g['job']=='staging','JIT')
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
        status,script=node('expression.mjs',None if self.closed_control else '--explain')
        if status!=0 or not 0<len(script)<65536:
            self.r['renderReason']='GENERATOR_EXIT' if status!=0 else 'GENERATOR_SIZE'
        require(status==0 and 0<len(script)<65536,'RENDER_WITNESS')
        self.nav_script=script.decode()
        base=(cold.HERE/'witness.mjs').read_text().split('export function readExistingHeading()',1)[1]
        self.heading_expression='(function()'+base+')()'
        self.nav_evaluations=0

    def read_presentation(self):
        try:
            return super().read_presentation()
        except cold.Stop as exc:
            if not self.closed_control and str(exc)=='RENDER_WITNESS':
                self.r['renderDocument']=failure_evidence(self.r,self,False)['document']
            raise

    def call(self,method,params=None,session=None):
        heading=method=='Runtime.evaluate' and params and params.get('expression')==self.heading_expression
        if heading:
            self.r['renderReason']='EVALUATION_GATE'
            require(self.nav_evaluations==0 and self.trace_phase=='SEALED' and self.owner.granted and
                    not self.owner.closing and not self.cut and session==self.session,'RENDER_WITNESS')
            self.nav_evaluations+=1
            script=self.nav_script
            if self.closed_control:
                # The parent closes this real fixture using its own heading read even when
                # the stronger navigation witness correctly rejects the visible tool panel.
                script='(()=>{const nav='+script+';return {...'+self.heading_expression+',closedNav:nav,closedModule:document.documentElement.dataset.pbClosed==="ready"};})()'
            params={**params,'expression':script}
        answer=super().call(method,params,session)
        if not self.closed_control and heading:
            self.r['renderReason']=read_reason(answer)
            if self.r['renderReason']=='VIEWPORT_OVERLAP':
                value=answer['result']['value']
                if value.get('state')=='REJECT':
                    self.r['overlapPair']=validated_pair(value.get('pair'))
        elif (not self.closed_control and method=='DOM.querySelector' and params and
              params.get('selector')=='h1' and self.nav_evaluations==1 and isinstance(answer,dict) and
              'nodeId' in answer and (type(answer['nodeId']) is not int or answer['nodeId']<=0)):
            self.r['renderReason']='H1_NODE'
        return answer

def audit_artifacts(art,proof):
    data=json.dumps({**art,'browserProof':proof},allow_nan=False,separators=(',',':')).encode()
    require(0<len(data)<=40*1024*1024,'TRACE_LIMIT')
    status,out=node('audit_cli.mjs','196',data)
    require(0<len(out)<8192,'AUDITOR')
    result=json.loads(out)
    if status:raise cold.Stop(result.get('fault','AUDITOR'))
    return result

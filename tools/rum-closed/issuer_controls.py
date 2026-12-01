"""Modeled CDP envelopes; the verifier and all authority predicates are real."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import launch
from runtime import Stop
from attribution import CAP,ORIGIN

def commands(w,case='normal'):
    def emit(m,q):
        w.event(m,q,'foreign' if case=='foreign' else 's')
    def command(method,args):
        BEACON=w.resources["js"]["url"]
        w.issuer.bound()
        if method=='Runtime.enable':
            assert args=={}
            ctx={'id':2,'uniqueId':'instance','origin':ORIGIN,'auxData':{'type':'default','frameId':'f','isDefault':True}}
            if case=='wrongOrigin':ctx['origin']=''
            if case=='wrongFrame':ctx['auxData']['frameId']='x'
            if case=='isolated':ctx['auxData'].update(type='isolated',isDefault=False)
            if case!='missingContext':emit('Runtime.executionContextCreated',{'context':ctx})
            if case=='duplicateContext':emit('Runtime.executionContextCreated',{'context':dict(ctx,id=3,uniqueId='second')})
            if case=='reusedContext':emit('Runtime.executionContextCreated',{'context':ctx})
            return {}
        if method=='Debugger.enable':
            assert args=={'maxScriptsCacheSize':2097152}
            p=dict(scriptId='82',executionContextId=2,url=BEACON,embedderName=BEACON,startLine=0,startColumn=0,length=len(w.beacon_bytes.decode().encode('utf-16le'))//2,scriptLanguage='JavaScript')
            for label,k,v in [('world','executionContextId',9),('sourceURL','hasSourceURL',True),('liveEdit','isLiveEdit',True),
                              ('wrongEmbedder','embedderName',''),('module','isModule',True),('offset','startLine',1),
                              ('encodingLength','length',0),('differentId','scriptId','81')]:
                if case==label:p[k]=v
            if case!='missingScript':emit('Debugger.scriptParsed',p)
            if case=='duplicateScript':emit('Debugger.scriptParsed',p)
            if case=='secondURL':emit('Debugger.scriptParsed',dict(p,scriptId='83'))
            if case=='pause':emit('Debugger.paused',{})
            return {'debuggerId':'debugger'}
        if method=='Debugger.getScriptSource':
            assert args=={'scriptId':'82'}
            if case=='cleared':emit('Runtime.executionContextsCleared',{})
            src=w.beacon_bytes.decode()
            if case=='badSource':src+=' '
            if case=='surrogate':src='\ud800'
            if case=='oversize':src='x'*(CAP+1)
            if case=='bytecode':return dict(bytecode='x')
            return {'scriptSource':src}
        assert method in ('Runtime.disable','Debugger.disable') and args=={}
        if case=='lateDestroy':emit('Runtime.executionContextDestroyed',{})
        return {}
    w.frame_read=lambda url:('f','l')
    w.owner.prove=lambda *args:None
    w.issuer.command=command

if __name__=='__main__':
    from importlib.util import spec_from_file_location, module_from_spec
    spec=spec_from_file_location("rum_half_controls",Path(__file__).with_name("controls.py"))
    mod=module_from_spec(spec);spec.loader.exec_module(mod);build=mod.build
    failures='wrongOrigin wrongFrame isolated missingContext duplicateContext reusedContext foreign world sourceURL liveEdit wrongEmbedder module offset encodingLength differentId missingScript duplicateScript secondURL pause cleared badSource surrogate oversize bytecode'.split()
    for which in ['normal',*failures]:
        w=build()
        w.beacon_bytes="/* テスト🌱 */".encode()
        w.rum=dict(n='N',h='H',issuer='js',top='82',born=__import__('time').monotonic())
        commands(w,which)
        try:w.issuer.attest()
        except Stop:assert which in failures,which
        else:assert which=='normal' and w.issuer.phase=='HELD',which
        assert not w.child.stdin.getvalue() and w.tally['pairMessagesWritten']==0
    w=build()
    w.rum=dict(n='N',h='H',issuer='js',top='82',born=__import__('time').monotonic())
    commands(w,'lateDestroy')
    w.issuer.attest();w.rum_settled=lambda:True
    try:w.issuer.close();raise AssertionError('destroyed world accepted')
    except Stop:pass
    w=build()
    w.rum=dict(n='N',h='H',issuer='js',top='82',born=__import__('time').monotonic())
    w.issuer.phase='SOURCE'
    try:w.issuer.command('Debugger.getScriptSource',{'scriptId':'different'});raise AssertionError('wrong command')
    except Stop:pass
    assert not w.child.stdin.getvalue()
    print(json.dumps(dict(commandRejected=1,lateDestroyRejected=1,valid=1,rejected=len(failures),transportOperations=0,mode='MODELED_CONTEXT_AND_SOURCE')))

"""Fixed synthetic evidence. No service, network or official job started."""
import subprocess,sys,unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from ink_exit import Watch,UNIT,client_args,client_labels,query,accepted_exit
KEY='2'*32
ROOT='/tmp/pb-private-root-abcd1234/tree'
def row(message):
    return dict(MESSAGE=message,_PID='123',_UID='0',_EXE='/usr/bin/systemd-run',PRIORITY='6')
def query_unit(**kw):
    props=dict(Id=UNIT,RootDirectory=ROOT,InvocationID=KEY,ActiveState='inactive',SubState='dead',LoadState='loaded',Result='success',ExecMainCode='1',ExecMainStatus='0',Job='')
    props.update(kw)
    data='\n'.join(k+'='+v for k,v in props.items()).encode()
    with patch('ink_exit.subprocess.run',return_value=subprocess.CompletedProcess([],0,data)):
        return query(ROOT,KEY)[0]
class ExitTests(unittest.TestCase):
    def test_launcher_only(self):
        argv=['/usr/bin/sudo','-n','--','/usr/bin/systemd-run','--system','--quiet','--pipe','--wait','--collect','--unit='+UNIT,'--property=PrivateNetwork=yes','/canary','--chrome']
        got=client_args(argv)
        self.assertEqual([x for x in got if x!='SYSTEMD_LOG_TARGET=journal'],[x for x in argv if x!='--quiet'])
        self.assertEqual(got[:5],['/usr/bin/sudo','-n','SYSTEMD_LOG_TARGET=journal','--','/usr/bin/systemd-run'])
        self.assertEqual(got[got.index('--')+1:],[x for x in argv[3:] if x!='--quiet'])
        with self.assertRaises(ValueError):client_args(argv[:-1])
    def test_bind_from_launch_arguments(self):
        prop='--property=RootDirectory='
        args=['/usr/bin/sudo','-n','--','/usr/bin/systemd-run','--system','--quiet','--pipe','--wait','--collect','--unit='+UNIT]
        for roots,valid in [([ROOT],True),([],False),([ROOT,ROOT],False),(['/tmp/other'],False)]:
            with self.subTest(roots=roots), patch('ink_exit.query',return_value=('BOUND',KEY)) as read, patch('ink_exit.client_pid',return_value=123):
                launch=SimpleNamespace(args=client_args(args+[prop+r for r in roots]+['/canary','--chrome']))
                watch=Watch()
                watch.bind_observer(launch)
                if valid:
                    read.assert_called_once_with(ROOT,None)
                    self.assertEqual((watch.binding,watch.key,watch.pid),('BOUND',KEY,123))
                else:
                    read.assert_not_called()
                    self.assertEqual((watch.binding,watch.key,watch.pid),('UNIT_UNOBSERVED',None,None))

    def test_manager(self):
        for kv,want in [({},'INACTIVE_SUCCESS_ZERO'),({'LoadState':'not-found'},'COLLECTED'),({'InvocationID':'f'*32},'UNBOUND'),({'RootDirectory':'/tmp/other'},'UNBOUND'),({'Result':'timeout'},'UNIT_TIMEOUT'),({'ExecMainStatus':'1'},'FINAL_FAILURE'),({'ActiveState':'deactivating'},'MAIN_ZERO')]:
            with self.subTest(want=want):self.assertEqual(query_unit(**kv),want)
    def test_launcher(self):
        logs=[row('Running as unit: '+UNIT+'; invocation ID: '+KEY),row('Finished with result: success')]
        for records,want in [(logs,'CLIENT_CLEAN'),(logs[:1],'CLIENT_UNCONFIRMED'),([],'CLIENT_UNOBSERVED'),(logs+[row('Failed to query unit state: error')],'CLIENT_UNIT_QUERY_ERROR'),([dict(logs[0],_UID='1')]+logs[1:],'CLIENT_UNBOUND'),([row('Running as unit: '+UNIT+'; invocation ID: '+'3'*32),logs[1]],'CLIENT_UNCONFIRMED')]:
            with self.subTest(want=want):self.assertEqual(client_labels(records,123,KEY),want)
    def test_full_gate(self):
        ok=dict(binding='BOUND',sameInvocation=True,live='INACTIVE_SUCCESS_ZERO',client='CLIENT_CLEAN',managerRecord='DEACTIVATED_SUCCESS',waitStatus=0,waitTimedOut=False,waitStartMs=4,waitEndMs=5,ink=True,unitCollected=True,rootRemoved=True,closeAck=True,closeEof=True)
        self.assertTrue(accepted_exit(ok))
        for k,v in dict(binding='UNIT_UNOBSERVED',sameInvocation=False,live='COLLECTED',client='CLIENT_UNIT_QUERY_ERROR',managerRecord='ABSENT',waitStatus=1,waitTimedOut=True,waitStartMs=6,waitEndMs=None,ink=False,unitCollected=False,rootRemoved=False,closeAck=False,closeEof=False).items():
            with self.subTest(k=k):self.assertFalse(accepted_exit({**ok,k:v}))
if __name__=='__main__':unittest.main()

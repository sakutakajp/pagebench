"""Restore the reviewed worker and verify the original candidate commit content and tree."""
import importlib.util
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('previous_worker',HERE.parent/'review202/source.py')
previous=importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
require,git=previous.require,previous.git
CANDIDATE='9f5756b82c5cc961db0c86ed5e9dd8a19e6a4a37'
TREE='d3eb610a207b32d978665c04a44ac9bca2126f2c'
def source_check(active):
    if not active:return previous.source_check(False)
    raw=(HERE/'candidate.commit').read_bytes()
    require(git('hash-object','-t','commit','--stdin',data=raw)==CANDIDATE and raw.splitlines()[0]==('tree '+TREE).encode(),'CANDIDATE')
    require(git('rev-parse','HEAD')==previous.PAYLOAD and git('write-tree')==TREE and not git('diff','--name-only') and not git('ls-files','--others','--exclude-standard'),'SOURCE')
if __name__=='__main__':
    if sys.argv[1:]==['restore']:previous.restore()
    elif sys.argv[1:]==['activate']:
        previous.activate()
        git('apply','--index','--whitespace=nowarn','-',data=(HERE/'candidate.patch').read_bytes())
        source_check(True)
    else:sys.exit(2)

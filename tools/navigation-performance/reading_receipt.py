"""Verify a downloaded original ZIP against independent official metadata and the terminal row."""
import io
import re
import stat
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parent/'sitemap-series'))
from reading_result import reading_binding, project
from campaign import checked, digest, WORKFLOW
from runner import data
from store import parse
from release import BRANCH, PARENT, SERIES

NAMESPACE = 'pagebench-staging-sitemap-reading197-v1'
MEMBER = '197-reading.json'

def validate_member(packet, binding):
    checked(isinstance(packet,dict) and set(packet)=={'audit','reading'}, 'MEMBER')
    record, reading = packet['audit'], packet['reading']
    checked(data(record['binding'])==data(binding), 'BINDING')
    view = dict(series=SERIES, finalEvidence=reading['finalEvidence'], visual='UNVERIFIED', interaction='NOT_VERIFIED_LIVE')
    expected = project(binding,record,view,reading['retirement'],reading['unitEvidence'])
    checked(data(reading)==data(expected),'READING')
    return expected

def terminal(reading, body):
    return dict(index=197,run=reading['run'],head=reading['head'],memberSha=digest(body),memberBytes=len(body),
                score=reading['performanceReading']['score'],finalEvidence=reading['finalEvidence'],
                finalVisual='UNVERIFIED',verifiedCoverage=False)

def official(blob, meta, log, reviewed_head):
    # Inputs are the connector's original bytes, run/job/step/artifact facts and terminal log projection.
    root = HERE.parents[1]
    identity = subprocess.check_output(['git','show','-s','--format=%H %P','HEAD'],cwd=root,text=True).strip()
    checked(re.fullmatch('[0-9a-f]{40}',reviewed_head) and identity==reviewed_head+' '+PARENT,'HEAD')
    subprocess.run(['git','-c','gpg.format=ssh','-c','gpg.ssh.allowedSignersFile='+str(HERE/'reading197.signers'),
                    'verify-commit','HEAD'],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
    fixed=dict(namespace=NAMESPACE,repoId=1461221435,repo='sakutakajp/pagebench',attempt=1,event='push',
               ref='refs/heads/'+BRANCH,workflow=WORKFLOW,parent=PARENT,sha=reviewed_head,jobName='staging',
               conclusion='success',steps=dict.fromkeys(('native','physical','jit','pilot','publish'),'success'))
    checked(set(meta)==set(fixed)|{'run','job','id','size','digest'} and
            data({k:meta[k] for k in fixed})==data(fixed),'METADATA')
    checked(all(isinstance(meta[k],str) and re.fullmatch('[1-9][0-9]{0,14}',meta[k]) for k in ('run','job','id')),'IDENTITY')
    checked(type(meta['size']) is int and 0<len(blob)==meta['size']<=32768 and digest(blob)==meta['digest'],'ZIP')
    with ZipFile(io.BytesIO(blob)) as archive:
        checked(archive.namelist()==[MEMBER], 'ARCHIVE_MEMBERS')
        info=archive.infolist()[0]
        checked(0<info.file_size<=16384 and not info.flag_bits&1 and
                info.compress_type in (ZIP_STORED,ZIP_DEFLATED) and
                stat.S_IFMT(info.external_attr>>16) in (0,stat.S_IFREG),'ARCHIVE_MEMBER')
        body=archive.read(info)
    packet=parse(body)
    checked(len(body)==info.file_size and data(packet)==body,'CANONICAL')
    reading=validate_member(packet,reading_binding(197,meta['run'],reviewed_head))
    checked(data(terminal(reading,body))==data(log),'TERMINAL')
    return reading

if __name__=='__main__':
    try:
        archive,metadata,log,head=sys.argv[1:]
        checked(Path(archive).stat().st_size<=32768,'ZIP')
        print(data(official(Path(archive).read_bytes(),parse(Path(metadata).read_bytes()),
                            parse(Path(log).read_bytes()),head)).decode())
    except Exception:
        sys.exit('RECEIPT_REJECTED')

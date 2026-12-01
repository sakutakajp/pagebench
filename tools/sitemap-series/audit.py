"""Offline report-boundary contract. The caller supplies trusted, independent run metadata.
There is no code here to obtain that metadata, run Chrome, or release a writer."""
from dataclasses import dataclass
from io import BytesIO
import json
import math
from pathlib import Path
import re
import zipfile
from ledger import need, HERE
from manifest import digest, serialized

HEADING_PIN='ad0d042df225bd24527f78c56379d04e37dd9055397314f403b8504d3d4fbf17'
GATES={'originalTrace','orderedNetworkLog','nativeControls','sameJobJit','ownedTopDocument',
       'exactDocument200','validFontEvidence','allDenialsAccounted','naturalPrefetch',
       'allOperationsTerminal','zeroDirectEgress','retirementReadback','physicalCleanup'}

@dataclass(frozen=True)
class Member:
    raw: bytes
    member: str
    artifact_id: str
    zip_sha256: str
    member_sha256: str

def unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,'DUPLICATE_JSON')
        d[k]=v
    return d

def checked_member(blob,official,b,expected_sha):
    need(type(blob) is bytes and len(blob)<=524288 and type(expected_sha) is str and
         re.fullmatch(r'[0-9a-f]{40}',expected_sha),'ARCHIVE')
    need(official['repo']==1461221435 and official['head']==expected_sha and official['run']==b['run'] and
         type(official['runAttempt']) is int and official['runAttempt']==1 and
         official['jobConclusion']=='success' and official['workflowGatesPassed'] is True and
         official['namespace']=='pagebench-staging-sitemap-template-v1' and
         official['zipSha256']==digest(blob),'OFFICIAL')
    need(all(type(official[x]) is str and re.fullmatch(r'[1-9][0-9]{0,19}',official[x])
             for x in ('job','artifactId')),'PROVENANCE')
    want=f"results/{b['index']:03d}-{b['attempt']}.json"
    with zipfile.ZipFile(BytesIO(blob)) as z:
        members=z.infolist();names=[m.filename for m in members]
        need(1<=len(names)<=15 and len(set(names))==len(names) and want in names,'MEMBERS')
        for m in members:
            match=re.fullmatch(r'results/(\d{3})-([12])\.json',m.filename,re.ASCII)
            need(match and 0<=int(match[1])<213 and int(match[1])//15==b['index']//15
                 and m.file_size<=16384 and not m.flag_bits&1 and m.compress_type in (0,8),'MEMBER_SCOPE')
        raw=z.read(want)
    r=json.loads(raw,object_pairs_hook=unique)
    need(set(r)=={'binding','head','job','runAttempt','score','metrics','gateEvidence','sourceHeading',
                  'renderedHeading','deliveredHeading','originalTraceSha256','orderedNetworkLogSha256',
                  'operations','terminalOperations','peakOperations','observations','renderedH1Count','visibleH1'},'REPORT_SCHEMA')
    need(r['binding']==b and r['head']==expected_sha and r['job']==official['job'] and type(r['runAttempt']) is int and r['runAttempt']==1,'REPORT_PROVENANCE')
    need(type(r['score']) is int and 0<=r['score']<=100,'SCORE')
    need(set(r['metrics'])=={'lcpMs','fcpMs','siMs','tbtMs','cls'} and
         all(type(v) in (float,int) and math.isfinite(v) and v>=0 for v in r['metrics'].values()),'METRICS')
    need(set(r['gateEvidence'])==GATES and all(v is True for v in r['gateEvidence'].values()),'GATES')
    hbytes=(HERE/'plans/headings.json').read_bytes();need(digest(hbytes)==HEADING_PIN,'SOURCE_PIN')
    h=json.loads(hbytes)['records'][b['index']]['heading_sha256']
    need(r['sourceHeading']==r['renderedHeading']==r['deliveredHeading']==h and
         type(r['renderedH1Count']) is int and r['renderedH1Count']==1 and r['visibleH1'] is True,'PAGE_WITNESS')
    need(all(type(r[k]) is int for k in ('operations','terminalOperations','peakOperations','observations')) and
         1<=r['operations']==r['terminalOperations']<=r['observations']<=400 and
         1<=r['peakOperations']<=min(6,r['operations']),'NETWORK_LIMITS')
    need(all(type(r[k]) is str and re.fullmatch('[0-9a-f]{64}',r[k]) for k in ('originalTraceSha256','orderedNetworkLogSha256')),'TRACE_PROVENANCE')
    return Member(raw,want,official['artifactId'],digest(blob),digest(raw))

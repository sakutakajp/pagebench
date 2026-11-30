from pathlib import Path
import sys
import json
import runpy
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import producer
from safe_headers import select_headers,PathLabels,unique_members
from runtime import Stop
from authority import require

def check():
    origin='https://staging.hirameki.dev'
    for data,expected in [
        ({'Accept':'one','aCcepT':'two'},'HEADER_DUPLICATE'),
        ({'X-Omitted':'one','x-omitted':'two'},'HEADER_DUPLICATE'),
        ({'X-Omitted':'bad\nprivate'},'HEADER_SYNTAX'),
        ({'X-Omitted\r':'private'},'HEADER_SYNTAX'),
        ({'Host':'private.invalid'},'HEADER_AUTHORITY'),
        ({'Proxy-Authorization':'private'},'CREDENTIAL'),
        ({'cookie':'private'},'CREDENTIAL')]:
        try:select_headers(data,origin+'/ja/')
        except ValueError as e:assert str(e)==expected
        else:raise AssertionError(expected)
    assert select_headers({'Accept':'version-dependent','Sec-CH-UA':'model','Referer':'','Origin':origin},origin)=={'referer':'','origin':origin}
    try:json.loads('{"cookie":"a","cookie":"b"}',object_pairs_hook=unique_members)
    except Stop:pass
    else:raise AssertionError('duplicate member')
    labels=PathLabels()
    for url in [None,'https://private.invalid/hidden?q=private','https://user:private@staging.hirameki.dev/x']:
        assert labels.label(url)=={'pathRef':'UNKNOWN'}
    a=labels.label(origin+'/ja/');b=labels.label(origin+'/_nuxt/private-name?q=private')
    assert a=={'publicPath':'/ja/','pathRef':'P001'} and b=={'pathRef':'P002'} and b==labels.label(origin+'/_nuxt/private-name?q=other')
    # Use the actual closed collector and private socket source. The synthetic trace
    # must still be rejected by the pinned auditor after projection and positive EOF.
    model=runpy.run_path(str(HERE.parent/'blank-css/controls.py'))
    service=producer.service;result={};roles=iter(('PROBE','MEASURE'))
    def exercise(row):
        role=next(roles);row.update(inside_boundary=True,binary='modeled')
        model['drive'](service.Wire,row,role,'normal')
        row.update(unit_collected=True,root_removed=True,unit_exit='CLEAN')
    try:
        with patch.object(service,'exercise',exercise):producer.closed.collector.collect(result)
    except Stop as e:require(str(e)=='TRACE_BIND','HEADER_COVERAGE')
    else:raise AssertionError('modeled trace accepted')
    r=result['measurement']
    assert r['headerProjection']=={'pairs':5,'marked':1} and r['source_closed'] and r['shutdown']['eof']
    print(json.dumps({'passed':True,'modeledPairs':5,'marked':1,'terminal':'TRACE_BIND','realPrivateSource':True,'wire':'MODELED_CDP'}))
if __name__=='__main__':check()

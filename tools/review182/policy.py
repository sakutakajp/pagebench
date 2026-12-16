"""Read-only evidence shared by the launcher, hosted worker and independent receiver."""
from datetime import datetime
import json
from pathlib import Path
import hashlib
import subprocess
import re
import sys
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parent / 'closed-exit-once'))
from source import require

REPO = 'sakutakajp/pagebench'
REPO_ID = 1461221435
OWNER = 316584704
WORKFLOW = 446474736
PATH = '.github/workflows/pagebench-campaign-v1.yml'
BASE = '6f7d2b3bc7f257062de84055b20606a528554b57'
SERIES = 'STAGING_BROKERED_MOBILE_SITEMAP_STABLE_107_V2'
PLAN = '5df89e043b1a6dc5d3014dcfff5c72fd1d4932953c280c9ee90855dd2d0b6600'
BINARY = 'bc039eee5ef2b9e0314c9c3b04732d3aa8aef033869601542dceb96af71c87f5'
LEGACY = 'diag/sitemap-ja-random-directory-179-once-20261209'
PRIOR_PREFIX = LEGACY+'/fixed-'
DICE = 'diag/sitemap-ja-random-dice-181-once-20261209'
COIN = 'diag/sitemap-ja-random-coin-180-once-20261209'
REGEXP = 'diag/sitemap-ja-regexp-182-once-20261209'
DIAGNOSTIC = 'diag/closed-native-exits-once-20261209'
OBS_REGEXP = 'diag/sitemap-ja-regexp-182-observed-once-20261209'
NOTICE = 'diag/closed-notice-200-once-20261209'
PREVIOUS_198 = 'diag/sitemap-ja-remaining-198-once-20261210'
PREVIOUS_VIEWPORT = 'diag/sitemap-ja-remaining-198-viewport-once-20261210'
PREVIOUS_POINT = 'diag/sitemap-ja-remaining-198-point-once-20261210'
KANA='diag/sitemap-ja-kana-202-once-20261210'
FIRST_CROP='diag/closed-readability-198-once-20261210'
PILLOW='diag/closed-readability-198-pillow-once-20261210'
INPUT_PAINT='diag/sitemap-ja-regexp-182-input-paint-once-20261210'
AXES_FIRST='diag/sitemap-axes-regexp-182-once-20261210'
NAV_FIRST='diag/sitemap-axes-regexp-182-nav-once-20261210'
HISTORY_FIRST='diag/closed-navigation-history-five-once-20261210'
HISTORY_21='diag/sitemap-axes-regexp-182-history-once-20261210'
PAIR_22='diag/sitemap-axes-regexp-182-two-commits-once-20261210'
PAINT_23='diag/sitemap-axes-regexp-182-paint-once-20261210'
CURRENT_24='diag/sitemap-axes-regexp-182-current-once-20261210'
INK='diag/closed-ink-exit-once-20261210'
QUEUE_25='diag/sitemap-axes-regexp-182-queue-final-once-20261210'
ORDERED_31='diag/closed-navigation-ref-once-20261210'
WAIT32='diag/closed-navigation-wait-once-20261216'
OLD = ('diag/pagebench-series-v3',WAIT32,ORDERED_31,QUEUE_25,INK,CURRENT_24,PAINT_23,PAIR_22,HISTORY_21,HISTORY_FIRST,NAV_FIRST,AXES_FIRST,INPUT_PAINT,PILLOW,FIRST_CROP,KANA,PREVIOUS_POINT,PREVIOUS_VIEWPORT,PREVIOUS_198,NOTICE,OBS_REGEXP,DIAGNOSTIC,REGEXP,COIN,DICE,LEGACY,'control/sitemap-182','control/sitemap-180','control/sitemap-181','control/sitemap-179-github-once-v1',
       'control/sitemap-179-single-review-v2','control/sitemap-179-preauthorized-v3','control/sitemap-campaign-worker-v1')
BRANCH_PREFIX = OLD[0]+'/fixed-'
# Most recent first, all terminal.
PREVIOUS=dict(head='f97fb65c00b0c5b9fcd17a18e08a9fc060d7552a',tree='b861098f39cef74124ed8d0edafa0a21fb1cb437',number=33)
DICE_PILOT=dict(head='65c6660d56a2790bf067a0ecd0ca6dd37b236246',tree='2b1fe36b8bf9ad3f7d51a59b967e3ea9afeadba1',number=34)
DISCOUNT_PILOT=dict(head='9323e9e04f0b5cb41622bfe05c1c5a25a04b181b',tree='5b8d2162c2de55da434167cb222f481f8ea77141',number=35)
ROUTES=((62, 'https://staging.hirameki.dev/ja/kaomoji/cat/'), (63, 'https://staging.hirameki.dev/ja/kaomoji/chin/'), (64, 'https://staging.hirameki.dev/ja/kaomoji/clap/'))
SERIAL_37={'head': '9994045c0f0aa422b0c41d3336d1c23db2749aec', 'tree': '008672d1e49740ea3e1cad4cfa3736905a634368', 'number': 37}
SERIAL_38={'head': 'cbebfeffeeedad40296ded306ec8d587c1b9546c', 'tree': 'ee127911f9c3c346a6c132e921a0acd985dd8e55', 'number': 38}
SERIAL_39={'head': '953e20dc3ef4d26e4a869a25be006226afbeb215', 'tree': '69058281ff0951cafd87a0fb8255762e28eaf444', 'number': 39}
SERIAL_40={'head': 'd586bd8b66e62301bb77e71b944ecfa8274e032d', 'tree': '8a743715f825257213235281db62c10913e4f008', 'number': 40}
SERIAL_42={'head': 'a1f4ae36771279b9eb6d5307877542b07e56ac5a', 'tree': 'ccbfbc7f71e89330afdb0b5ffd2b139eb624bbee', 'number': 42}
SERIAL=((49795390520,SERIAL_37,((164, 16997658998, '1fe777527350b292339f1261c77d063bf7e1bf556001a65b5ef4f551e0efedcd'), (169, 16997259221, 'c8fe82199d2b3ecf1a1114eab325f6661692d5547cb90acac804b5d98b8eafd7'))),(49799803380,SERIAL_38,((165, 17001445020, 'edd8e2f7fb873e8103ec4663525d7a9820612aa8c0c7f1811d3284c5cbf06438'), (167, 17001355198, '32419997a1c9b4fdf6af996ba3acbf690acf91ba9fd8ad952c7df8b729c6cd0c'), (168, 17000622174, '05227d955b724494adc9fa562a42f365d56e81248db033158d4afb0db8b86060'))),(49804524143,SERIAL_39,((171, 17004288034, '7a16e2dad86d4f70631d5cdd381439cb07d183bd1a7da3e7fb3dbd80d7e80a14'),)),(49808588135,SERIAL_40,((52, 17005942211, '653f3e73b15830cb4aaddbf5fca3a71bce19b8fc63acc0999fcc1a6938494a1b'), (54, 17005514891, '68317ff7441a2dd077512126e482b1b7a1fdd66cbae94c2bc55aa668aa695243'), (56, 17006901560, '8ce4878fb104c1f84a44f21909ce8dcf39437fcc0839d349dae8557778582c02'))),(49817499178,SERIAL_42,((58, 17010381483, 'f0e38265548be496e8ca2ad57af9697f07d04f7af473fabc601d7c9797cf69b9'), (59, 17008319888, 'bc240d7bf2f72f3703a0f08c561d563a8f6e3b94b8e54148be945fd0db020f22'), (61, 17010321658, '15dfb397199864130dcde5466a0745408e6d79fb4f1b3084216d8a0d13077df5'))),)
PERCENT_PILOT=dict(head='9ca89676073e6fd417c90856a176a041d2aacd37',tree='65956c1d7e45c63f17e028e361f115ed93cce396',number=36)

# This release consumed a workflow but issued no JIT grant, visited no page and produced no archive.
PRECHECK_41={'head': 'b40a15924e5d2708cdb241d289e0ca219509cecd', 'tree': '6377183c930c4b38b68b83e282d7aba9976989d8', 'number': 41}
PRIOR_STEPS_41=[('Set up job', 'success'), ('Run actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683', 'success'), ('Check campaign authorization', 'success'), ('Run actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683', 'success'), ('Restore the reviewed worker payload', 'success'), ('Prepare signed fixed browser outside the measurement root', 'success'), ('Closed local controls', 'success'), ('Private mount controls', 'success'), ('Root-relative mount controls', 'success'), ('Set up exact controller Node', 'success'), ('Install pinned Lighthouse on the controller', 'success'), ('Verify closed broker controls', 'success'), ('Single-page controls', 'success'), ('Offline Lighthouse and trace controls', 'success'), ('Terminal notification controls', 'success'), ('Revoked target projection controls', 'success'), ('Context retirement controls', 'success'), ('Exact pause correlation controls', 'success'), ('Blank-page font controls', 'success'), ('Staging contract controls', 'success'), ('Attach the reviewed admission check', 'success'), ('Regexp initial display controls', 'success'), ('Independent document and speed controls', 'success'), ('Closed exit observation controls', 'success'), ('Marker-free navigation controls', 'success'), ('Isolated navigation and current document controls', 'failure'), ('Native closed proof', 'skipped'), ('Consume campaign admission', 'skipped'), ('Measure the exact staging shard sequentially', 'skipped'), ('Publish bounded pilot coverage and individual sealed reports 58', 'skipped'), ('Publish bounded pilot coverage and individual sealed reports 59', 'skipped'), ('Publish bounded pilot coverage and individual sealed reports 61', 'skipped'), ('Post Set up exact controller Node', 'skipped'), ('Post Run actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683', 'success'), ('Post Run actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683', 'success'), ('Complete job', 'success')]

def unstarted_41(api):
    prior=49813408734
    group=api(f'actions/runs/{prior}/attempts/1/jobs?per_page=100')
    require(group['total_count']==len(group['jobs'])==1,'PRIOR_JOB')
    j=group['jobs'][0]
    require(j['id']==153476221883 and j['run_id']==prior and j['run_attempt']==1
            and j['head_sha']==PRECHECK_41['head'] and j['name']=='staging'
            and j['status']=='completed' and j['conclusion']=='failure' and
            [(s['name'],s['conclusion']) for s in j['steps']]==PRIOR_STEPS_41,'PRIOR_NOT_SKIPPED')
    data=api(f'actions/runs/{prior}/artifacts?per_page=100')
    require(data['total_count']==len(data['artifacts'])==0,'PRIOR_ARCHIVE')
    require(api('git/commits/'+PRECHECK_41['head'])['tree']['sha']==PRECHECK_41['tree'],'PRIOR_TREE')

PRIOR_RUNS = (
    (49817499178,SERIAL_42["head"],42,BRANCH_PREFIX),
    (49813408734,PRECHECK_41["head"],41,BRANCH_PREFIX),
    (49808588135,SERIAL_40["head"],40,BRANCH_PREFIX),
    (49804524143,SERIAL_39["head"],39,BRANCH_PREFIX),
    (49799803380,SERIAL_38["head"],38,BRANCH_PREFIX),
    (49795390520,SERIAL_37["head"],37,BRANCH_PREFIX),
    (49791162847,PERCENT_PILOT['head'],36,BRANCH_PREFIX),
    (49787229742,DISCOUNT_PILOT['head'],35,BRANCH_PREFIX),
    (49783074037,DICE_PILOT['head'],34,BRANCH_PREFIX),
    (49779385525,PREVIOUS['head'],33,BRANCH_PREFIX),
    (49762607129,"a2a6b4f5615184be979cd7ac40bd093727e6db86",32,WAIT32+"/fixed-"),
    (48580228340,"5e85dc7e6a04b66e1b3b30e93ff3c4f042d964ac",31,ORDERED_31+"/fixed-"),
    (48575657740,"c85a7ab17420ab228cfc7ea587ffb288997e44b6",30,QUEUE_25+"/fixed-"),
    (48574009759,"29df7c5711c1a152f4a3802bba18d6e33ec344df",29,INK+"/fixed-"),
    (48570683929,"c1d18388de7b1b8b13c83baf196a17435afc1664",28,INK+"/fixed-"),
    (48568536453,"0bb782ea4e8a1ab1b04a466e27c1aaecbd4a0075",27,INK+"/fixed-"),
    (48567262729,"576a2531cc20af2fa74350a99ea21f8144398346",26,INK+"/fixed-"),
    (48562238455,"00d59d43885cc928864a4b78b4879b5c0517ce88",25,QUEUE_25+"/fixed-"),
    (48559177180,"92ed358ca8a6971dc53298d374fc57526a81d3a3",24,CURRENT_24+"/fixed-"),
    (48555571016,"cbea4b5258d47b276843f2a795c873e196ac7062",23,PAINT_23+"/fixed-"),
    (48552727007,"73496d1e5fc64c6ebdc47d40481392beeeb6d62c",22,PAIR_22+"/fixed-"),
    (48550441232,"2ad354d4a674d8571cc719c707bbf657a9a79768",21,HISTORY_21+"/fixed-"),
    (48547267739,"72dbc85359c23bb9e2afac24fdd6483f60db301b",20,HISTORY_FIRST+"/fixed-"),
    (48542004102,"4736e26e56416f220a19e683d9a56fa60651806e",19,NAV_FIRST+"/fixed-"),
    (48538867619,"f5abe7cd1beea039174ef4318ec886a64c8915aa",18,AXES_FIRST+"/fixed-"),
    (48533510819,"ef143aa9f274090285b58345e5a7f4398afcaacb",17,INPUT_PAINT+"/fixed-"),
    (48529154355,"68cc2795a58044fa9b95a1aa04949e3841100f60",16,PILLOW+"/fixed-"),
    (48527010084,"49910356039b513f853d6373166bfdb15c3682bb",15,FIRST_CROP+"/fixed-"),
    (48522489373,"77166cb2c8da82a6cdd179438871b5a4edf0b7f3",14,KANA+"/fixed-"),
    (48519721499,'3ecd5595c42687499b80450e30562be42347ac26',13,PREVIOUS_POINT+'/fixed-'),
    (48516510872,'4eb7771d82e99ba316f1719d099acbb948115ce9',12,PREVIOUS_VIEWPORT+'/fixed-'),
    (48513581965,'074e5192083368a709723b7dade80566b3a983c9',11,PREVIOUS_198+'/fixed-'),
    (48290955080,'3bc796b971b9d85e84be0f77fd25259df9d828ae',10,NOTICE+'/fixed-'),
    (48280999021,'e25ccfe73c2a7aeb330ccdd114e76c3f20834a87',9,OBS_REGEXP+'/fixed-'),
    (48278909343,'d7539641e736d6fb623ea9e0205c88d278f6146c',8,DIAGNOSTIC+'/fixed-'),
    (48275517629,'0e618c15d873d58cc3a1bd1f8b20e2fe292e95b2',7,REGEXP+'/fixed-'),
    (48270755304,'bd8e13fabcc95b84b780dc743ae38139e9cc9a64',6,COIN+'/fixed-'),
    (48266483568,'b884c065d76c2d765f7d8c05e5ecf94e7da3b211',5,DICE+'/fixed-'),
    (48263463328,'e677a4062470dd5f2cf166cc7cb05c34b6982492',4,DICE+'/fixed-'),
    (48261100287,'b7c8083bbe4f2566a5166e7bfe7f4da794dcdf76',3,PRIOR_PREFIX),
    (48259076767,'5b36e90b7d4ffea4496d948d2adb50ee911fb646',2,PRIOR_PREFIX),
    (48254992302,'32ef4a461b862930a2cf31feb3913807e04c8d61',1,PRIOR_PREFIX),
)
VALID_FROM = '2026-12-16T10:14:04Z'
EXPIRY = '2026-12-23T10:14:04Z'
START = '2026-12-01T13:58:52Z'
SPENT = frozenset(json.loads((HERE/'consumed.json').read_bytes()))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def positive(n):
    return type(n) is int and 0 < n < 10**16


def instant(value):
    d = datetime.fromisoformat(value.replace('Z','+00:00'))
    require(d.utcoffset() is not None, 'TIMESTAMP')
    return d.timestamp()


def repo(row):
    return row.get('id') == REPO_ID and row.get('full_name') == REPO


class Redirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        raise ValueError('REDIRECT')


class GitHub:
    def __init__(self,token):
        require(bool(token),'NO_CREDENTIAL')
        self.token = token
        self.http = build_opener(Redirect())

    def __call__(self,path):
        require(path and not path.startswith('/') and '..' not in path,'API_PATH')
        url = 'https://api.github.com/repos/'+REPO+'/'+path
        req = Request(url, headers={'Authorization':'Bearer '+self.token,
            'X-GitHub-Api-Version':'2026-03-10','Accept':'application/vnd.github+json'})
        try:
            with self.http.open(req,timeout=12) as res:
                require(res.status==200 and res.geturl()==url,'API_PAGE')
                data=res.read(4_000_001)
                require(len(data)<=4_000_000,'API_SIZE')
                return paged(path,json.loads(data),'rel="next"' in res.headers.get('Link',''))
        except HTTPError as err:
            if err.code==404 and path in ['git/ref/heads/'+name for name in OLD]:
                return None
            raise


HISTORY_PATH='actions/runs?created=%3E%3D'+START+'&per_page=100'
LANE_PATH=f'actions/workflows/{WORKFLOW}/runs?per_page=100'

def paged(path,data,more):
    if path.split('&page=')[0] in (HISTORY_PATH,LANE_PATH):
        require('_more' not in data,'UNEXPECTED_PAGE')
        return dict(data,_more=more)
    require(not more,'API_PAGE')
    return data

def scan(api,path):
    require(path in (HISTORY_PATH,LANE_PATH),'PAGE_PATH')
    rows=[]
    total=None
    for n in range(1,4):
        r=api(path if n==1 else path+'&page='+str(n))
        if total is None:total=r['total_count']
        require(type(total) is int and 0<total<=300 and total==r['total_count'] and
                len(r['workflow_runs'])==min(100,total-len(rows)) and
                r.get('_more',False) is (total>100*n),'PAGE_COUNT')
        rows.extend(r['workflow_runs'])
        if len(rows)==total:break
    require(len({r['id'] for r in rows})==len(rows)==total,'PAGE_DUPLICATE')
    return dict(total_count=total,workflow_runs=rows)

def history_pages(api,path):
    first=scan(api,path)
    def signature(h):return [(r['id'],r['run_attempt'],r['status'],r.get('conclusion')) for r in h['workflow_runs']]
    require(signature(first)==signature(scan(api,path)),'PAGE_CHANGED')
    return first

def allocation(api, run=None):
    for name in OLD:
        require(api('git/ref/heads/'+name) is None,'OLD_REF')
    for prefix in ('tags/pagebench-claims/ja-stable107-202-first','tags/pagebench-claims/ja-stable107-198-first','tags/pagebench-claims/ja-stable107-182-first','tags/pagebench-claims/ja-stable107-180-first','tags/pagebench-claims/ja-stable107-181-first','heads/claims/sitemap-campaign-v1/','tags/pagebench-claims/ja-stable107-179-first'):
        require(api('git/matching-refs/'+prefix)==[],'OLD_RESERVATION')
    history=history_pages(api,HISTORY_PATH)
    rows=history['workflow_runs']
    expected=SPENT if run is None else SPENT|{run}
    require(len(SPENT)==89 and all(r in SPENT for r,_,_,_ in PRIOR_RUNS) and run not in SPENT and len(expected)<=300 and len(SPENT)-79<100 and history['total_count']==len(rows)==len(expected)
            and {r['id'] for r in rows}==expected and all(r['run_attempt']==1 and
            (r['id']==run or r['status']=='completed') for r in rows),'CAMPAIGN_OR_CONCURRENT_RUN')
    wf=api('actions/workflows/'+str(WORKFLOW))
    require((wf['id'],wf['path'],wf['state'])==(WORKFLOW,PATH,'active'),'WORKFLOW')
    lane=history_pages(api,LANE_PATH)
    for prior_id,prior_head,number,prefix in PRIOR_RUNS:
        prior=api(f'actions/runs/{prior_id}')
        require(prior['id']==prior_id and prior['workflow_id']==WORKFLOW and prior['path']==PATH and
                repo(prior['repository']) and repo(prior['head_repository']) and prior['head_sha']==prior_head and
                prior['head_branch']==prefix+prior_head and prior['event']=='push' and
                prior['run_attempt']==1 and prior['run_number']==number and prior['status']=='completed' and
                prior['conclusion']==('success' if prior_id in (48266483568,48278909343,48290955080,48529154355,49787229742,49791162847,49795390520,49799803380,49804524143,49808588135,49817499178) else 'failure'),'PRIOR_RUN')
    for previous,release,_,artifact,digest in PILOTS:
        rows=api(f'actions/runs/{previous}/artifacts?per_page=100')
        require(rows['total_count']==len(rows['artifacts'])==1,'PILOT_ARCHIVE')
        item=rows['artifacts'][0]
        require(item['id']==artifact and item['digest']=='sha256:'+digest and not item['expired']
                and item['name']=='pagebench-staging-speed213-v3' and item['workflow_run']['id']==previous
                and item['workflow_run']['head_sha']==release['head'],'PILOT_IDENTITY')
    for previous,release,items in SERIAL:
        data=api(f'actions/runs/{previous}/artifacts?per_page=100')
        require(data['total_count']==len(data['artifacts'])==len(items),'SERIAL_ARCHIVE')
        for ix,aid,digest in items:
            matching=[a for a in data['artifacts'] if a['id']==aid]
            require(len(matching)==1,'SERIAL_ARTIFACT')
            a=matching[0]
            require(a['name']=='pagebench-staging-speed213-v3-'+str(ix) and not a['expired'] and
                    a['digest']=='sha256:'+digest and a['workflow_run']['id']==previous and
                    a['workflow_run']['head_sha']==release['head'],'SERIAL_IDENTITY')
    unstarted_41(api)
    ids=([run] if run is not None else [])+[prior_id for prior_id,_,_,_ in PRIOR_RUNS]
    require(lane['total_count']==len(ids) and [r['id'] for r in lane['workflow_runs']]==ids,'USED')


def reservation(head):
    require(all(head!=previous for _,previous,_,_ in PRIOR_RUNS) and re.fullmatch('[a-f0-9]{40}',head),'HEAD')
    from source import ACTIVE_TREE
    root=HERE.parents[1]
    tree=subprocess.check_output(['git','-C',str(root),'rev-parse','--verify',head+'^{tree}'],text=True).strip()
    require(re.fullmatch('[0-9a-f]{40}',tree),'CONTROL_TREE')
    prior=hashlib.sha256(canonical(sorted(SPENT))).hexdigest()
    require(prior=='b460bd1fbd3edae8f1b660a3a9c066771812d7600fd2c72fa988c709bd65415f','PRIOR_SET')
    return dict(head=head,ref='refs/heads/'+BRANCH_PREFIX+head,workflow=WORKFLOW,
                controlTree=tree,workerTree=ACTIVE_TREE,workflowHash=hashlib.sha256((root/PATH).read_bytes()).hexdigest(),
                setHash='d055efb614b5130a0b3ee800e3c947e81f6baca739554c73e49204cd0f89a079',
                prior=prior,budgetBefore=211,campaignLimit=100,maxStarts=1,number=43,attempt=1,pilot=11,
                validFrom=int(instant(VALID_FROM)),until=int(instant(EXPIRY)),
                pages=[dict(page=i,url=u) for i,u in ROUTES],resultSeries='PB_STAGING_SPEED_213_V3',
                plan=PLAN,manifest='68952dc981110ac65ed4e1820d39fa8c5fa8ccd4a095467756f0c7bb15ba1ab9',
                rawSitemap='5bd7c94068273cd94c0a0ebc0ade31394a253034ca322c258a0a8f2816b4bc51',
                profile=SERIES,profileDigest='afbcbe32e2e2022cc9ac7cade344bb198a74f65b575a6c4b705fcd6cd7d388be',
                method='e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84',
                schema='43907e95c638ae2482328bcc3a7acb05199c289984fea88ef8e3bc7cfd100fba',
                build='20a5a62751476dd33612cc914b0c2654d9d375ee')


def contract(note):
    # One bounded release of the approved campaign. Future releases require real predecessor evidence.
    return dict(series=note['resultSeries'],plan=PLAN,method=note['method'],browser={'assets': 'bba2569388da8fd19d0fdb6d36b90567aefaeb685340b8ea5dbf396d58269abd', 'binary': 'bc039eee5ef2b9e0314c9c3b04732d3aa8aef033869601542dceb96af71c87f5', 'package': 'fad824640cf22c30d0107952e4fa725da307e249e3401ffce67106e9229d6c78', 'product': 'Chrome/158.0.8127.107', 'series': 'STAGING_BROKERED_MOBILE_SITEMAP_STABLE_107_V2', 'version': '158.0.8127.107-1'},
                lh='13.6.0',repo=REPO_ID,workflow=WORKFLOW,path=PATH,actor=OWNER,prior=hashlib.sha256(canonical(sorted(SPENT-{49779385525,49783074037,49787229742,49791162847,49795390520,49799803380,49804524143,49808588135,49813408734,49817499178}))).hexdigest(),
                setHash=note['setHash'],starts=note['validFrom'],expires=note['until'],runs=11,visits=19,
                build=note['build'],worker=hashlib.sha256(canonical(dict(tree=note['workerTree']))).hexdigest(),
                workflowHash=note['workflowHash'],stable=list(dict(ROUTES)),releases=[PREVIOUS,DICE_PILOT,DISCOUNT_PILOT,PERCENT_PILOT,SERIAL_37,SERIAL_38,SERIAL_39,SERIAL_40,PRECHECK_41,SERIAL_42,dict(head=note['head'],tree=note['controlTree'],number=note['number'])])


def page_note(note,index):
    require(type(index) is int and note==reservation(note['head']) and index in dict(ROUTES),'SUBJECT')
    return dict(reservation=hashlib.sha256(canonical(note)).hexdigest(),head=note['head'],
                ordinal=list(dict(ROUTES)).index(index),page=index,url=dict(ROUTES)[index],visit=1)

def check_ticket(note,ticket,now):
    require(note==reservation(note['head']),'SUBJECT')
    policy=contract(note)
    expected=dict(approval=hashlib.sha256(canonical(policy)).hexdigest(),slot=10,issued=ticket['issued'],
                  expires=note['until'],release=policy['releases'][10],
                  members=[[i,hashlib.sha256(u.encode()).hexdigest(),1] for i,u in ROUTES])
    require(type(ticket['issued']) is int and note['validFrom']<=ticket['issued']<=now and
            now+1920<note['until'] and canonical(ticket)==canonical(expected),'PILOT_TICKET')


def bind_worker(note):
    from source import ACTIVE_TREE, source_check
    source_check(True)
    sys.path.insert(0,str(Path.cwd()/'tools/sitemap-series'))
    import campaign as c
    from independent.hosted_report import SERIES as result_series
    import resume
    if 'run' in note:
        # The stage-specific deadline may be shorter than the reservation.
        release=reservation(note['head'])
        require(canonical(note)==canonical(dict(release,run=note['run'],until=note['until']))
                and note['until']<=release['until'],'JIT_RELEASE')
        selected=str(note['run'])
    else:
        release=note
        selected=None
    require(resume.select(series_history(release,resume.history(),selected),c.SELECTION,selected)==c.SELECTION,
            'PILOT_SCOPE')
    urls=[c.target(i)['target'] for i in range(213)]
    require(c.SELECTION==tuple(dict(ROUTES)) and len(set(urls))==213 and
            hashlib.sha256(canonical([hashlib.sha256(u.encode()).hexdigest() for u in urls])).hexdigest()==note['setHash'] and
            all(c.target(i)['target']==u for i,u in ROUTES) and note['resultSeries']==result_series and
            (note['plan'],note['manifest'],note['rawSitemap'])==(c.PLAN,c.MANIFEST,c.XML) and
            note['workerTree']==ACTIVE_TREE and note['profile']==c.PROFILE['series'] and contract(note)['browser']==c.PROFILE and
            hashlib.sha256(canonical([note['method'],c.PROFILE,'13.6.0'])).hexdigest()==note['profileDigest'],
            'RESERVED_WORKER')


def check_refs(api,note,*,published):
    for branch in (OLD[0],WAIT32,ORDERED_31,QUEUE_25,INK,CURRENT_24,PAINT_23,PAIR_22,HISTORY_21,HISTORY_FIRST,NAV_FIRST,AXES_FIRST,INPUT_PAINT,PILLOW,FIRST_CROP,KANA,PREVIOUS_POINT,PREVIOUS_VIEWPORT,PREVIOUS_198,NOTICE,OBS_REGEXP,DIAGNOSTIC,REGEXP,COIN,DICE,LEGACY):
        rows=api('git/matching-refs/heads/'+branch)
        known={'refs/heads/'+prefix+head:head for _,head,_,prefix in PRIOR_RUNS if prefix==branch+'/fixed-'}
        if branch==OLD[0] and published:
            known[note['ref']]=note['head']
        require(len(rows)==len(known) and all(r['object']['type']=='commit' for r in rows) and
                {r['ref']:r['object']['sha'] for r in rows}==known,'RESERVED_REF')
    require(api('git/matching-refs/heads/control/sitemap-campaign-v1')==[],'OTHER_CONTROLLER')


def official(api,run,note,now,finished=False,allow_queued=False):
    require(positive(run),'RUN_ID')
    row=api(f'actions/runs/{run}')
    require(row['id']==run and repo(row['repository']) and repo(row['head_repository']) and
            row['workflow_id']==WORKFLOW and row['path']==PATH and row['head_sha']==note['head'] and
            row['head_branch']==BRANCH_PREFIX+note['head'] and row['run_number']==43 and row['run_attempt']==1 and
            row['actor']['id']==row['triggering_actor']['id']==OWNER and row['event']=='push'
            and row['display_title']=='Pagebench v3 serial 62-63-64 '+note['head'] and
            row['status'] in (('completed',) if finished else (('queued','in_progress') if allow_queued else ('in_progress',))),'OFFICIAL_RUN')
    commit=api('git/commits/'+note['head'])
    require(commit['sha']==note['head'] and commit['tree']['sha']==note['controlTree'],'OFFICIAL_TREE')
    start=instant(row['created_at'])
    require(note['validFrom']<=start<=now and start<note['until'] and
            (finished or now<min(start+3600,note['until'])) and start+32*60<note['until'],'RUN_TIME')
    return row


# Frozen hosted history for the new series. The former series has its own
# immutable history and receiver. No history writes, reinterpretation of
# outcomes or subtraction from the repository-wide allocation.
PILOTS = (
    (49779385525, PREVIOUS, 182, 16989791821, '931d086d65eaa79a82370aa467deef2db5291dcf7221d5389a5692ff34405829'),
    (49783074037, DICE_PILOT, 181, 16992442938, 'e0f87ecee237614d65993649b37f793026f2404afae59a662a88e9518ac3ef94'),
    (49787229742, DISCOUNT_PILOT, 166, 16995036913, 'd69be4234da365dd7ec66d12bf1fb75f4d1a1405c2404e837864188cda9479fe'),
    (49791162847,PERCENT_PILOT,170,16997545343,'72523a606f2d5d60e5c1d015c3439d7a67a289d1bafa33b90f0377fb2917fe50'),
)


def series_history(note,legacy,run):
    import resume
    require(note==reservation(note['head']) and note['resultSeries']=='PB_STAGING_SPEED_213_V3'
            and note['pages']==[dict(page=i,url=u) for i,u in ROUTES] and note['pilot']==11 and note['number']==43,'SERIES_BINDING')
    remaining,seen,_=resume.summary(legacy)
    require(legacy==resume.history() and remaining>0 and run not in legacy['runs']
            and all(r['kind']!='IN_PROGRESS' for r in legacy['runs'].values()),'PRIOR_HISTORY')
    # Migration pilot needs affirmative evidence of the previous, different
    # series being finished. No uncertain, open or unresolved predecessor.
    for ix,prior_id in ((62, '46796275091'), (63, '46805938871'), (64, '46799149611')):
        statuses={k:r['states'][r['selection'].index(ix)] for k,r in legacy['runs'].items() if ix in r['selection']}
        require(ix in seen and statuses=={prior_id:'STORED_READBACK'},'LEGACY_READBACK')
    require([r for r in PRIOR_RUNS if r[3]==BRANCH_PREFIX]==
            [(49817499178,SERIAL_42["head"],42,BRANCH_PREFIX),(49813408734,PRECHECK_41['head'],41,BRANCH_PREFIX)]+[(i,r['head'],r['number'],BRANCH_PREFIX) for i,r,_ in reversed(SERIAL[:-1])]+
            [(i,r['head'],r['number'],BRANCH_PREFIX) for i,r,_,_,_ in reversed(PILOTS)] and
            contract(note)['releases'][:-1]==[r for _,r,_,_,_ in PILOTS]+[r for _,r,_ in SERIAL[:-1]]+[PRECHECK_41,SERIAL_42] and
            len(PILOTS)+len(SERIAL)+2==note['pilot'] and run not in {str(i) for i in SPENT},'PILOT_HISTORY')
    current=dict(plan=PLAN,runs={str(i):dict(selection=[ix],states=['STORED_READBACK' if i in (49787229742,49791162847,49795390520,49799803380,49804524143,49808588135,49817499178) else 'FAILED'],archive=digest,
                 kind='JA_BATCH',head=release['head']) for i,release,ix,_,digest in PILOTS})
    for i,r,items in SERIAL:
        current['runs'][str(i)]=dict(selection=[ix for ix,_,_ in items],states=['STORED_READBACK']*len(items),
            archive=hashlib.sha256(canonical(items)).hexdigest(),kind='JA_BATCH',head=r['head'])
    require(resume.summary(current)[:2]==(91,{52,54,56,58,59,61,164,165,166,167,168,169,170,171,181,182}),'PILOT_COVERAGE')
    return current

"""Verify the two calculator integrations against the frozen local application Git tree."""
import json
import os
from pathlib import Path
import subprocess
import sys

import campaign


def verify(repo):
    revision = 'f58beefdfb868f1c7aa51dc36fb3085690707301'
    env = {**os.environ, 'GIT_ALLOW_PROTOCOL':'', 'GIT_NO_LAZY_FETCH':'1'}
    def read(path, oid):
        spec = revision + ':' + path
        git = ['git','--git-dir='+str(repo)]
        actual = subprocess.check_output([*git,'rev-parse',spec],env=env,text=True).strip()
        campaign.checked(actual == oid, 'FROZEN_BLOB')
        return subprocess.check_output([*git,'cat-file','blob',oid],env=env).decode()

    app = 'frontend/hirameki-dev/'
    tools = 'frontend/hirameki-dev-ja-tools/components/content/'
    view = app+'pages/ja/math/[...slug].vue'
    template = '213beddfe8263e1aedb3f523bef94aa3ee8d1965'
    shell = read(view,template)
    campaign.checked('queryContent(route.path).findOne()' in shell and '{{ article.title }}' in shell and
                     '<ContentRenderer :value="doc"' in shell and ':category="category"' in shell, 'MATH_VIEW')
    headings = json.loads(campaign.pinned('plans/headings.json','ad0d042df225bd24527f78c56379d04e37dd9055397314f403b8504d3d4fbf17'))['records']
    for ix,slug,tag,title,md_blob,component_blob in [
        (166,'discount-calculator','DiscountCalculator','割引計算ツール','54229ada2bbad2ca9495de76181f8aed7053960a','6a630c98bd7f3bcfaf95f9e73290c376ad54fb6e'),
        (170,'percentage-calculator','PercentageCalculator','パーセント計算ツール','a145e6545f1ea3b610ca5aaf721c2ff7d8f86a2e','367b5ddf74c6de406829be9e13d208ec390cf1dc'),
    ]:
        path = '/ja/math/'+slug
        mdpath = app+'content'+path+'.md'
        row = campaign.target(ix)
        campaign.checked(row['target'] == campaign.ORIGIN+path+'/' and
                         row['sourceCandidates'] == [{'path':view,'blob':template}] and
                         headings[ix]['source'] == [view,mdpath] and headings[ix]['heading_sha256'] == campaign.digest(title.encode()), 'MATH_PLAN')
        md = read(mdpath,md_blob)
        component = read(tools+slug+'/'+tag+'.vue',component_blob)
        campaign.checked('title: '+title+'\n' in md and md.rstrip().split('\n::')[1:] == [slug,''] and
                         'onMounted(() => {' in component and "const result = ref('')" in component and
                         '<strong>{{ result }}</strong>' in component,'MATH_COMPONENT')

if __name__ == '__main__':
    verify(Path(sys.argv[1]))
    print('2 exact route, content and calculator source bindings verified')

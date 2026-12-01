"""Compile reviewed source-derived expected H1 identities, without a web request."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit
from compile_plan import SITE_COMMIT
from manifest import digest, serialized

ROOT = Path(__file__).resolve().parent
FRONT = 'frontend/hirameki-dev/'
TOOLS = 'frontend/hirameki-dev-ja-tools/'

def single(items):
    if len(items) != 1:
        raise ValueError('AMBIGUOUS_SOURCE')
    return items[0]

def normalize(text):
    return re.sub(r'[\t\n\r\f ]+', ' ', text).strip(' ')

def compile_headings(repo):
    def git(*args):
        return subprocess.check_output(['git','--git-dir='+str(repo),*args],text=True)
    paths = set(git('ls-tree','-r','--name-only',SITE_COMMIT,'--','frontend').splitlines())
    @lru_cache(maxsize=512)
    def source(path):
        return git('show',SITE_COMMIT+':'+path)
    def md_title(path):
        text=source(path)
        if not text.startswith('---\n'):
            raise ValueError('FRONTMATTER')
        line=single(re.findall(r'^title: ([^\n]+)$',text.split('---\n',2)[1],re.M))
        if line.startswith("'") and line.endswith("'"):
            return line[1:-1].replace("''","'")
        if line.startswith('"'):
            return json.loads(line)
        if re.search(r'(^[>|*&!]|\s#|:\s)',line):
            raise ValueError('UNSUPPORTED_TITLE')
        return line
    result=[]
    for r in json.loads((ROOT/'plans/proposed.json').read_bytes())['records']:
        path=urlsplit(r['target']).path
        view=single(r['sourceCandidates'])['path']
        template=source(view); refs=[view]
        if '{{ article.title }}' in template and re.search(r'queryContent(?:<\w+>)?\(route.path\).findOne\(\)',template):
            base=FRONT+'content'+unquote(path).rstrip('/')
            p=single([p for p in [base+'.md',base+'/index.md'] if p in paths])
            txt=md_title(p); refs.append(p); kind='ARTICLE_TITLE'
        elif path in ('/','/ja/'):
            if path=='/ja/':
                if 'HomeDiscovery' not in template: raise ValueError('COMPONENT')
                p=FRONT+'components/custom/top/HomeDiscovery.vue';refs.append(p);template=source(p)
            txt=single(re.findall(r'<h1\b[^>]*>(.*?)</h1>',template,re.S))
            txt=re.sub(r'<br\s*/?>',' ',txt)
            if '<' in txt or '{{' in txt or '&' in txt: raise ValueError('LITERAL')
            kind='LITERAL'
        elif '{{ title }}' in template and "const title = text.t('title')" in template:
            locale=r['locale']
            if f"new i18n('{locale}', 'roulette-generator')" not in template: raise ValueError('I18N')
            p=TOOLS+'i18n/'+locale+'/roulette-generator.json'; refs.append(p)
            txt=json.loads(source(p))['title'];kind='LOCALE_DICTIONARY'
        elif '{{ getTitle(slug, metaWithQuery) }}' in template and 'getFontCatalogCharacter(route.params.slug)' in template:
            p=FRONT+'content/ja/font/serif/list/_serif-catalog-meta.md';refs.append(p)
            char=unquote(path.rstrip('/').rsplit('/',1)[1],errors='strict')
            if len(char)!=1 or md_title(p).count('{query}')!=1:raise ValueError('CATALOG')
            txt=md_title(p).replace('{query}',char);kind='CATALOG_TITLE'
        else:
            tool=single(re.findall(r'<JaToolsFrame tool-id="([a-z_]+)">',template))
            frame=TOOLS+'components/JaToolsFrame.vue';p=TOOLS+'utils/tool-content.ts'
            if '{{ content.heading }}' not in source(frame):raise ValueError('TOOL_FRAME')
            refs.extend([frame,p])
            txt=single(re.findall(r"^  "+tool+r": \{\n    heading: '([^'\\]+)',",source(p),re.M));kind='TOOL_CONTENT'
        txt=normalize(txt)
        if not 1<=len(txt)<=256:raise ValueError('HEADING_SIZE')
        result.append(dict(index=r['index'],source=refs,kind=kind,heading_sha256=digest(txt.encode())))
    return dict(source_commit=SITE_COMMIT,records=result)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('site_repo',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();data=serialized(compile_headings(a.site_repo));a.output.write_bytes(data);print(digest(data))

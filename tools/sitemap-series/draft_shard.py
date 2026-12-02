"""Print a local review patch. Inputs: parent SHA, history JSON, reviewed history SHA256, exact branch, comma-separated indices, frozen site Git directory."""
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import campaign as c
import resume


SOURCE = 'f58beefdfb868f1c7aa51dc36fb3085690707301'


def check_sources(site, indices):
    # Read immutable local Git objects; forbid network transports even on partial clones.
    def read(path, oid=False):
        args = ['rev-parse' if oid else 'show', SOURCE+':'+path]
        return subprocess.check_output(['git','--git-dir='+str(site),*args],text=True,
            env={**os.environ,'GIT_ALLOW_PROTOCOL':'','GIT_NO_LAZY_FETCH':'1'})
    components = 'frontend/hirameki-dev-ja-tools/components/content/'
    headings = json.loads(c.pinned('plans/headings.json',
        'ad0d042df225bd24527f78c56379d04e37dd9055397314f403b8504d3d4fbf17'))
    c.checked(headings['source_commit']==SOURCE, 'SITE')
    array = re.compile(r'(const kaomojis: Kaomoji\[\] = \[\n)(.*?)(\n\])',re.S)
    quote = r"""(?:'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*")"""
    literal = re.compile(rf'\s*\{{ face: {quote}, title: {quote} \}},?\s*')
    cat = array.sub('LIST',read(components+'kaomoji/KaomojiCat.vue'))
    for ix in indices:
        page = c.target(ix)
        prefix, md = headings['records'][ix]['source']
        family, slug = page['target'].split('/')[-3:-1]
        c.checked(page['sourceCandidates']==c.target(52 if family=='kaomoji' else 164)['sourceCandidates']
                  and read(prefix,True).strip()==page['sourceCandidates'][0]['blob'], 'TEMPLATE')
        doc = read(md)
        tag = 'kaomoji-'+slug if family=='kaomoji' else slug+'-converter'
        common = {'ad-on-post-content','app-rules-content'} if family=='kaomoji' else {'ad-on-post-content'}
        c.checked(set(re.findall(r'^::([\w-]+)',doc,re.M)) == common|{tag} and
                  re.findall(r'https?://([^/\s)]+)',doc)==['image.hirameki.dev'] and
                  re.search(r"^cover: 'https://image\.hirameki\.dev/takasqr/image/upload/",doc,re.M) and
                  not re.search(r'!\[|<[/!a-zA-Z]|^:[^:]|(?:^|[ (])//[a-z]',doc,re.M), 'ARTICLE')
        if family=='kaomoji':
            component = 'Kaomoji'+''.join(word.title() for word in slug.split('-'))
            vue = read(components+'kaomoji/'+component+'.vue')
            data = array.findall(vue)
            c.checked(len(data)==1 and array.sub('LIST',vue)==cat and
                      all(literal.fullmatch(s) for s in data[0][1].splitlines() if s.strip()), 'LIST')
        else:
            blob = read(components+'radix/'+slug.title()+'Converter.vue',True).strip()
            c.checked(blob in {'e1f556515a0091ff878fbf6e510548e1e65b6e7d','1e12fedfc94b6e437652ccb45bf36495d5018a06',
                               '664ad1d3a8d57e96766351fc0c108f1fe9c1f541'}, 'RADIX')


def render(parent, history_path, history_hash, branch, indices, site):
    git = lambda *args: subprocess.check_output(['git', *args], text=True).strip()
    c.checked(git('rev-parse', 'HEAD') == parent and not git('status', '--porcelain'), 'CHECKOUT')
    c.checked(re.fullmatch(r'diag/sitemap-ja-articles-[0-9]{3}-once-[0-9]{8}', branch) and branch != c.BRANCH, 'BRANCH')
    c.checked(history_path.stat().st_size <= 131072, 'HISTORY_SIZE')
    raw = history_path.read_bytes()
    c.checked(c.digest(raw) == history_hash, 'HISTORY_DIGEST')
    snapshot = json.loads(raw)
    old = resume.history()
    new = snapshot['runs'].keys() - old['runs'].keys()
    c.checked(len(new) == 1, 'HISTORY_DELTA')
    run, = new
    record = snapshot['runs'][run]
    c.checked(snapshot == resume.observed_run(old, run, record) and record['head'] == parent and
              record['selection'] == list(c.SELECTION) and record['kind'] == 'JA_BATCH' and
              record['states'] == ['OFFICIALLY_VERIFIED'] * len(c.SELECTION), 'PREDECESSOR')
    c.checked(3 <= len(indices) <= 15, 'SIZE')
    resume.select(snapshot, indices)
    check_sources(site,indices)
    templates = [c.target(i)['sourceCandidates'] for i in (52,164)]
    c.checked(all(c.target(i)['sourceCandidates'] in templates for i in indices), 'TEMPLATE')
    files = {}
    root = 'tools/sitemap-series/'
    pinfile = root + 'pins.json'
    pins = json.loads(Path(pinfile).read_bytes())
    c.checked(all(c.digest(Path(f).read_bytes()) == h for f,h in pins.items()), 'PIN')
    def edit(file, before, after, count=1):
        value = files.get(file, Path(file).read_text())
        c.checked(value.count(before) == count, 'LAYOUT')
        files[file] = value.replace(before, after)
    previous = ','.join(map(str,c.SELECTION))
    selected = ','.join(map(str,indices))
    subject = 'measurement: bind ' + branch.split('/')[1]
    for file, count in [(c.WORKFLOW,2),(root+'jit.mjs',1),(root+'jit.test.mjs',1),(root+'campaign.py',1)]:
        edit(file,c.BRANCH,branch,count)
    for file in [c.WORKFLOW, root+'campaign.py']:
        edit(file,c.SUBJECT,subject)
    edit(root+'campaign.py',f"PARENT='{c.PARENT}'",f"PARENT='{parent}'")
    edit(root+'campaign.py','SELECTION=('+previous+')','SELECTION=('+selected+')')
    for file in ['broker.mjs','runtime/measure.test.mjs']:
        edit(root+file,'['+previous+']','['+selected+']')
    def formatted(obj):
        return json.dumps(obj,sort_keys=True,indent=2)+'\n'
    files[root+'plans/ja-history.json'] = formatted(snapshot)
    edit(root+'resume.py',resume.HISTORY_PIN,c.digest(files[root+'plans/ja-history.json'].encode()))
    file = root+'campaign.py'
    value = files[file]
    start = value.index('        expected = (')
    end = value.index('        changes = set(expected)',start)
    files[file] = value[:start]+'        expected = (\n'+''.join('            '+repr(k)+',\n' for k in sorted(files))+'        )\n'+value[end:]
    files[pinfile] = formatted({**pins, **{k:c.digest(v.encode()) for k,v in files.items()}})
    return ''.join(line for k,v in sorted(files.items()) for line in difflib.unified_diff(
        Path(k).read_text().splitlines(True),v.splitlines(True),'a/'+k,'b/'+k))


if __name__ == '__main__':
    parent, history, digest, branch, indices, site = sys.argv[1:]
    sys.stdout.write(render(parent, Path(history), digest, branch, tuple(map(int,indices.split(','))), Path(site)))

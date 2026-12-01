"""Controller prefilter. The independent transport applies the registered contentKind twice."""
import json
import re
from pathlib import Path
from urllib.parse import unquote, unquote_plus

PREFIX = 'https://staging.hirameki.dev/api/_content/query/'
ROUTES = {p.rstrip('/') or '/' for p in json.loads(
    (Path(__file__).resolve().parents[1] / 'natural-reads/public-routes.json').read_bytes())['paths']}
DIRECTORY_WHERE = [
    {'homepage': True, '_partial': False, '_path': {'$not': r'--REGEX /^\/ja\/blog/'}},
    {'_path': r'--REGEX /^\/ja/'}]


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate')
    return result


def content_url(url):
    if not url.startswith(PREFIX) or '#' in url:
        return False
    path, sep, query = url[len(PREFIX):].partition('?')
    if not (sep and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}\.json', path)
            and len(query) + 1 <= 4500 and query.startswith('_params=')
            and '&' not in query and not re.search(r'%(?![0-9a-fA-F]{2})', query)):
        return False
    try:
        raw = unquote_plus(query[len('_params='):], errors='strict')
        try:
            v = json.loads(raw, object_pairs_hook=unique_object)
        except json.JSONDecodeError:
            v = json.loads(unquote(raw, errors='strict'), object_pairs_hook=unique_object)
        if type(v) is not dict or type(v.get('sort')) is not list or len(v['sort']) != 1:
            return False
        s = v['sort'][0]
        if type(s) is not dict or s.get('$numeric') is not True:
            return False
        if not any(set(s) == {k,'$numeric'} and type(s[k]) is int and s[k] == 1 for k in ('_stem','_file')):
            return False
        where = v.get('where')
        if set(v) == {'first','sort','where'}:
            return (v['first'] is True and type(where) is list and len(where) == 1
                    and type(where[0]) is dict and set(where[0]) == {'_path'}
                    and type(where[0]['_path']) is str and where[0]['_path'] in ROUTES)
        return (set(v) == {'only','sort','where'} and v['only'] == ['_path','title','description','category']
                and json.dumps(where) == json.dumps(DIRECTORY_WHERE))
    except (ValueError, TypeError, RecursionError):
        return False

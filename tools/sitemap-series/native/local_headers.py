"""Validate DevTools' observation of a source-bound local image; never build HTTP headers."""
from safe_headers import select_headers

SITE = 'https://staging.hirameki.dev'
from stage_config import DOC
# Only inert browser projection fields are expected for this bodyless passive image.
PUBLIC = {'user-agent', 'accept', 'accept-language', 'sec-ch-ua', 'sec-ch-ua-mobile',
          'sec-ch-ua-platform', 'origin', 'referer'}
HIDE_REFERRER = {'strict-origin-when-cross-origin', 'strict-origin', 'no-referrer',
                 'no-referrer-when-downgrade', 'same-origin'}

def local_projection(request):
    if 'headers' not in request:
        raise ValueError('LOCAL_HEADERS_ABSENT')
    headers = request['headers']
    if not isinstance(headers, dict):
        raise ValueError('LOCAL_HEADERS_TYPE')
    # Includes case-insensitive uniqueness, printable bounded strings and credential checks.
    public = select_headers(headers, request['url'])
    if any(key.lower() not in PUBLIC for key in headers):
        raise ValueError('LOCAL_HEADER_UNREVIEWED')
    if 'origin' in public and public['origin'] != SITE:
        raise ValueError('LOCAL_ORIGIN_MISMATCH')
    if 'referer' not in public:
        ref = 'ABSENT'
    elif public['referer'] == DOC:
        ref = 'DOCUMENT'
    elif public['referer'] == SITE + '/':
        ref = 'SITE_ROOT'
    elif public['referer'] == '':
        policy = request.get('referrerPolicy')
        if not isinstance(policy, str) or policy not in HIDE_REFERRER:
            raise ValueError('LOCAL_EMPTY_REFERRER_POLICY')
        ref = 'EMPTY_BY_POLICY'
    else:
        raise ValueError('LOCAL_REFERER_MISMATCH')
    return {'origin': 'SITE' if 'origin' in public else 'ABSENT', 'referer': ref}

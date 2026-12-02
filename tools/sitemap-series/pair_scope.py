"""Read-only evidence for the first paired scope refusal. No request or command transport."""
from hashlib import sha256
from campaign import ORIGIN

# Frozen hirameki-dev f58beefdfb868f1c7aa51dc36fb3085690707301.
# i18n/i18n.ts constructs the dictionary fetch from the selected language and namespace.
DICTIONARIES = {
    ORIGIN + '/en/spin-wheel/': ORIGIN + '/api/locale/en/roulette-generator',
    ORIGIN + '/ja/amidakuji/': ORIGIN + '/api/locale/ja/amidakuji',
}
NOVEL = ORIGIN + '/ja/tools/novel-pdf/'
# Exact public literals from frontend/hirameki-dev-ja-tools/utils/tool-catalog.ts at the same revision.
FONTS = {ORIGIN + '/tools/fonts/' + name + suffix: role + size
         for name, role in (('HiramekiMinchoJP','SERIF'), ('HiramekiGothicJP','SANS'),
                            ('KleeOne','KLEE'), ('YujiSyuku','YUJI'))
         for suffix, size in (('.sample.woff2','_SAMPLE'), ('.woff2','_FULL'))}
CANDIDATES = frozenset(FONTS.values()) | {'PAGE_DICTIONARY_EXACT', 'OTHER'}


def candidate(document, uri):
    if document == NOVEL:
        return FONTS.get(uri, 'OTHER')
    if document in DICTIONARIES and uri == DICTIONARIES[document]:
        return 'PAGE_DICTIONARY_EXACT'
    return 'OTHER'


class DeniedLabels:
    """One process/page. No raw URL retained; a query variant is a distinct opaque alias."""
    def __init__(self, document):
        self.document = document
        self.aliases = {}

    def label(self, uri):
        if not isinstance(uri, str) or not 0 < len(uri) <= 8192:
            return {'pathRef': 'UNKNOWN', 'candidate': 'OTHER'}
        key = sha256(uri.encode('utf-8', 'surrogatepass')).digest()
        if key not in self.aliases and len(self.aliases) < 801:
            self.aliases[key] = 'P%03d' % (len(self.aliases) + 1)
        return {'pathRef': self.aliases.get(key, 'UNKNOWN'), 'candidate': candidate(self.document, uri)}

TYPES = (('Fetch', 'XHR'), ('Other', 'Fetch'))
MARKERS = ('ABSENT', 'PREFETCH', 'OTHER')
HEADER_FIELDS = ('networkSecPurpose', 'fetchSecPurpose', 'networkPurpose', 'fetchPurpose')


def marker(headers, name):
    if name not in headers:
        return 'ABSENT'
    return 'PREFETCH' if headers[name] == 'prefetch' else 'OTHER'


def classify(page, document, session, event):
    """Called after ordinary denial/revocation, using already validated retained halves."""
    if (not isinstance(event, dict) or session != page.session or not page.cut
            or page.fixture_burst or not (document == NOVEL or document in DICTIONARIES)):
        return None
    # stage_event records the side from the dispatched CDP method, before calling deny.
    facts = page.tally.get('pairFacts', {})
    side = facts.get('side')
    if (side not in ('START', 'PAUSE') or facts.get('priorPair') is not False
            or facts.get('priorDisposition') is not False or not all(
                facts.get(k) is True for k in ('sessionOwned','startFrame','pauseFrame',
                                               'loader','document','network','url','method'))):
        return None
    network = event.get('networkId' if side=='PAUSE' else 'requestId')
    if not isinstance(network, str):
        return None
    both = page.waits.get(network, {})
    start, pause = both.get('start'), both.get('pause')
    if not isinstance(start, dict) or not isinstance(pause, dict):
        return None
    if not (both.get('startSession') == both.get('pauseSession') == session
            and start.get('frameId') == pause.get('frameId') == page.frame_key
            and start.get('loaderId') == page.loader and start.get('documentURL') == document
            and start.get('requestId') == pause.get('networkId') == network
            and (start.get('type'), pause.get('resourceType')) in TYPES):
        return None
    left, right = start['request'], pause['request']
    if not (left['url'] == right['url'] and left['method'] == right['method']):
        return None
    from content_scope import content_url
    return dict(side=side, contentUrl=content_url(left['url']), hasQuery='?' in left['url'],
                networkType=start['type'], fetchType=pause['resourceType'],
                networkSecPurpose=marker(left['headers'], 'sec-purpose'),
                fetchSecPurpose=marker(right['headers'], 'sec-purpose'),
                networkPurpose=marker(left['headers'], 'purpose'),
                fetchPurpose=marker(right['headers'], 'purpose'),
                ownedPair=True, bodylessGet=left['method']=='GET',
                branch='CONTENT_QUERY_SCOPE' if start['type']=='Fetch' else 'MARKED_NUXT_SCOPE',
                candidate=candidate(document,left['url']))


def public_image(value):
    if type(value) is not dict or set(value) != {'gate','source'}:
        return None
    if value['gate'] not in ('BASE_IMAGE','BASE_SHEET','MATH_STATIC_PATH') or value['source'] not in (
            'HEADER_LOGO','PROFILE','FOOTER_MARK','CARD_PERCENT','CARD_RADIX','FAVICON_ICO',
            'FAVICON_16','FAVICON_32','FAVICON_48','TOUCH_ICON','UNLISTED'):
        return None
    return {'gate':value['gate'],'source':value['source']}


def public(value):
    keys = {'side', 'contentUrl', 'hasQuery', 'networkType', 'fetchType', 'ownedPair', 'bodylessGet', 'candidate', 'branch', *HEADER_FIELDS}
    if (isinstance(value, dict) and set(value)==keys
            and (value['networkType'], value['fetchType']) in TYPES
            and value['side'] in ('START','PAUSE') and type(value['hasQuery']) is bool
            and type(value['contentUrl']) is bool and type(value['candidate']) is str
            and value['ownedPair'] is True and type(value['bodylessGet']) is bool
            and value['candidate'] in CANDIDATES
            and value['branch'] == ('CONTENT_QUERY_SCOPE' if value['networkType']=='Fetch' else 'MARKED_NUXT_SCOPE')
            and all(value[k] in MARKERS for k in HEADER_FIELDS)):
        return {k:value[k] for k in sorted(keys)}
    return None

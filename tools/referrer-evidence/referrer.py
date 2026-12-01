"""Finite evidence for a first keyed REFERER refusal; never consulted by transport."""
from urllib.parse import urlsplit

from destination import DestinationPage
from measure import Measure, DOC
from method_evidence import START, PAUSE, at_site
from owned import ident
from runtime import Stop
from transport import LiveBroker

ORIGIN = 'https://staging.hirameki.dev'
POLICIES = frozenset(('no-referrer', 'no-referrer-when-downgrade', 'origin', 'origin-when-cross-origin',
                      'same-origin', 'strict-origin', 'strict-origin-when-cross-origin', 'unsafe-url'))
JS_MIME = {'text/javascript', 'application/javascript', 'text/ecmascript', 'application/ecmascript'}


def policy(request):
    if 'referrerPolicy' not in request:
        return 'ABSENT'
    value = request['referrerPolicy']
    if value == '':
        return 'EMPTY'
    return value if isinstance(value, str) and value in POLICIES else 'OTHER'


def header(request):
    # Called only on the two successfully paired, syntax-checked header maps.
    return next((value for key, value in request['headers'].items() if key.lower() == 'referer'), None)


def spelling(value):
    if value is None:
        return 'ABSENT'
    if value == '':
        return 'EMPTY'
    if value == DOC:
        return 'DOCUMENT'
    if value == ORIGIN + '/':
        return 'ORIGIN_ONLY'
    try:
        u = urlsplit(value)
        if not u.scheme or not u.hostname or '\\' in value or any(c.isspace() for c in value):
            return 'UNCLASSIFIED'
        if u.username is not None or u.password is not None:
            return 'USERINFO_PRESENT'
        if u.scheme != 'https' or u.hostname != 'staging.hirameki.dev' or u.port not in (None, 443):
            return 'OTHER_ORIGIN'
    except ValueError:
        return 'UNCLASSIFIED'
    if not value.startswith(ORIGIN + '/'):
        return 'SAME_ORIGIN_OTHER_SPELLING'
    if u.path.endswith('.css'):
        return 'SAME_ORIGIN_CSS_PATH'
    if u.path.endswith(('.js', '.mjs')):
        return 'SAME_ORIGIN_JS_PATH'
    return 'SAME_ORIGIN_OTHER'


def observed_view(page, current, value, ref_policy):
    kind = spelling(value)
    result = dict(header=kind, policy=ref_policy,
                  queryDelimiter=None if value is None else '?' in value.split('#',1)[0],
                  fragmentDelimiter=None if value is None else '#' in value,
                  prior='NOT_CHECKED')
    if not kind.startswith('SAME_ORIGIN_'):
        return result
    # Match exact spellings only, inside this page's <=400 correlated records.
    prior = [r for r in page.resources.values() if r is not current and r['url'] == value]
    if len(prior) != 1:
        result['prior'] = 'NO_MATCH' if not prior else 'MULTIPLE_MATCHES'
        return result
    r = prior[0]
    pair = r.get('pairFacts') or {}
    handle = r['handle']
    receipt = dict(reply=handle in page.broker_replies, disposition=handle in page.closed_dispatch,
                   ack=r.get('ack') is True, response=r.get('response') is True,
                   terminal=r.get('finished') is True, sameSession=pair.get('sessionOwned') is True,
                   sameFrames=pair.get('startFrame') is True and pair.get('pauseFrame') is True,
                   sameLoader=pair.get('loader') is True, sameDocument=pair.get('document') is True)
    result['priorProof'] = receipt
    result['prior'] = 'MATCH_INCOMPLETE'
    if all(receipt.values()) and r['method'] == 'GET':
        result['prior'] = 'DELIVERED_OTHER'
        if r['type'] == r['pauseType'] == 'Script' and r.get('mime') in JS_MIME:
            result['prior'] = 'DELIVERED_JS_SCRIPT'
        if r['type'] == r['pauseType'] == 'Stylesheet' and r.get('mime') == 'text/css':
            result['prior'] = 'DELIVERED_STYLESHEET'
    return result


class EvidenceBroker(LiveBroker):
    def pop(self):
        packet = super().pop()
        h = packet.get('handle')
        self.refused_handle = h if packet.get('error') == 'REFERER' and ident(h) else None
        return packet


class EvidencePage(DestinationPage):
    def stage_event(self, method, p, sender):
        if method not in (START, PAUSE):
            return super().stage_event(method, p, sender)
        start = method == START
        n = p.get('requestId' if start else 'networkId')
        key = 'start' if start else 'pause'
        previous = self.waits.get(n) if ident(n) else None
        # The inherited code validates and dispatches or refuses first. Local
        # observations have no compact start/pause pair and never enter this lane.
        super().stage_event(method, p, sender)
        if not ident(n) or n in self.local:
            return
        pending = self.waits.get(n)
        if pending is not None and key in pending:
            pending['_refPolicy'] = policy(p['request'])
            return
        rec = self.resources.get(n)
        other = 'pause' if start else 'start'
        if not rec or not previous or other not in previous or key not in previous:
            return
        a = header(previous['start']['request'])
        b = header(previous['pause']['request'])
        current_policy = policy(p['request'])
        earlier_policy = previous.get('_refPolicy', 'UNOBSERVED')
        rec['_refFacts'] = dict(
            network=observed_view(self, rec, a, current_policy if start else earlier_policy),
            fetch=observed_view(self, rec, b, earlier_policy if start else current_policy),
            valuesEqual=None if a is None or b is None else a == b)

    def process_broker(self):
        try:
            return super().process_broker()
        except Stop as exc:
            rows = self.tally['denials']
            if (exc.args == ('REFERER',) and len(rows) == 1 and rows[0]['phase'] == 'REFUSAL'
                    and rows[0]['reason'] == 'REFERER' and 'firstReferer' not in self.tally
                    and at_site(exc, Measure.process_broker.__code__, Measure.deny.__code__)):
                handle = getattr(self.source, 'refused_handle', None)
                rec = self.resources.get(self.handle_ids.get(handle)) if ident(handle) else None
                facts = dict(site='BROKER_REFUSAL', join='UNOBSERVED')
                if rec and rec['handle'] == handle and '_refFacts' in rec:
                    pair = rec['pairFacts']
                    facts.update(join='EXACT_HANDLE', snapshot='AT_PAIR', **rec['_refFacts'],
                                 pairSession=pair['sessionOwned'], startFrame=pair['startFrame'],
                                 pauseFrame=pair['pauseFrame'], loader=pair['loader'],
                                 document=pair['document'], sameNetwork=pair['network'],
                                 sameURL=pair['url'], sameMethod=pair['method'],
                                 replySeen=handle in self.broker_replies, ackSeen=rec.get('ack') is True)
                self.tally['firstReferer'] = facts
            raise

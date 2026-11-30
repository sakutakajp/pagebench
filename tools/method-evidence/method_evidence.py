"""Finite evidence after a real METHOD refusal. This module never performs a disposition."""
from types import CodeType

from event_evidence import relation
from history_page import HistoryPage
from measure import Measure, safe_route
from runtime import Stop

METHODS = ('GET', 'HEAD', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS', 'TRACE', 'CONNECT')
STAGES = ('BIND', 'NAVIGATION', 'TRACE', 'RENDER')
START = 'Network.requestWillBeSent'
PAUSE = 'Fetch.requestPaused'
FAIL, = (c for c in Measure.stage_event.__code__.co_consts if isinstance(c, CodeType) and c.co_name == 'fail')

def at_site(exc, *tail):
    # Inspect only code identities, never traceback text, frame locals or protocol data.
    tb = exc.__traceback__
    codes = []
    while tb is not None:
        codes.append(tb.tb_frame.f_code)
        tb = tb.tb_next
    return tuple(codes[-len(tail):]) == tail

def first_method(page, exc):
    rows = page.tally['denials']
    return (exc.args == ('METHOD',) and len(rows) == 1 and rows[0]['phase'] == 'REFUSAL'
            and rows[0]['reason'] == 'METHOD' and 'firstMethod' not in page.tally)

def initiator_facts(page, method, params):
    # Report only the direct top stack row from an actual START. An initiator URL
    # is metadata; equality with a completed script does not prove the caller.
    initiator = params.get('initiator') if method == START else None
    if not isinstance(initiator, dict):
        return 'UNKNOWN', 'UNOBSERVED'
    kind = initiator.get('type')
    if kind not in ('script','parser','preload','preflight','SignedExchange','other'):
        return 'OTHER', 'UNOBSERVED'
    stack = initiator.get('stack')
    frames = stack.get('callFrames') if kind == 'script' and isinstance(stack,dict) else None
    if not isinstance(frames,list) or not frames or not isinstance(frames[0],dict):
        return kind, 'UNOBSERVED'
    url = frames[0].get('url')
    if not isinstance(url,str) or not 0 < len(url) <= 8192:
        return kind, 'UNOBSERVED'
    rows = [r for r in page.resources.values() if r.get('url') == url]
    if len(rows) != 1:
        return kind, 'UNCONFIRMED'
    r = rows[0]
    handle = r.get('handle')
    if (r.get('method') != 'GET' or r.get('type') != 'Script' or r.get('pauseType') != 'Script'
            or not all(r.get(k) is True for k in ('response','ack','finished'))
            or handle not in page.broker_replies or handle not in page.closed_dispatch):
        return kind, 'UNCONFIRMED'
    route = safe_route(url)
    if route in ('CLOUDFLARE_BEACON','CLOUDFLARE_BEACON_SUBPATH'):
        return kind, 'MATCHED_DELIVERED_BEACON'
    if route == 'STAGING_NUXT_ASSET':
        return kind, 'MATCHED_DELIVERED_NUXT_SCRIPT'
    return kind, 'MATCHED_OTHER_SCRIPT'

def request_facts(page, method, p, sender):
    request = p['request']  # The rejecting site has already accessed these members.
    verb = request['method']
    verb_class = verb if verb in METHODS else 'OTHER' if isinstance(verb, str) and verb else 'UNKNOWN'
    verb_rejected = verb not in ('GET', 'HEAD')
    data_key = 'postData' in request
    entries_key = 'postDataEntries' in request
    flag = request.get('hasPostData')
    body_signal = bool(flag) or data_key or entries_key
    if flag is True or flag is False:
        flag_class = 'TRUE' if flag else 'FALSE'
    elif 'hasPostData' in request:
        flag_class = 'NONBOOL_TRUTHY' if flag else 'NONBOOL_FALSY'
    else:
        flag_class = 'ABSENT'
    reason = 'VERB_AND_BODY_SIGNAL' if verb_rejected and body_signal else (
        'VERB_ONLY' if verb_rejected else 'BODY_SIGNAL_ONLY' if body_signal else 'UNKNOWN')
    initiator, top = initiator_facts(page, method, p)
    a = page.owner
    return dict(site='PY_REQUEST_ENVELOPE', side='START' if method == START else 'PAUSE',
                method=verb_class, reason=reason, postDataKey=data_key, postDataEntriesKey=entries_key,
                hasPostData=flag_class, sender=relation(sender, page.session),
                frame=relation(p.get('frameId'), page.frame_key),
                loaderField=relation(p.get('loaderId'), page.loader),
                pageBound=page.r['page_bound'] is True,
                granted=a.granted is True, closing=a.closing is True,
                stage=page.tally['stage'] if page.tally['stage'] in STAGES else 'UNKNOWN',
                initiatorType=initiator, directScriptMatch=top)

class MethodPage(HistoryPage):
    def stage_event(self, method, params, sender):
        try:
            return super().stage_event(method, params, sender)
        except Stop as exc:
            if (first_method(self, exc) and method in (START, PAUSE)
                    and at_site(exc, Measure.stage_event.__code__, FAIL, Measure.deny.__code__)):
                self.tally['firstMethod'] = request_facts(self, method, params, sender)
            raise

    def process_broker(self):
        try:
            return super().process_broker()
        except Stop as exc:
            if first_method(self, exc) and at_site(exc, Measure.process_broker.__code__, Measure.deny.__code__):
                # The sidecar error envelope proves no particular CDP half or original verb/body.
                self.tally['firstMethod'] = dict(site='BROKER_REPLY', side='UNKNOWN',
                                                 method='UNKNOWN', reason='UNKNOWN')
            raise

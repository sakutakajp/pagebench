"""Classify only a request already refused by the staging page's METHOD guard."""
import re

from runtime import Stop
from sequence import RepeatedPage


# Literal comparison with the two documented spellings, without URL decoding
# or normalization. A question mark (even empty) is distinct from no query.
# Validate optional query syntax without capturing a value.
RUM = 'https://staging.hirameki.dev/cdn-cgi/rum'
QUERY = re.compile(r"(?:[A-Za-z0-9._~!$&'()*+,;=:@/?-]|%[0-9A-Fa-f]{2})*")


def destination_class(url):
    if not isinstance(url, str) or len(url) > 8192:
        return 'OTHER'
    for endpoint, plain, query in (
        (RUM, 'RUM', 'RUM_QUERY'),
        (RUM + '/', 'RUM_SLASH', 'RUM_SLASH_QUERY'),
    ):
        if url == endpoint:
            return plain
        if url.startswith(endpoint + '?') and QUERY.fullmatch(url, len(endpoint) + 1):
            return query
    return 'OTHER'


class DestinationPage(RepeatedPage):
    def stage_event(self, method, params, sender):
        already_recorded = 'firstMethod' in self.tally
        try:
            return super().stage_event(method, params, sender)
        except Stop as exc:
            facts = self.tally.get('firstMethod')
            if (not already_recorded and exc.args == ('METHOD',) and facts
                    and facts['site'] == 'PY_REQUEST_ENVELOPE'):
                facts['documentedDestination'] = destination_class(params['request']['url'])
            raise

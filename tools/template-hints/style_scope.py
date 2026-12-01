"""Private input, finite categories. The projection never authorizes an operation."""
import re
from urllib.parse import urlsplit
ORIGIN='https://staging.hirameki.dev'
STYLE_FIXTURE=ORIGIN+'/_nuxt/future.css'
flat=re.compile(re.escape(ORIGIN)+r'/_nuxt/[A-Za-z0-9_-][A-Za-z0-9._-]{0,159}\.css')
def style_url(url):
    return flat.fullmatch(url) is not None
def scope_facts(url,method,fixture):
    u=urlsplit(url)
    extension=u.path.rsplit('/',1)[-1].rsplit('.',1)
    kind='NONE' if len(extension)==1 else {'js':'JS','css':'CSS','mjs':'MJS','json':'JSON','woff2':'FONT','woff':'FONT','png':'IMAGE','svg':'IMAGE','webp':'IMAGE','avif':'IMAGE'}.get(extension[-1],'OTHER')
    return dict(method=method if method in ('GET','HEAD') else 'OTHER',
                https=u.scheme=='https',authority=u.netloc in ('staging.hirameki.dev','staging.hirameki.dev:443'),
                nuxtPrefix=u.path.startswith('/_nuxt/'),extension=kind,
                query='PRESENT' if u.query else 'EMPTY_DELIMITER' if '?' in url else 'ABSENT',
                fragment='PRESENT' if u.fragment else 'EMPTY_DELIMITER' if '#' in url else 'ABSENT',
                jsSuffix=u.path.endswith('.js'),flatStyle=style_url(url),inFixture=bool(fixture))

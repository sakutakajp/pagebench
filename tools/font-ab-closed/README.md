# Closed WOFF2 A/B, review candidate only

Parent: Slot45 `3485824cb19b9e636ec35e4184c4a0cd56896331`.
Proposed ref: `refs/heads/diag/font-ab-closed-once-20261128`.
Only proposed automatic workflow: `.github/workflows/font-ab-closed-once-20261128.yml`.
Argument: `node --unhandled-rejections=strict tools/font-ab-closed/entry.mjs --closed-once`.
This is a local unpublished preparation. No push, Actions, target request, score, D1 or deployment has occurred.

## Question and cells

Four independent Chrome launches, in this fixed order: A_CSS, A_PRELOAD_CSS,
B_CSS, B_PRELOAD_CSS. The CSS-only cells are independent demand controls.
Each opener creates a fresh authless profile; server replies use no-store. No
profile, browser cache or server instance is shared. This holds cache conditions
equal but does not assume preload/cache reuse from notifications alone.

A omits only the guard-owned initial `Fetch.enable` command. There are NO Fetch
pauses or continue commands expected in A. The original page/target quarantine,
primary binding, client-command restriction, service-worker bypass, WebSocket
block, proxy flags and physical cleanup remain. An unexpected pause in A aborts
and fails. A uses the fixed server as its hard read/route boundary; this is a
closed control, not an operational authorization or new live mode.

B directly inherits `FontGateway.prototype.request` from Slot44/45; no copy,
replay, deduplication or new continue path exists. Same-ID second pause still
aborts, records ACK, calls the existing emergency stop and kills the browser.
Only the test response observer changes the expected fixed MIME from font/ttf
to font/woff2. It calls the existing FixtureGateway receive path and the existing
FontEvents observer. A and B use the same fixed server and MIME.

Both CSS and preload refer to exactly the same absolute font URL, without query.
The preload is `as=font type=font/woff2 crossorigin=anonymous`; CSS uses
format(woff2). The exact historical local URL ends in `.ttf` to preserve B's
literal route predicate without rewriting it. The actual bytes begin wOF2, have
font/woff2 MIME and are independently pinned/decoded as WOFF2; an extension is
not the font format. This diagnostic is not a serving-era asset reproduction.

The font is a local deterministic WOFF2 conversion of the parent-pinned DejaVu
Sans TTF (SHA256 57f73e11f51999432bf7ab22ce55b6f945d5eca1bf824404cfa9ec2e3718c84e).
Existing /usr/bin/python3 fontTools + brotli encoded it; no software was installed.
WOFF2 bytes 258624, SHA256 a75044e4dab293c1ac7f8eba9f20df03f183f41b9319054f43b955959981632a.
The original copyright/license is included. Decoding in the installed fontTools
verified 5,918 cmap entries and all fixture text glyphs. Both arms read this one
committed asset with byte/hash/magic checks.

## Independent success evidence

Per cell, keep server font GET arrivals and completed 200 response finishes
separate from Network starts, Fetch pauses, continue ACKs and abort ACKs. Natural
visible CSS demands one named face. Read-only evaluate waits document.fonts.ready
and reads named FontFace.status, plus the existing static DOM count. No load(),
new FontFace(), geometry query, injected script or forced demand is used.

`SERVER_200_AND_NATURAL_NAMED_FACE` requires one document arrival and completed
response, at least one font arrival, equal font response finishes, a bound
Network font HTTP200 observation and the naturally LOADED named face. A server
finish means Node completed writing; named-face and browser response evidence are
also required. Missing evidence remains UNKNOWN, not absence. LoadingFinished,
ACK or Network notifications alone do not imply HTTP arrival or delivery.

The comparison enum is evidence only. A_ONLY_DELIVERED_PATH_DIFFERENCE identifies
a difference in the whole paused/guarded path, not a Chrome-internal cause.
BOTH_NOT_DELIVERED_FIXTURE_OR_TRANSPORT_UNRESOLVED requires fixture/transport work
before interpretation. BOTH_DELIVERED_NO_DEDUP_CONCLUSION proves no safe duplicate
continuation. This cannot identify historical Slot43 or equate TTF and WOFF2.

`strict_guard` is FAILED on refusal, proxy HTTP/CONNECT rejection, incomplete
readback or cleanup. Expected rejected unrelated background traffic is retained
as denied_other/connect_denied and is never silently converted to a guard pass.
Delivery evidence is separate from this strict result. Overall
COMPLETED_CLOSED_COMPARISON means all four independent cells were observed and
physically closed; it is NOT a staging gate, valid score, or claim all B cells
passed. A clean known B duplicate stop can complete the experiment with its
strict_guard FAILED. No operational gate consumes this receipt.

If physical cleanup is unknown/failed, socket/client errors occur, the fixed
font itself is rejected by HTTP, observation overflows, a binary/version changes,
an unclassified exception occurs, or a duplicate is not the exact bound
same-network/new-Fetch/before-response/no-redirect case with ACK1, stop subsequent
cells. An exact completed readback with ready=true but named face not loaded is
a known negative delivery observation; clean independent cells may still run,
and two such failures classify fixture/transport unresolved. This is not an
absence claim about unobserved notifications. Only after a known completed
readback or expected B stop + confirmed physical closure may a NEW
independent profile run the other fixture. The stopped page never resumes.
An observed positive is retained even if a later guard fails; incomplete windows
are not treated as evidence of absence.

## Limits, privacy and isolation

No existing code/policy/workflow is edited. Slot44/45 B's stronger local cap64
and six active fonts remain unchanged. The common server also saturates at64
receipts. A read-only font-start observer has matching finite bounds. Production
400/401 is tested through the actual existing exactCheck function with synthetic
events (including repeat Network IDs); it is not relabeled as a 400-request native
exercise. The seventh-active-font test uses the unmodified B request method.
No notification is collapsed or exempted; no prefetch special case is added.
This closed experiment does not change any live 400/6 or route/owner policy.

Browser launches use the existing official full `/opt/google/chrome/chrome`
ELF executable, not a wrapper, and the existing normal-sandbox opener. Hash the
actual executable before any cell and before/after each successful readback;
require the same Browser.getVersion product across cells. Record only validated
product version and binary hash, not executable paths or arbitrary environment.
Normal sandbox flags are unchanged. No --no-sandbox, TLS exception, new CA,
network/OS change, package addition or alternative launcher is permitted.

All HTTP is forced through the fixed loopback proxy including loopback targets
(`proxy-bypass-list=<-loopback>`). Server has no upstream resolver/client/factory:
only two exact logical routes with GET/no credential may return fixed data.
CONNECT/upgrade and everything else receive local403 then close. CSP denies
scripts, arbitrary resources and forms. The existing Node loopback-only socket
and DNS guard is installed before Node transport/browser work. Zero upstream
is structural plus a fixed receipt; Node DNS/connect counters do not purport to
be an independent packet capture of Chrome's entire process tree. The same
previously approved launch isolation remains; no live factories are imported.

At entry, process.env is reduced to PATH/HOME/LANG/LC_ALL/TMPDIR/CHROME_PATH.
No GITHUB_TOKEN/GH_TOKEN is accepted by scope. No job token is injected by the
workflow. Other GHA/runner credential env is removed before Git children or
Chrome. Unit children have a separate safe environment; checkout credentials
are not persisted. No external host, raw CDP, URL/query, body, stderr, stack,
trace, profile, font request bytes, key or ciphertext is an artifact. The source
contains only fixed synthetic literals. The only public files are the strict
unit receipt and bounded reconstructed fixed enum/counter receipt (32KiB max).
Malformed/foreign records publish a fixed unknown fallback, not arbitrary data.
The fixture's HTTP counter buckets are fixed font/document/other; the last is
unattributed, not asserted to be a particular background service.

## Run conditions and local limits

Exact parent, one new commit/subject, create-only push event, attempt1, expected
repo/ref, clean tracked tree, all source pins, added-path inventory, both exact
runtime unit receipts and exclusive consume file must pass before any loopback
control or browser. No GitHub API call/credential or live admission is present.
The native step first verifies the real Node WOFF2 transport/negative controls
and cleanup. A Node pass never substitutes for a Chrome delivery receipt.

Workflow uses existing ubuntu-24.04 runner, Node24.19.0 then22.19.0 and recognized
locked npm ci --ignore-scripts (existing Puppeteer). Contents read only, no token
env, no persisted credentials, checkout depth2. No dispatch/schedule/call trigger.
Parent must freshly verify destination absence/exact-SHA runs zero, actual main
followers zero and this push's sole matching workflow before any later push.
Local pinned main comparison is historical, not a fresh remote state claim.

Local full approved Chrome is absent; the existing Chromium route is known to
fail normal sandbox and was not retried. Actual A/B HTTP delivery, named face,
Chrome version/hash and full wrapper lifecycle therefore remain UNVERIFIED.
Controlled models below exercise the real entry, actual B request method,
loopback server, serializer and publisher, but synthesize CDP/page replies and
are explicitly not Chrome proof. A future single reviewed GHA would decide
those cells with no staging, provider-site, PSI, Lighthouse or D1 operation.

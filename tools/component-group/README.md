# Closed Chrome component-group profile

The native helper passes one additional argument, `--disable-component-extensions-with-background-pages`, to the same pinned Chrome executable. The existing private root, AF_UNIX-only private network, descriptor checks, non-root service, renderer sandbox probe, fixed environment and one denied image remain in force. The workflow has a single create-only diagnostic ref. It has no staging, Lighthouse score, D1 or artifact publication step.

## Pinned rationale

Chrome 158.0.8127.36 defines the switch and consults it during the ordinary default component-extension startup. The test override defaults to false. On the standard branded desktop path the switch returns before the network speech extension is added. With its MV3 feature enabled that extension registers a service worker. No ordinary website service-worker, preload, prefetch or sandbox switch was added. The profile does suppress other members of the same Chrome-owned group, including eligible browser integrations such as Glic. A future score from this profile must identify this configuration. These facts establish a falsifiable component-group intervention. They do not identify the historical worker or prove the outcome on the runner.

- [Component loader, initial test override](https://github.com/chromium/chromium/blob/158.0.8127.36/chrome/browser/extensions/component_loader.cc#L117)
- [MV3 speech component registration](https://github.com/chromium/chromium/blob/158.0.8127.36/chrome/browser/extensions/component_loader.cc#L542-L550)
- [Default component loader and ordinary group entry](https://github.com/chromium/chromium/blob/158.0.8127.36/chrome/browser/extensions/component_loader.cc#L702-L730)
- [Switch, testing exceptions, return and conditional component adds](https://github.com/chromium/chromium/blob/158.0.8127.36/chrome/browser/extensions/component_loader.cc#L756-L825)
- [Switch spelling](https://github.com/chromium/chromium/blob/158.0.8127.36/chrome/common/chrome_switches.h#L242-L243)
- [MV3 speech worker manifest](https://github.com/chromium/chromium/blob/158.0.8127.36/chrome/browser/resources/network_speech_synthesis/mv3/manifest.json#L2-L4)

## Owner and dispatcher

Full root inventory precedes page grants. An unpaused startup service worker always stops before the first disposable context, including one with an exactly matched, packaged manifest. The fixed origin labels require a packaged manifest digest, key and complete entry match. The speech manifest pin matches the exact Chromium tag. The second reference manifest comes from local Chromium 154 and requires the same exact candidate package match. A known, held default-context service receives no resume, close, or broker grant. Missing or changed identity, unknown or late targets, and a conflicting session, frame or loader stop. The receipt separates a target detach from whole-process cleanup. No raw target IDs, URLs or script names are logged.

After the sandbox probe and separate one-image denial fixture, a third disposable context exclusively owns five fixed reads of a private Unix HTTP source. The site-like document contains a stylesheet, JavaScript, WOFF2 and a declarative prefetch. The source is outside Chrome, reachable by the trusted controller only. Its worker environment is restricted to PATH, LANG and TMPDIR. Each request requires the exact page/session/frame and source rules. Completion requires five independently finished source reads, one prefetch marker, five fulfillment acknowledgements and five matching browser terminals, the rendered DOM state, loaded named font and actual custom glyphs, and clean teardown. The inherited fixture CSP deliberately disallows website workers. This fixture cannot demonstrate ordinary website service-worker execution.

Run `python3 -I -B tools/component-group/controls.py` for synthetic CDP controls with real private Unix HTTP, process and filesystem cleanup. A real Chrome renderer, real browser prefetch and the effect on the startup inventory require the closed hosted step. A cleared inventory and successful fixture show that this profile worked on that run. An unverified active residual worker stops it. Neither result identifies Slot 60's origin. No fixture score is adopted.

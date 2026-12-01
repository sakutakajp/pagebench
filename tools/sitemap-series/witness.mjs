// Execute this function body in the owned top-frame isolated world after the trace seal.
// The controller must separately prove the frame/loader and document response.
export function readExistingHeading() {
  const headings = document.querySelectorAll('h1')
  if (headings.length !== 1) return {state: 'COUNT'}
  const h = headings[0]
  const rect = h.getBoundingClientRect()
  if (!h.isConnected || rect.width <= 0 || rect.height <= 0 ||
      document.visibilityState !== 'visible' || !h.checkVisibility({opacityProperty:true, visibilityProperty:true})) {
    return {state: 'INVISIBLE'}
  }
  // Reading the existing FontFaceSet never requests or loads a face.
  if (!document.fonts || document.fonts.status !== 'loaded' || document.fonts.size > 1024 ||
      Array.from(document.fonts).some(face => face.status === 'error')) return {state: 'FONT_STATE'}
  const text = h.innerText.replace(/[\t\n\r\f ]+/g,' ').replace(/^ | $/g,'')
  if (text.length === 0 || text.length > 256) return {state: 'TEXT_BOUND'}
  // Only the controller sees this bounded text. Hash/compare in memory and persist the digest alone.
  return {state:'READ',fontsSettled:true,text,lang:document.documentElement.lang,documentURL:document.URL}
}

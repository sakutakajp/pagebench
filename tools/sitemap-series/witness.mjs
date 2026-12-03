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
  const proof = {state:'READ',fontsSettled:true,text,lang:document.documentElement.lang,documentURL:document.URL}
  if (document.URL === 'https://staging.hirameki.dev/ja/security/password-generator/') {
    const fail = {state:'TOOL'}
    const main = h.closest('main#main-content')
    const one = (root, selector) => {
      const list = root?.querySelectorAll(selector)
      return list?.length === 1 ? list[0] : null
    }
    const shown = el => el?.isConnected && !el.closest('[hidden],[inert]') &&
      el.checkVisibility({opacityProperty:true,visibilityProperty:true}) && el.getClientRects().length > 0
    const result = one(document,'#p-generator-result')
    const panel = result?.parentElement?.parentElement
    if (!main || one(document,'main') !== main || !main.contains(panel) ||
        !panel.closest('div.prose') || result.tagName !== 'P' ||
        result.getAttribute('aria-label') !== '生成されたパスワード' || !shown(result)) return fail
    // Evaluate only the shape in the owned world. Return no generated text or digest.
    if (result.childNodes.length !== 1 || result.firstChild.nodeType !== 3 ||
        !/^[a-zA-Z0-9!#$%&()]{10}$/.test(result.innerText.trim()) ||
        result.firstChild.textContent.trim() !== result.innerText.trim()) return fail
    const range = document.createRange()
    range.selectNodeContents(result.firstChild)
    const boxes = [...range.getClientRects()]
    if (!boxes.length || !boxes.every(r => r.width>0 && r.height>0 && r.left>=0 && r.top>=0 &&
        r.right<=innerWidth && r.bottom<=innerHeight &&
        result.contains(document.elementFromPoint((r.left+r.right)/2,(r.top+r.bottom)/2)))) return fail
    const generate = one(document,'#p-generator-btn'), copy = one(panel,':scope > button')
    const slider = one(panel,'fieldset input[type=range]'), checks = panel.querySelectorAll('fieldset input[type=checkbox]')
    const status = one(panel,':scope > p[role=status][aria-live=polite]')
    if (!shown(generate) || !panel.contains(generate) || generate.tagName !== 'BUTTON' || generate.disabled ||
        generate.innerText.trim() !== 'パスワード生成' || !shown(copy) || copy.disabled || copy.innerText.trim() !== 'コピー' ||
        !shown(slider) || slider.disabled || slider.min !== '3' || slider.max !== '30' || slider.value !== '10' ||
        !status || status.textContent.trim() || panel.querySelector('[role=alert]') || checks.length !== 2 ||
        ![...checks].every((el,i)=>shown(el) && !el.disabled && el.checked &&
          el.closest('label')?.innerText.trim() === ['数字','記号'][i])) return fail
    proof.tool = 'PASSWORD_INITIAL_GENERATED'
    return proof
  }
  const directoryCount = {
    'https://staging.hirameki.dev/ja/font/':16,
    'https://staging.hirameki.dev/ja/image-editor/':1,
    'https://staging.hirameki.dev/ja/security/':1,
    'https://staging.hirameki.dev/ja/math/':8,
    'https://staging.hirameki.dev/ja/network/':2,
    'https://staging.hirameki.dev/ja/text/':2,
    'https://staging.hirameki.dev/ja/unicode/':2,
  }[document.URL]
  if (directoryCount) {
    const fail = {state:'DIRECTORY'}
    const main = h.closest('main#main-content')
    if (!main || document.querySelectorAll('main').length !== 1) return fail
    const cards = main.querySelectorAll('article')
    if (cards.length !== directoryCount) return fail
    const visible = el => el?.isConnected && !el.closest('[hidden],[inert]') &&
      el.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
      el.getClientRects().length > 0
    const one = (root, selector) => {
      const nodes = root.querySelectorAll(selector)
      return nodes.length === 1 ? nodes[0] : null
    }
    const hit = (rect, owner) => {
      const l = Math.max(0, rect.left), r = Math.min(innerWidth, rect.right)
      const t = Math.max(0, rect.top), b = Math.min(innerHeight, rect.bottom)
      return r-l >= 2 && b-t >= 2 && owner.contains(document.elementFromPoint((l+r)/2,(t+b)/2))
    }
    const rows = []
    for (const [i,card] of [...cards].entries()) {
      const a = one(card,'h3 > a'), time = one(card,'time'), img = one(card,'a[aria-label] > img')
      if (![card,a,time,img].every(visible) || card.querySelectorAll('a').length !== 2) return fail
      const link = img.parentElement, title = a.innerText.trim(), date = time.innerText.trim()
      const href = a.getAttribute('href'), src = img.getAttribute('src')
      if (!title || title.length>128 || !href || href.length>128 || !src || src.length>128 ||
          date.length!==10 || time.getAttribute('datetime')!==date || link.getAttribute('href')!==href ||
          link.getAttribute('aria-label')!==title || img.getAttribute('loading')!=='lazy') return fail
      if (i===0) {
        const words = [...a.childNodes].filter(n=>n.nodeType===3 && n.textContent.trim())
        if (words.length!==1 || words[0].textContent.trim()!==title || !img.complete ||
            img.naturalWidth!==1200 || img.naturalHeight!==500 || img.currentSrc!==location.origin+src ||
            !hit(img.getBoundingClientRect(),link)) return fail
        const range = document.createRange()
        range.selectNodeContents(words[0])
        const rects = [...range.getClientRects()]
        if (!rects.length || !rects.every(r=>r.top>=0 && r.left>=0 && r.bottom<=innerHeight &&
            r.right<=innerWidth && hit(r,a))) return fail
      }
      rows.push([title,href,date,src])
    }
    proof.directory=rows
    return proof
  }
  const discount = document.URL === 'https://staging.hirameki.dev/ja/math/discount-calculator/'
  if (!discount && document.URL !== 'https://staging.hirameki.dev/ja/math/percentage-calculator/') return proof

  const visible = el => {
    if (!el?.isConnected || !el.checkVisibility({opacityProperty:true, visibilityProperty:true})) return false
    const rect = el.getBoundingClientRect()
    return rect.width > 0 && rect.height > 0
  }
  const unique = (root, selector, filter = () => true) => {
    const nodes = root.querySelectorAll(selector)
    if (nodes.length > 256) return null
    const matches = Array.from(nodes).filter(filter)
    return matches.length === 1 && visible(matches[0]) ? matches[0] : null
  }
  const norm = el => el.innerText.trim().replace(/[\t\n\r\f ]+/g, ' ')
  const fail = {state:'CALCULATOR'}
  const marker = unique(document, 'div.prose p > strong:first-child', el => el.textContent === '結果：')
  if (!marker) return fail
  const sentence = marker.parentElement
  const card = sentence.parentElement
  const panel = card.parentElement
  const value = sentence.lastElementChild
  const expected = discount ? '1000' : '0'
  if (panel.tagName !== 'DIV' || !panel.closest('div.prose') ||
      sentence.children.length !== 2 || value.tagName !== 'STRONG' || !visible(value) ||
      norm(value) !== expected || norm(sentence) !== (discount ?
        '結果：1000から 0％ 割引きした数字は 1000 です。' : '結果：1000の 0％ は 0 です。')) return fail

  const amount = unique(panel, discount ? 'input#discount-amount' : 'input', el => el.type === 'text')
  const range = unique(panel, 'input[type="range"]')
  const percentButton = unique(panel, 'button', el => norm(el) === '0％')
  const amountLabel = unique(panel, 'label', el => norm(el) === '計算したい数字を入力してください。')
  if (!amount || amount.disabled || amount.value !== '1000' || !amountLabel ||
      !range || range.disabled || range.min !== '0' || range.max !== '10000' || range.value !== '1000' ||
      !percentButton || percentButton.disabled) return fail
  if (discount) {
    const rate = unique(panel, 'input#discount-percent')
    if (!rate || rate.disabled || rate.type !== 'text' || rate.value !== '0' ||
        rate.getAttribute('aria-invalid') !== 'false' || card.getAttribute('role') !== 'status' ||
        panel.querySelector('[role="alert"], #discount-percent-error') ||
        !unique(panel,'label[for="discount-percent"]', el => norm(el) === '割引率（0〜100％・小数可）')) return fail
  }
  proof.calculator = discount ? 'DISCOUNT_1000_AT_0' : 'PERCENTAGE_1000_AT_0'
  return proof
}

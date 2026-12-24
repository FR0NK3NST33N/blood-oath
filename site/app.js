const menu = document.querySelector('#menu')
const nav = document.querySelector('nav')
menu.onclick = () =>
  menu.setAttribute('aria-expanded', nav.classList.toggle('open'))
const current = nav.querySelector('[aria-current]')
if (current.offsetTop > nav.clientHeight - 50)
  nav.scrollTop = current.offsetTop - 120

const outline = [...document.querySelectorAll('.outline a')]
function highlight() {
  const atEnd =
    scrollY > 0 &&
    scrollY + innerHeight >= document.documentElement.scrollHeight - 2
  const active = atEnd
    ? outline.at(-1)
    : outline.findLast(
        (link) =>
          document.getElementById(link.hash.slice(1)).getBoundingClientRect()
            .top <= 120,
      ) || outline[0]
  for (const link of outline) link.classList.toggle('active', link === active)
}
addEventListener('scroll', highlight, { passive: true })
highlight()

for (const block of document.querySelectorAll('.code')) {
  const button = block.querySelector('button')
  if (!button) continue
  const code = block.querySelector('code')
  const raw = code.textContent
  if (document.body.classList.contains('index')) {
    code.replaceChildren()
    raw.split('\n').forEach((line, i) => {
      const span = document.createElement('span')
      span.className = 'command'
      span.textContent = line
      if (i) code.append('\n')
      code.append(span)
    })
  }
  const original = button.innerHTML
  let reset
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(raw)
      button.textContent = 'Copied!'
    } catch {
      const range = document.createRange()
      range.selectNodeContents(code)
      getSelection().removeAllRanges()
      getSelection().addRange(range)
      button.textContent = 'Selected'
    }
    clearTimeout(reset)
    reset = setTimeout(() => (button.innerHTML = original), 1600)
  }
}

const dialog = document.querySelector('dialog')
const input = dialog.querySelector('input')
const results = document.querySelector('#results')
function search() {
  const terms = input.value.toLowerCase().trim().split(/\s+/)
  const matches = window.docs
    .map((item) => {
      const label = [item.title, item.section].filter(Boolean).join(' / ')
      const score = terms.map((term) =>
        label.toLowerCase().includes(term)
          ? 4
          : item.content.toLowerCase().includes(term)
            ? 1
            : 0,
      )
      return {
        ...item,
        label,
        rank: score.includes(0) ? 0 : score.reduce((a, b) => a + b),
      }
    })
    .filter((item) => item.rank && (terms[0] || !item.section))
    .sort((a, b) => b.rank - a.rank)
  results.replaceChildren()
  for (const item of matches) {
    const link = document.createElement('a')
    link.href = item.url
    const group = document.createElement('small')
    group.textContent = item.group
    link.append(group, item.label)
    link.onclick = () => dialog.close()
    results.append(link)
  }
  if (!matches.length) results.innerHTML = '<p>No matching documentation.</p>'
  results.scrollTop = 0
}
input.oninput = search
const trigger = document.querySelector('#search')
if (!/Mac|iPhone|iPad/.test(navigator.platform))
  trigger.querySelector('kbd').textContent = 'Ctrl K'
trigger.onclick = () => {
  if (nav.classList.contains('open')) menu.click()
  input.value = ''
  search()
  dialog.showModal()
}
dialog.onclick = (e) => {
  if (e.target === dialog) dialog.close()
}
document.addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    trigger.click()
  }
  if (e.key === 'Escape' && nav.classList.contains('open')) menu.click()
  if (!dialog.open) return
  if (e.key === 'Enter' && e.target === input) {
    e.preventDefault()
    results.firstElementChild?.click()
  }
  if (['ArrowDown', 'ArrowUp'].includes(e.key)) {
    e.preventDefault()
    if (e.target === input) results.querySelector('a')?.focus()
    else
      (e.key === 'ArrowDown'
        ? e.target.nextElementSibling
        : e.target.previousElementSibling || input
      )?.focus()
  }
})

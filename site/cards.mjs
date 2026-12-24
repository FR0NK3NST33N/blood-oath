import { readFileSync } from 'node:fs'
import { Resvg } from '@resvg/resvg-js'
import opentype from 'opentype.js'

const font = (name, weight) => opentype.loadSync(
  `node_modules/@fontsource/${name}/files/${name}-latin-${weight}-normal.woff`,
)
const display = font('anton', 400)
const mono = font('ibm-plex-mono', 600)
const mark = readFileSync('mark.svg', 'utf8').replace('<svg', '<svg x="72" y="61" width="40" height="50"')
// Render the textured print once. Outlined type keeps the build independent of system fonts.
const print = new Resvg(readFileSync('print.svg'), {
  fitTo: { mode: 'width', value: 480 },
}).render().asPng().toString('base64')

function lettering(font, text, x, y, size, color = '#f4f2ee') {
  const path = font.getPath(text, x, y, size)
  path.fill = color
  return path.toSVG()
}

function titleLines(title) {
  const width = (line) => display.getAdvanceWidth(line, 110)
  if (width(title) <= 600) return [title]
  const words = title.split(' ')
  const options = words.slice(1).map((_, i) =>
    [words.slice(0, i + 1).join(' '), words.slice(i + 1).join(' ')])
  const longest = (lines) => Math.max(...lines.map(width))
  return options.sort((a, b) => longest(a) - longest(b))[0] || [title]
}

export function renderCard(title, group) {
  const lines = titleLines(title.toUpperCase())
  const width = Math.max(...lines.map(line => display.getAdvanceWidth(line, 1)))
  const size = Math.min(lines.length === 1 ? 138 : 116, 600 / width)
  const text = lines.map((line, i) => lettering(display, line, 70,
    448 + (i - (lines.length - 1) / 2) * size * 1.13, size)).join('')
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1200" height="630">
    <rect width="1200" height="630" fill="#090909"/>
    <image x="699" y="55" width="480" height="520" xlink:href="data:image/png;base64,${print}"/>
    ${mark}
    ${lettering(display, 'BLOOD OATH', 130, 105, 44)}
    ${lettering(mono, '/ DOCS', 346, 100, 25, '#aaa6a3')}
    <path d="M72 157H680" stroke="#363333" stroke-width="2"/>
    ${lettering(mono, group.toUpperCase(), 72, 232, 29, '#ff4058')}
    ${text}
  </svg>`
  return new Resvg(svg).render().asPng()
}

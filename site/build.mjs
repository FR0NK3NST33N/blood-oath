import {
  readFileSync,
  writeFileSync,
  mkdirSync,
  copyFileSync,
  existsSync,
} from 'node:fs'
import { createHash } from 'node:crypto'
import { renderCard } from './cards.mjs'
import descriptions from './descriptions.json' with { type: 'json' }
import { dirname, join } from 'node:path'
import { Marked } from 'marked'
import GithubSlugger, { slug } from 'github-slugger'

const repo = 'https://github.com/FR0NK3NST33N/blood-oath'
const read = (path) => readFileSync(path, 'utf8')
const write = (path, data) => writeFileSync('dist/' + path, data)
const copy = (path, name = path) => copyFileSync(path, 'dist/' + name)
mkdirSync('dist/cards', { recursive: true })
const site = 'https://fr0nk3nst33n.github.io/blood-oath/'
const escapeHtml = (text) => text.replaceAll('&', '&amp;')
  .replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')

function metadata(page) {
  const { id, title, group, url } = page
  const description = descriptions[id]
  if (!description?.trim()) throw Error('Missing page description for ' + id)
  const home = id === 'index'
  const label = home ? 'Authentication & sessions' : title
  const image = renderCard(label, group)
  const version = createHash('sha256').update(image).digest('hex').slice(0, 12)
  const path = 'cards/' + id + '-' + version + '.png'
  write(path, image)
  return {
    pageTitle: escapeHtml(home ? 'Blood Oath Docs · ' + label : title + ' · Blood Oath Docs'),
    canonical: home ? site : site + url,
    description: escapeHtml(description),
    image: site + path,
    imageAlt: escapeHtml('Blood Oath Docs · ' + group + ' · ' + label),
  }
}

for (const file of ['style.css', 'app.js', 'mark.svg', 'print.svg']) copy(file)
for (const [font, weight] of [
  ['anton', 400],
  ['ibm-plex-mono', 400],
  ['ibm-plex-mono', 600],
]) {
  const dir = 'node_modules/@fontsource/' + font
  copy(dir + '/LICENSE', font + '-LICENSE.txt')
  copy(
    dir + '/files/' + font + '-latin-' + weight + '-normal.woff2',
    font + weight + '.woff2',
  )
}
copy('node_modules/lucide-static/LICENSE', 'lucide-LICENSE.txt')
const icon = (name) =>
  read('node_modules/lucide-static/icons/' + name + '.svg').replace(
    '<svg',
    '<svg aria-hidden="true"',
  )
const groups = {
  'Getting started': [
    ['index', 'Introduction', 'book-open', 'site/introduction.md'],
    ['library', 'Install the library', 'download', 'docs/embedded.md'],
    ['setup', 'Run from source', 'terminal', '#Run locally'],
    ['releases', 'Server releases', 'package', 'docs/releases.md'],
    ['demo', 'Playground', 'flask-conical', '#Try the example app'],
  ],
  Integration: [
    ['embed', 'Embed in Blood', 'code-xml', '#Embed Oath in a Blood service'],
    [
      'projects',
      'Protected routes',
      'lock-keyhole',
      'examples/blood-api/README.md',
    ],
    ['server', 'Standalone server', 'server', 'apps/server/README.md'],
    ['hosted-ui', 'Hosted UI', 'panels-top-left', 'docs/hosted-ui.md'],
    ['subjects', 'User & service identities', 'contact', 'docs/subjects.md'],
    ['issuer', 'OAuth issuer', 'ticket', 'docs/issuer.md'],
    ['openid-provider', 'OpenID provider', 'badge-check', 'docs/openid-provider.md'],
    ['mcp', 'MCP authorization', 'ticket', 'docs/mcp.md'],
    ['openauth', 'OpenAuth comparison', 'columns-2', 'docs/openauth.md'],
    ['api-keys', 'API keys', 'key-square', 'docs/api-keys.md'],
    ['storage', 'Storage', 'database', 'docs/storage.md'],
    ['configuration', 'Configuration', 'settings-2', 'docs/configuration.md'],
  ],
  Authentication: [
    ['email', 'Email & recovery', 'mail', '#Email verification and recovery'],
    ['social', 'Social sign-in', 'users', '#Social sign-in'],
    ['apple', 'Sign in with Apple', 'smartphone', 'docs/apple.md'],
    ['passkeys', 'Passkeys', 'key', 'docs/passkeys.md'],
    ['oidc', 'OpenID Connect', 'key-round', 'docs/oidc.md'],
    ['mfa', 'Two-step sign-in', 'fingerprint', '#Two-step sign-in'],
    ['events', 'Auth events', 'activity', 'docs/events.md'],
  ],
  'Backend clients': [
    ['clients', 'Overview', 'blocks', '#Use Oath from another backend'],
    ['typescript', 'Node.js', 'file-code', 'clients/typescript/README.md'],
    ['go', 'Go', 'file-code', 'clients/go/README.md'],
    ['dotnet', 'ASP.NET Core', 'file-code', 'clients/dotnet/README.md'],
    ['rust', 'Rust', 'file-code', 'clients/rust/README.md'],
  ],
  Reference: [
    ['api', 'Library API', 'braces', '#Library API'],
    ['http', 'HTTP endpoints', 'network', '#HTTP'],
    ['contract', 'Session contract', 'file-json', 'contracts/v1/README.md'],
    ['limits', 'Rate limits', 'gauge', '#HTTP rate limits'],
    ['defaults', 'Defaults & limits', 'list', '#Defaults and limits'],
    ['testing', 'Verification', 'check-check', '#Verification'],
    ['security', 'Security policy', 'shield-check', 'SECURITY.md'],
    ['contributing', 'Contributing', 'git-pull-request', 'CONTRIBUTING.md'],
  ],
}
const sections = new Map()
let current
for (const line of read('../README.md').split('\n')) {
  if (/^## |^### (Two-step sign-in|Optional email routes)$/.test(line)) {
    current = line.replace(/^#+ /, '')
    sections.set(current, [])
  } else if (current) sections.get(current).push(line)
}
const section = (name) =>
  sections.get(name).join('\n').replace(/^### /gm, '## ')
const pages = Object.entries(groups).flatMap(([group, items]) =>
  items.map(([id, title, symbol, source]) => {
    const heading = source.startsWith('#') && source.slice(1)
    const file = heading ? 'README.md' : source
    let md = heading
      ? section(heading)
      : read('../' + file).replace(/^# .*\n/, '')
    if (id === 'http')
      md +=
        '\n## Optional email routes\n' +
        section('Optional email routes') +
        '\nSee also [two-step sign-in](#two-step-sign-in).'
    return {
      group,
      id,
      title,
      symbol,
      file,
      heading,
      md: md.trim(),
      url: id + '.html',
    }
  }),
)
const links = new Map([['README.md', 'index.html']])
for (const p of pages) {
  links.set(p.file + (p.heading ? '#' + slug(p.heading) : ''), p.url)
  for (const [, title] of p.md.matchAll(/^##+ (.+)$/gm)) {
    const anchor = '#' + slug(title)
    links.set(p.file + anchor, p.url + anchor)
  }
}
function resolve(file, href) {
  if (/^https?:/.test(href)) return href
  const [path, hash] = href.split('#')
  const target = path ? join(dirname(file), path) : file
  const anchor = hash ? '#' + hash : ''
  if (links.has(target + anchor)) return links.get(target + anchor)
  if (!path) return href
  if (!existsSync('../' + target)) throw Error('Missing file ' + target)
  return (links.get(target) || repo + '/blob/main/' + target) + anchor
}
const template = read('template.html').replace(
  /@icon\(([\w-]+)\)/g,
  (_, name) => icon(name),
)
const search = []
for (const [i, p] of pages.entries()) {
  const headings = []
  const slugger = new GithubSlugger()
  const marked = new Marked({
    renderer: {
      heading({ depth, text, tokens }) {
        const id = slugger.slug(text)
        headings.push({ id, text, depth })
        return `<h${depth} id="${id}"><a href="#${id}">${this.parser.parseInline(tokens)}</a></h${depth}>`
      },
      link({ href, tokens }) {
        return `<a href="${resolve(p.file, href)}">${this.parser.parseInline(tokens)}</a>`
      },
      code({ lang, text }) {
        const safe = text.replaceAll('&', '&amp;').replaceAll('<', '&lt;')
        const file = /^(?:blood|json) ([\w.-]+\.(?:blood|json))$/.exec(lang)?.[1]
        const command = /^sh ([\w -]+)$/.exec(lang)?.[1]
        const output = lang === 'text Output'
        const languages = {
          sh: 'Terminal', bash: 'Bash', blood: 'Blood', json: 'JSON',
          ts: 'TypeScript', js: 'JavaScript', go: 'Go', rust: 'Rust',
          csharp: 'C#', sql: 'SQL', nginx: 'NGINX', text: 'Text',
        }
        const label = file || command || (output ? 'Output' : languages[lang] || lang || 'Code')
        const symbol = file ? 'file-code' : output ? 'text-align-start' : 'terminal'
        const copyButton = output ? '' : `<button aria-label="Copy ${file || command || 'code'}">${icon('copy')}</button>`
        return `<div class="code${output ? ' output' : ''}"><div class="toolbar">${icon(symbol)}${label}${copyButton}</div><pre><code>${safe}</code></pre></div>`
      },
    },
  })
  const body = marked
    .parse(p.md)
    .replaceAll('<table>', '<div class="table"><table>')
    .replaceAll('</table>', '</table></div>')
  if (/<p>\||<\/thead>\s*<\/table>/.test(body)) {
    throw Error(p.file + ' has an incomplete Markdown table on ' + p.url)
  }

  const nav = Object.keys(groups)
    .map(
      (group) =>
        `<h2>${group}</h2>` +
        pages
          .filter((q) => q.group === group)
          .map(
            (q) =>
              `<a href="${q.url}" ${p === q ? 'aria-current="page"' : ''}>${icon(q.symbol)}${q.title}</a>`,
          )
          .join(''),
    )
    .join('')
  const toc = headings
    .map(({ depth, id, text }) => {
      const nesting = depth === 3 ? ' class="subsection"' : ''
      return `<a${nesting} href="#${id}">${text}</a>`
    })
    .join('')
  const pager = [pages[i - 1], pages[i + 1]]
    .map((q, j) =>
      q
        ? `<a href="${q.url}">${j ? 'Next →' : '← Previous'}<strong>${q.title}</strong></a>`
        : '<span></span>',
    )
    .join('')
  const data = {
    ...p,
    ...metadata(p),
    nav,
    toc,
    pager,
    body,
    source: repo + '/edit/main/' + p.file,
    repo,
  }
  write(
    p.url,
    template.replace(/{{(\w+)}}/g, (_, key) => data[key]),
  )
  p.md.split(/^##+ /m).forEach((content, n) => {
    const h = headings[n - 1]
    search.push({
      title: p.title,
      group: p.group,
      section: h?.text,
      url: p.url + (h ? '#' + h.id : ''),
      content,
    })
  })
}
const targets = new Set()
const references = []
for (const { url } of pages) {
  const html = read('dist/' + url)
  targets.add(url)
  for (const [, id] of html.matchAll(/ id="([^"]+)"/g))
    targets.add(url + '#' + id)
  for (const [, href] of html.matchAll(/<a [^>]*href="([^"]+)"/g)) {
    if (!href.startsWith('https:') && !href.startsWith('http:')) {
      references.push([url, href.startsWith('#') ? url + href : href])
    }
  }
}
for (const [url, target] of references) {
  if (!targets.has(target)) throw Error(url + ' links to missing ' + target)
}
write('search.js', 'window.docs = ' + JSON.stringify(search))
console.log('Built ' + pages.length + ' pages')

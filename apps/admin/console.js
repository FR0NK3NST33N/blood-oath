'use strict'
const $ = (selector) => document.querySelector(selector)
const main = $('main')
const dialog = $('dialog')
let key = '',
  selected = '',
  pending = '',
  audit = false,
  query = ''
let generation = 0

function lock() {
  generation++
  key = selected = pending = query = ''
  audit = false
  dialog.close()
  $('#target').textContent = ''
  main.replaceChildren()
  main.hidden = $('#lock').hidden = true
  $('#gate').hidden = false
  $('#key').value = $('#notice').textContent = ''
  $('#key').focus()
}

function select(id) {
  selected = id
  for (const el of main.querySelectorAll('[data-user]')) {
    el.setAttribute('aria-pressed', el.dataset.user === id)
  }
  for (const card of main.querySelectorAll('article')) card.hidden = card.id !== id
  $('aside').scrollTop = 0
}

function filter() {
  let found = false
  for (const row of main.querySelectorAll('button.row')) {
    row.hidden = !(row.textContent + row.dataset.user)
      .toLowerCase()
      .includes(query.trim().toLowerCase())
    if (!row.hidden) found = true
  }
  $('#empty').hidden = found
}

function tab(history) {
  audit = history
  $('#accounts').hidden = history
  $('#events').hidden = !history
  $('#history').setAttribute('aria-pressed', history)
  $('#directory').setAttribute('aria-pressed', !history)
}

async function update(id = '') {
  const current = ++generation
  const headers = { Authorization: 'Bearer ' + key }
  $('#notice').textContent = ''
  try {
    let message = ''
    if (id) {
      const reply = await fetch('/revoke', { method: 'POST', headers, body: id })
      if (current !== generation) return
      if (reply.status === 404) message = id + ' is no longer active.'
      else if (reply.ok) message = id + ' revoked.'
      else throw Error()
    }
    const response = await fetch('/view', { headers })
    const body = await response.text()
    if (current !== generation) return
    if (response.status === 401) {
      lock()
      $('#notice').textContent = 'Key rejected. Use the current demo key.'
      return
    }
    if (!response.ok) throw Error()
    main.innerHTML = body
    for (const t of main.querySelectorAll('time')) {
      const date = new Date(Number(t.dataset.ts) * 1000)
      t.dateTime = date.toISOString()
      t.title = date.toString()
      t.textContent = date.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    }
    select(selected || $('article').id)
    tab(audit)
    $('input[type=search]').value = query
    filter()
    $('#gate').hidden = true
    main.hidden = $('#lock').hidden = false
    $('#notice').textContent = message
  } catch {
    if (current === generation)
      $('#notice').textContent = 'Could not verify state. Check the server and refresh.'
  }
}

$('#gate').onsubmit = (event) => {
  event.preventDefault()
  key = $('#key').value.trim()
  $('#key').value = ''
  update()
}
$('#lock').onclick = lock
window.addEventListener('pagehide', lock)
main.oninput = (event) => {
  query = event.target.value
  filter()
}
main.onclick = (event) => {
  const button = event.target.closest('button')
  if (!button) return
  $('#notice').textContent = ''
  if (button.dataset.user) {
    select(button.dataset.user)
    if (matchMedia('(max-width: 900px)').matches) $('aside').scrollIntoView()
  }
  if (button.id === 'directory' || button.id === 'history') tab(button.id === 'history')
  if (button.id === 'refresh') update()
  if (button.dataset.revoke) {
    pending = button.dataset.revoke
    $('#target').textContent =
      $('article:not([hidden]) h2').textContent +
      ' · ' +
      button.parentElement.querySelector('b').textContent +
      ' · ' +
      pending
    dialog.showModal()
  }
}
$('#cancel').onclick = () => dialog.close()
$('#confirm').onclick = () => {
  dialog.close()
  update(pending)
}

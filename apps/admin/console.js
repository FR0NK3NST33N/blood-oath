'use strict'
const $ = (selector) => document.querySelector(selector)
const main = $('main')
const dialog = $('dialog')
let key = '',
  selected = '',
  pending = null,
  audit = false,
  query = ''
let generation = 0

function lock() {
  generation++
  key = selected = query = ''
  pending = null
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

async function update(change, approval) {
  const current = ++generation
  const headers = { Authorization: 'Bearer ' + key }
  $('#notice').textContent = ''
  try {
    let message = ''
    if (change) {
      const reply = await fetch('/change', {
        method: 'POST',
        headers: { ...headers, 'Content-Type': 'application/json', 'X-Oath-Approval': approval },
        body: JSON.stringify(change),
      })
      if (current !== generation) return
      if (reply.status === 403) message = 'Check your role and approval key.'
      else if (reply.status === 409)
        message = 'Account or session changed. Review the latest state.'
      else if (reply.ok) message = actions[change.action][2]
      else throw Error()
    }
    const response = await fetch('/view', { headers })
    const body = await response.text()
    if (current !== generation) return
    if (response.status === 401) {
      lock()
      $('#notice').textContent = 'Key rejected. Use the current operator key.'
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
    select(
      document.getElementById(selected)?.matches('article') ? selected : $('article')?.id || '',
    )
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
    if (!document.getElementById(button.dataset.user)?.matches('article')) {
      $('#notice').textContent = 'This account is no longer available.'
      return
    }
    select(button.dataset.user)
    if (matchMedia('(max-width: 900px)').matches) $('aside').scrollIntoView()
  }
  if (button.id === 'directory' || button.id === 'history') tab(button.id === 'history')
  if (button.id === 'refresh') update()
  if (button.dataset.action) {
    const action = button.dataset.action
    const [title, effect] = actions[action]
    const session = button.dataset.revoke || ''
    pending = { action, user_id: selected, session_id: session }
    $('#question').textContent = title + '?'
    $('#confirm').textContent = title
    $('#effect').textContent = effect
    $('#target').textContent =
      $('article:not([hidden]) h2').textContent +
      ' · ' +
      selected +
      (session
        ? ' · ' + button.parentElement.querySelector('b').textContent + ' · ' + session.slice(0, 10)
        : '')
    $('#typing').hidden = action !== 'delete'
    $('#approval-label').hidden = $('.overview').dataset.demo === 'true'
    $('#reason').value = ''
    $('#confirm').disabled = true
    dialog.showModal()
  }
}
const actions = {
  revoke: ['Revoke session', 'Other devices will stay signed in.', 'Session revoked.'],
  suspend: [
    'Suspend account',
    'End all sessions and block new sign-ins until access is restored.',
    'Account suspended.',
  ],
  restore: [
    'Restore access',
    'Allow sign-in again. Previous sessions remain revoked.',
    'Access restored.',
  ],
  delete: [
    'Delete account',
    'Permanently remove this account, linked identities and credentials. Audit events remain. This cannot be undone.',
    'Account deleted.',
  ],
}
dialog.oninput = () => {
  $('#confirm').disabled =
    !$('#reason').value ||
    (!$('#typing').hidden && $('#confirmation').value !== pending.user_id) ||
    (!$('#approval-label').hidden && !$('#approval').value)
}
dialog.onclose = () => {
  $('#approval').value = $('#confirmation').value = ''
  pending = null
}
$('#cancel').onclick = () => dialog.close()
$('#confirm').onclick = () => {
  const change = { ...pending, reason: $('#reason').value, confirmation: $('#confirmation').value }
  const approval = $('#approval').value.trim()
  dialog.close()
  update(change, approval)
}

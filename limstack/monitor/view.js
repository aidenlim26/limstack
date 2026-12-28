const $ = (id) => document.getElementById(id)
const token = location.hash.slice(1) || sessionStorage.limstack
if (token) sessionStorage.limstack = token
history.replaceState(null, '', '/')
let snapshot,
  selected,
  focus,
  filter = 'All',
  offline = false,
  request,
  timer
const clock = (at) => new Date(at * 1000).toLocaleTimeString('en-GB')
const date = (at) => new Date(at * 1000).toLocaleString('en-GB')
const age = (at) => {
  if (!at) return '—'
  const seconds = Math.max(0, Math.floor(snapshot.now - at))
  if (seconds < 60) return seconds + 's ago'
  if (seconds < 3600) return Math.floor(seconds / 60) + 'm ago'
  if (seconds < 86400) return Math.floor(seconds / 3600) + 'h ago'
  return Math.floor(seconds / 86400) + 'd ago'
}
function node(tag, value, cls) {
  const el = document.createElement(tag)
  el.textContent = value
  if (cls) el.className = cls
  return el
}
function attention(w) {
  return (
    w.failedCheck ||
    [
      'Failed',
      'Error',
      'Interrupted',
      'Unconfirmed',
      'Unknown',
      'Unassigned',
    ].includes(w.status)
  )
}
function status(w) {
  return offline && ['Active', 'Waiting'].includes(w.status)
    ? 'Unknown'
    : w.status
}
const symbols = {
  Lead: 'M3 8l4 3 5-8 5 8 4-3-2 10H5z M6 21h12',
  Worker: 'M9 6 3 12l6 6m6-12 6 6-6 6M13 4l-2 16',
  Subagent: 'M5 6v12m0-6h6l5-5m-5 5 5 5M3 3h4v4H3zm12 1h5v5h-5zm0 11h5v5h-5z',
  Verifier: 'M12 2l8 4v6q0 6-8 10-8-4-8-10V6zM8 12l3 3 5-6',
  Result: 'M2 12h5m10 0h5M7 12a5 5 0 1 0 10 0 5 5 0 1 0-10 0',
}
function svg(tag, attrs) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [attr, v] of Object.entries(attrs)) el.setAttribute(attr, v)
  return el
}
function stage(w) {
  if (w.failedCheck) return 'Check failed'
  if (w.role === 'Result') return w.status
  if (w.tip && !['Active', 'Waiting'].includes(status(w))) return 'Published'
  if (w.key === 'lead' && status(w) === 'Finished') return 'Turn finished'
  return status(w)
}
function role(w) {
  if (w.role === 'Lead') return w.key === 'lead' ? 'Lead agent' : 'Lead-owned'
  if (w.role === 'Worker') return 'Worker'
  if (w.role === 'Verifier') return 'Verifier'
  if (w.role === 'Result') return 'Result'
  return 'Subagent'
}
function assignment(w) {
  return (
    w.assignment ||
    w.outcome ||
    (w.role === 'Lead'
      ? 'Coordinate the run and check the combined work.'
      : 'Waiting for an assignment brief.')
  )
}
function lastAction(w) {
  const latest = w.events.at(-1)
  const progress = w.updates?.at(-1)
  if (w.role === 'Result')
    return w.tip ? 'Local commit ' + w.tip.slice(0, 8) : 'Awaiting approval'
  if (w.failedCheck) return 'Last observed check failed'
  if (
    w.tip &&
    w.checks.length &&
    ['Finished', 'Run closed'].includes(status(w))
  )
    return (
      w.checks.length +
      (w.checks.length === 1 ? ' check passed' : ' checks passed')
    )
  if (progress && ['Active', 'Waiting'].includes(status(w))) return progress[1]
  const activity = {
    'Tool · exec_command': 'Running a command',
    'Tool · exec': 'Using local tools',
    'Tool · apply_patch': 'Editing files',
    'Tool returned': 'Tool completed',
    'Tool · wait_agent': 'Waiting for agents',
    'Tool · send_input': 'Sending an update',
    'Tool · send_message': 'Sending an update',
    'Tool · list_agents': 'Checking workers',
  }
  return (
    activity[latest?.[1]] ||
    latest?.[1] ||
    (w.tip ? 'Branch published' : 'No recorded activity')
  )
}
const cards = new Map()
const wires = svg('svg', { id: 'links', 'aria-hidden': 'true' })
const compact = matchMedia('(max-width:680px)')
let layers = [],
  topology
function connect() {
  const origin = $('board').getBoundingClientRect()
  const links = []
  const point = (x, y) => [Math.round(x - origin.x), Math.round(y - origin.y)]
  function wire(d, tone) {
    links.push(
      svg('path', {
        d,
        stroke: tone,
        'stroke-width': 1.6,
        fill: 'none',
        'stroke-linejoin': 'round',
      }),
    )
  }
  for (const [i, layer] of layers.entries()) {
    if (!i) continue
    const previous = layers[i - 1].map((w) =>
      cards.get(w.key).getBoundingClientRect(),
    )
    const targets = layer.map((w) => cards.get(w.key).getBoundingClientRect())
    const tone = '#77859e'
    if (compact.matches) {
      const [x, y] = point(origin.x + 5, previous[0].bottom)
      const bottom = point(0, targets.at(-1).top + 22)[1]
      wire('M' + x + ' ' + y + 'V' + bottom, tone)
      targets.forEach((t) => {
        const [tx, ty] = point(t.left, t.top + 22)
        wire('M' + x + ' ' + ty + 'H' + tx, tone)
      })
      continue
    }
    const split =
      (Math.max(...previous.map((p) => p.bottom)) + targets[0].top) / 2 -
      origin.y
    const xs = []
    for (const from of previous) {
      const [x, y] = point(from.left + from.width / 2, from.bottom)
      xs.push(x)
      wire('M' + x + ' ' + y + 'V' + split, tone)
    }
    for (const t of targets) {
      const [x, y] = point(t.left + t.width / 2, t.top)
      xs.push(x)
      wire('M' + x + ' ' + split + 'V' + (y - 6), tone)
      links.push(
        svg('path', {
          d: 'M' + (x - 4) + ' ' + (y - 7) + 'h8l-4 6Z',
          fill: tone,
        }),
      )
    }
    wire('M' + Math.min(...xs) + ' ' + split + 'H' + Math.max(...xs), tone)
  }
  wires.replaceChildren(...links)
}
const sizeObserver = new ResizeObserver(connect)
sizeObserver.observe($('board'))
function graph(rows, run) {
  const lead = rows.filter((w) => w.key === 'lead')
  const reviewers = rows.filter((w) => w.role === 'Verifier')
  const pool = rows.filter((w) => w.key !== 'lead' && w.role !== 'Verifier')
  const result = run?.result
    ? [
        {
          key: 'result',
          role: 'Result',
          agent: '',
          status: 'Finished',
          tip: run.result,
          assignment: 'One verified local commit',
          paths: [],
          needs: [],
          events: [[run.at, 'Result committed']],
          checks: [],
          at: run.at,
          thread: '',
          branch: 'limstack/' + run.name + '/result',
        },
      ]
    : []
  const next = [lead]
  const done = new Set()
  let waiting = pool.slice()
  while (waiting.length) {
    const ready = waiting.filter((w) => w.needs.every((k) => done.has(k)))
    if (!ready.length) {
      next.push(waiting)
      break
    }
    next.push(ready)
    for (const w of ready) done.add(w.key)
    waiting = waiting.filter((w) => !done.has(w.key))
  }
  next.push(reviewers, result)
  layers = next.filter((l) => l.length)
  const signature = JSON.stringify([
    run?.key,
    layers.map((l) => l.map((w) => w.key)),
  ])
  if (signature !== topology) {
    topology = signature
    const board = $('board')
    const blocks = []
    for (const group of layers) {
      const tier = node('div', '', 'tier')
      for (const w of group) {
        let card = cards.get(w.key)
        if (!card) {
          card = node('button', '', 'agent')
          card.dataset.key = w.key
          card.setAttribute('aria-controls', 'detail')
          card.append(
            node('span', '', 'top'),
            node('span', '', 'name'),
            node('span', '', 'job'),
            node('span', '', 'base'),
          )
          card.onclick = () => {
            focus = w.key
            $('copy').textContent = 'Copy thread ID'
            const entry = layers.flat().find((v) => v.key === focus)
            for (const [key, b] of cards)
              b.setAttribute('aria-pressed', String(key === focus))
            inspect(entry)
          }
          cards.set(w.key, card)
        }
        tier.append(card)
      }
      blocks.push(tier)
    }
    for (const [key, b] of cards)
      if (!layers.flat().some((w) => w.key === key)) {
        cards.delete(key)
        b.remove()
      }
    if (!blocks.length)
      blocks.push(
        node(
          'div',
          run
            ? 'No agents match this filter.'
            : 'Waiting for the first assignment.',
          'empty',
        ),
      )
    board.replaceChildren(wires, ...blocks)
  }
  for (const w of layers.flat()) {
    const card = cards.get(w.key)
    card.dataset.role = w.role
    card.setAttribute('aria-pressed', String(focus === w.key))
    const [top, name, job, base] = card.children
    const badge = node('span', role(w), 'badge')
    const icon = svg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' })
    icon.append(
      svg('path', {
        d: symbols[w.role] || symbols.Worker,
        fill: 'none',
        stroke: 'currentColor',
        'stroke-width': 1.8,
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round',
      }),
    )
    badge.prepend(icon)
    const indicator = node('span', status(w), 'state')
    indicator.dataset.status = status(w)
    top.replaceChildren(badge, indicator)
    name.textContent =
      w.key === 'lead' ? 'Lead' : w.role === 'Result' ? 'Result commit' : w.key
    if (w.agent && w.agent !== w.key) name.append(node('small', w.agent))
    job.textContent = assignment(w)
    job.title = job.textContent
    const time = node('time', age(w.at))
    const action = node('span', lastAction(w))
    base.replaceChildren(action, time)
    if (w.tip && w.role !== 'Result')
      base.append(node('span', 'Pushed ' + w.tip.slice(0, 7), 'revision'))
    if (w.needs.length)
      base.append(node('span', 'Needs ' + w.needs.join(' + ')))
  }
  connect()
}
function inspect(w) {
  const detail = $('detail')
  const scroll = detail.scrollTop
  detail.hidden = !w
  if (!w) return
  const selector = $('assignment')
  const options = layers
    .flat()
    .map((x) => [x.key, x.key + (x.agent ? ' / ' + x.agent : '')])
  if (selector.dataset.items !== JSON.stringify(options)) {
    selector.replaceChildren(...options.map(([k, name]) => new Option(name, k)))
    selector.dataset.items = JSON.stringify(options)
  }
  selector.value = w.key
  selector.onchange = () => {
    focus = selector.value
    render()
  }
  $('title').textContent =
    w.key + ' / ' + (w.agent || (w.role === 'Lead' ? 'Lead session' : w.role))
  $('brief').textContent = assignment(w)
  const fields = [
    ['Owner', w.agent || w.role],
    ['Latest', w.updates?.at(-1)?.[1] || lastAction(w)],
    ['Last change', w.outcome !== w.assignment ? w.outcome : ''],
    ['Role', w.role],
    ['Started', w.started ? date(w.started) : ''],
    ['Branch', w.branch],
    ['Published', w.tip],
    ['Depends on', w.needs.join(', ')],
    ['Files', w.paths.join(', ')],
    [
      'Checks',
      w.failedCheck
        ? 'Latest observed check failed'
        : w.checks.length
          ? w.checks.length + ' passed at publication'
          : '',
    ],
    ['Last event', w.at ? date(w.at) : 'No session event'],
    ['Thread', w.thread],
  ]
  $('facts').replaceChildren(
    ...fields
      .filter(([, v]) => v)
      .flatMap(([k, v]) => [node('dt', k), node('dd', v)]),
  )
  $('copy').hidden = !w.thread
  $('copy').onclick = async () => {
    try {
      await navigator.clipboard.writeText(w.thread)
      $('copy').textContent = 'Copied'
    } catch {
      $('copy').textContent = 'Select the ID above'
    }
  }
  const events = [...w.events, ...(w.updates || [])]
    .sort((a, b) => b[0] - a[0])
    .map(([at, label]) => {
      const li = node('li', '')
      li.append(node('time', clock(at)), node('span', label))
      return li
    })
  if (!events.length)
    events.push(
      node(
        'li',
        w.thread
          ? 'No event in this run.'
          : 'Waiting for a matching Codex thread.',
      ),
    )
  const activity = $('events')
  const top = activity.scrollTop
  activity.replaceChildren(...events)
  activity.scrollTop = top
  detail.scrollTop = scroll
}
function render() {
  const oldX = window.scrollX,
    oldY = window.scrollY
  draw()
  if (oldY !== window.scrollY || oldX !== window.scrollX)
    window.scrollTo(oldX, oldY)
}
function draw() {
  const run = snapshot.runs.find((r) => r.key === selected) || snapshot.runs[0]
  if (selected !== run?.key) {
    selected = run?.key
    focus = null
  }
  const list = $('runs')
  const opts = snapshot.runs.map((r) => [r.key, r.project + ' / ' + r.name])
  if (!run) opts.push(['', 'Waiting for a run'])
  if (list.dataset.signature !== JSON.stringify(opts)) {
    list.replaceChildren(...opts.map(([v, l]) => new Option(l, v)))
    list.dataset.signature = JSON.stringify(opts)
  }
  if (document.activeElement !== list) list.value = selected || ''
  if (run && document.activeElement !== list)
    list.selectedOptions[0].textContent = run.name
  list.onfocus = () => {
    for (const [i, o] of [...list.options].entries()) o.textContent = opts[i][1]
  }
  list.onblur = () => {
    if (run && list.value === run.key)
      list.selectedOptions[0].textContent = run.name
  }
  $('project').textContent = run?.project || snapshot.project || 'limstack'
  const rows = run?.workers || []
  const live = new Set(
    rows.filter((w) => status(w) === 'Active').map((w) => w.thread),
  ).size
  const published = rows.filter((w) => w.tip).length
  const alerts = rows.filter(
    (w) =>
      attention(w) ||
      status(w) === 'Unknown' ||
      w.events.at(-1)?.[1] === 'Requested input',
  )
  $('summary').textContent = run
    ? [
        { working: 'Working', verified: 'Checks passed', finished: 'Finished' }[
          run.phase
        ] || run.phase,
        live + ' active',
        published + ' branches pushed',
        run.issues + ' issues logged',
        run.result ? 'Result ' + run.result.slice(0, 8) : '',
      ]
        .filter(Boolean)
        .join('   /   ')
    : 'Start or resume a limstack run to see its agents here.'
  $('count').textContent = rows.length
  const visible = rows.filter(
    (w) =>
      filter === 'All' ||
      (filter === 'Active' ? status(w) === 'Active' : alerts.includes(w)),
  )
  graph(visible, run)
  const current =
    layers.flat().find((w) => w.key === focus) ||
    visible.find((w) => status(w) === 'Active') ||
    visible[0]
  if (focus !== current?.key) $('copy').textContent = 'Copy thread ID'
  focus = current?.key
  for (const [k, btn] of cards)
    btn.setAttribute('aria-pressed', String(k === focus))
  inspect(current)
  const alert = alerts
    .map(
      (w) =>
        w.key +
        ' (' +
        (w.failedCheck ? 'check failed' : status(w).toLowerCase()) +
        ')',
    )
    .join(', ')
  $('hint').className = alert ? 'warn' : ''
  $('hint').textContent = offline
    ? 'Connection lost. Showing the last saved events.'
    : alert
      ? 'Needs attention · ' + alert + '. Unknown after 90s without events.'
      : run
        ? 'Active means Codex recorded recent activity. After 90 seconds of silence the status becomes unknown.'
        : ''
  $('clock').textContent = 'Updated ' + clock(snapshot.now)
}
$('runs').onchange = (e) => {
  selected = e.target.value
  focus = null
  filterBy('All')
}
function filterBy(value) {
  filter = value
  for (const b of document.querySelectorAll('.filters button'))
    b.setAttribute('aria-pressed', String(b.textContent === value))
  if (snapshot) render()
}
for (const b of document.querySelectorAll('.filters button'))
  b.onclick = () => filterBy(b.textContent)
async function update() {
  if (request) return
  clearTimeout(timer)
  request = new AbortController()
  const timeout = setTimeout(() => request.abort(), 7000)
  try {
    const r = await fetch('/data', {
      headers: { Authorization: 'Bearer ' + token },
      signal: request.signal,
    })
    if (!r.ok) throw Error('Access denied')
    const data = await r.json()
    if (!selected || !data.runs.some((r) => r.key === selected))
      selected = data.runs[0]?.key
    snapshot = data
    offline = false
  } catch {
    offline = true
  } finally {
    clearTimeout(timeout)
    request = null
    timer = setTimeout(update, 3000)
  }
  $('network').dataset.on = String(!offline)
  $('network').textContent = offline ? 'Disconnected' : 'Connected'
  if (snapshot) render()
  else
    $('hint').textContent =
      'Reopen $limstack monitor to connect to this local session.'
}
$('refresh').onclick = update
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) update()
})
update()

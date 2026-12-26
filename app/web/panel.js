const $ = id => document.getElementById(id);
const rows = new Map();
const pageSize = 10;
let busy = false;
let signedIn = false;
let sorted = false;
let state = null;
let revision = 0;
let sample = null;
let live = false;
let selectedId = null;
let pageIndex = 0;

async function api(path, data) {
  const options = data === undefined ? {} : {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Panel-Request': '1'},
    body: JSON.stringify(data),
  };
  const response = await fetch('/api/' + path, options);
  const payload = await response.json();
  if (!response.ok) {
    throw Object.assign(new Error(payload.error || 'Ошибка запроса'), {status: response.status});
  }
  return payload;
}

function showLogin(message = '') {
  revision++;
  signedIn = false;
  state = null;
  sample = null;
  live = false;
  rows.clear();
  selectedId = null;
  pageIndex = 0;
  $('protocol-filter').value = '';
  $('status-filter').value = '';
  $('servers').replaceChildren();
  $('status').textContent = 'Прокси отключён';
  $('endpoint').textContent = 'HTTP :8082 · SOCKS5 :8083 · Metrics :9550';
  $('totals').hidden = true;
  $('url').value = '';
  $('message').textContent = '';
  $('dashboard').hidden = true;
  $('gate').hidden = false;
  $('gate').classList.remove('denied');
  $('boot').hidden = true;
  $('retry').hidden = true;
  $('login').hidden = false;
  $('gate-title').textContent = 'Вход в панель';
  $('gate-state').textContent = 'АВТОРИЗАЦИЯ';
  $('login-message').textContent = message;
}

function showDashboard(next) {
  signedIn = true;
  state = next;
  render();
  $('gate').hidden = true;
  $('dashboard').hidden = false;
}

function bytes(value) {
  const units = ['Б', 'КиБ', 'МиБ', 'ГиБ', 'ТиБ'];
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit++;
  }
  return value.toLocaleString('ru', {maximumFractionDigits: 1}) + ' ' + units[unit];
}

function renderTraffic() {
  const active = state.servers.find(server => server.id === state.active);
  const counters = active && sample?.active === active.id ? sample.counters : null;
  const passing = Boolean(counters && live);
  $('overview').classList.toggle('active', Boolean(active));
  $('overview').classList.toggle('live', passing);
  $('signal').textContent = passing ? 'ИДЁТ ТРАФИК' : active ? 'АКТИВЕН' : 'ОТКЛЮЧЁН';
  $('totals').hidden = !active;
  $('uplink').textContent = counters ? bytes(counters.uplink) : '—';
  $('downlink').textContent = counters ? bytes(counters.downlink) : '—';
  const row = active && rows.get(active.id);
  if (row) {
    row.classList.toggle('live', passing);
    row.querySelector('.config-status').textContent = passing ? 'Идёт трафик' : 'Активен';
  }
}

function statusOf(server) {
  if (server.id === state.active) return 'active';
  if (!server.result) return 'untested';
  return server.result.ok ? 'available' : 'failed';
}

function render() {
  const active = state.servers.find(server => server.id === state.active);
  $('status').textContent = active ? active.name : 'Прокси отключён';
  $('endpoint').textContent = active
    ? active.host + ':' + active.port + ' · ' + active.protocol.toUpperCase()
    : 'HTTP :8082 · SOCKS5 :8083 · Metrics :9550';
  $('resume').checked = state.resume;
  $('resume').disabled = busy;
  $('disconnect').disabled = busy || !active;
  $('all').disabled = busy || state.testing || !state.servers.length;
  $('subscription').querySelector('button').disabled = busy;
  $('logout').hidden = !state.authEnabled;
  $('logout').disabled = busy;
  $('progress').textContent = state.testing ? 'Проверка…' : '';

  const filter = $('protocol-filter');
  const protocols = ['', ...new Set(state.servers.map(server => server.protocol))];
  if (protocols.join() !== Array.from(filter.options, option => option.value).join()) {
    const previous = filter.value;
    filter.replaceChildren(...protocols.map(protocol => new Option(protocol.toUpperCase() || 'Все', protocol)));
    filter.value = protocols.includes(previous) ? previous : '';
  }
  const statusFilter = $('status-filter').value;
  const servers = state.servers.filter(server =>
    (!filter.value || server.protocol === filter.value) && (!statusFilter || statusOf(server) === statusFilter));
  const latency = server => server.result?.ok ? server.result.ms : Infinity;
  if (sorted) servers.sort((a, b) => latency(a) - latency(b));

  const pageCount = Math.max(1, Math.ceil(servers.length / pageSize));
  if (!selectedId && active) {
    const activeIndex = servers.findIndex(server => server.id === active.id);
    if (activeIndex >= 0) {
      selectedId = active.id;
      pageIndex = Math.floor(activeIndex / pageSize);
    }
  }
  pageIndex = Math.min(pageIndex, pageCount - 1);
  const visible = servers.slice(pageIndex * pageSize, (pageIndex + 1) * pageSize);
  const selected = visible.find(server => server.id === selectedId);
  $('selected-name').textContent = selected ? selected.name : 'Выберите конфиг';
  $('connect-selected').disabled = busy || !selected || selected.id === state.active;
  $('connect-selected').textContent = selected && selected.id === state.active ? 'Подключён' : 'Подключить';
  $('probe-selected').disabled = busy || state.testing || !selected;
  $('count').textContent = 'Всего ' + servers.length + (servers.length === state.servers.length ? '' : ' / ' + state.servers.length);
  $('page').textContent = (pageIndex + 1) + ' / ' + pageCount;
  $('prev').disabled = pageIndex === 0;
  $('next').disabled = pageIndex >= pageCount - 1;
  $('empty').hidden = Boolean(visible.length);
  $('empty').textContent = state.servers.length ? 'Нет конфигов по выбранным фильтрам.' : 'Загрузите подписку, чтобы добавить конфиги.';

  const ids = new Set(visible.map(server => server.id));
  for (const [id, row] of rows) {
    if (!ids.has(id)) {
      row.remove();
      rows.delete(id);
    }
  }
  const list = $('servers');
  let position = list.firstElementChild;
  for (const server of visible) {
    let row = rows.get(server.id);
    if (!row) {
      row = $('config-row').content.firstElementChild.cloneNode(true);
      row.onclick = () => {
        selectedId = server.id;
        render();
      };
      rows.set(server.id, row);
    }
    const current = state.active === server.id;
    const picked = selectedId === server.id;
    row.classList.toggle('active', current);
    row.classList.toggle('selected', picked);
    if (!current) row.classList.remove('live');
    row.querySelector('.config-id').textContent = server.id.slice(0, 6);
    row.querySelector('.protocol').textContent = server.protocol;
    const name = row.querySelector('.config-name');
    name.textContent = server.name;
    name.setAttribute('aria-pressed', String(picked));
    row.querySelector('.address').textContent = server.host + ':' + server.port;
    row.querySelector('.latency').textContent = server.result?.ok ? server.result.ms + ' мс' : '—';
    row.querySelector('.config-status').textContent = current ? 'Активен'
      : server.result?.ok ? 'Доступен'
      : server.result ? 'Недоступен' : 'Без проверки';
    if (row === position) position = position.nextElementSibling;
    else list.insertBefore(row, position);
  }
  renderTraffic();
}

function notice(message, error = false) {
  $('message').textContent = message;
  $('message').classList.toggle('bad', error);
}

async function action(path, data) {
  if (busy || !signedIn) return false;
  revision++;
  busy = true;
  render();
  try {
    const response = await api(path, data);
    if (path === 'logout') {
      showLogin();
      $('username').focus();
      return true;
    }
    if (path === 'connect' || path === 'disconnect') {
      sample = null;
      live = false;
    }
    state = await api('state');
    notice(response.loaded === undefined ? '' : 'Загружено ' + response.loaded + ' · пропущено ' + response.skipped);
    return true;
  } catch (error) {
    if (error.status === 401) showLogin('Сессия истекла. Войдите снова.');
    else notice(error.message, true);
    return false;
  } finally {
    busy = false;
    if (signedIn) render();
  }
}

async function poll() {
  if (!signedIn || busy || document.hidden) return;
  const version = revision;
  try {
    const next = await api('state');
    if (version !== revision) return;
    if (state.active !== next.active) {
      sample = null;
      live = false;
    }
    state = next;
    render();
    if (state.error) notice(state.error, true);
    if (!state.active) return;

    const reading = await api('traffic');
    if (version !== revision) return;
    const counters = reading.active === state.active ? reading.counters : null;
    const previous = sample?.connection === reading.connection ? sample.counters : null;
    live = Boolean(counters && previous &&
      (counters.uplink > previous.uplink || counters.downlink > previous.downlink));
    sample = counters ? reading : null;
    renderTraffic();
  } catch (error) {
    if (version !== revision) return;
    if (error.status === 401) showLogin('Сессия истекла. Войдите снова.');
    else {
      sample = null;
      live = false;
      renderTraffic();
      notice(error.message, true);
    }
  }
}

const checkPattern = ['00000001', '00000010', '10000100', '01001000', '00110000'];
for (const bit of checkPattern.join('')) {
  const pixel = document.createElement('i');
  pixel.classList.toggle('filled', bit === '1');
  $('auth-check').append(pixel);
}

$('login').onsubmit = async event => {
  event.preventDefault();
  if (busy) return;
  busy = true;
  const submit = event.currentTarget.querySelector('button');
  submit.disabled = true;
  $('gate').classList.remove('denied');
  $('gate-state').textContent = 'ПРОВЕРКА';
  $('login-message').textContent = '';
  try {
    const login = await api('login', {username: $('username').value, password: $('password').value});
    const next = await api('state');
    $('password').value = '';
    if (login.animation && next.authEnabled && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      $('gate').hidden = true;
      $('auth-sequence').hidden = false;
      await new Promise(resolve => {
        const frame = $('auth-sequence').querySelector('.auth-frame');
        const finish = event => {
          if (event.target !== frame || event.animationName !== 'auth-clock') return;
          frame.removeEventListener('animationend', finish);
          clearTimeout(fallback);
          resolve();
        };
        const fallback = setTimeout(() => {
          frame.removeEventListener('animationend', finish);
          resolve();
        }, 3600);
        frame.addEventListener('animationend', finish);
      });
      $('auth-sequence').hidden = true;
    }
    showDashboard(next);
    $('logout').focus();
  } catch (error) {
    $('gate-state').textContent = error.status === 401 ? 'ДОСТУП ЗАКРЫТ' : 'ОШИБКА';
    $('login-message').textContent = error.message;
    $('gate').classList.add('denied');
    $('password').focus();
  } finally {
    $('password').value = '';
    busy = false;
    submit.disabled = false;
    if (signedIn) render();
  }
};

$('subscription').onsubmit = async event => {
  event.preventDefault();
  if (await action('subscription', {url: $('url').value})) $('url').value = '';
};
$('resume').onchange = event => action('resume', {enabled: event.target.checked});
$('disconnect').onclick = () => action('disconnect', {});
$('all').onclick = () => action('probe', {});
$('logout').onclick = () => action('logout', {});
$('connect-selected').onclick = () => action('connect', {id: selectedId});
$('probe-selected').onclick = () => action('probe', {id: selectedId});
$('prev').onclick = () => { pageIndex--; render(); };
$('next').onclick = () => { pageIndex++; render(); };
for (const id of ['protocol-filter', 'status-filter']) {
  $(id).onchange = () => { pageIndex = 0; render(); };
}
$('sort').onclick = () => {
  sorted = !sorted;
  pageIndex = 0;
  $('sort').setAttribute('aria-pressed', String(sorted));
  render();
};

async function initialize() {
  $('boot').hidden = false;
  $('retry').hidden = true;
  $('gate-state').textContent = 'ИНИЦИАЛИЗАЦИЯ';
  $('login-message').textContent = '';
  const intro = matchMedia('(prefers-reduced-motion: reduce)').matches
    ? Promise.resolve() : new Promise(resolve => setTimeout(resolve, 420));
  try {
    const next = await api('state');
    showDashboard(next);
  } catch (error) {
    await intro;
    if (error.status === 401) showLogin();
    else {
      $('boot').hidden = true;
      $('retry').hidden = false;
      $('gate-state').textContent = 'НЕТ СВЯЗИ';
      $('login-message').textContent = error.message;
    }
  }
}

$('retry').onclick = initialize;
async function loop() {
  await poll();
  setTimeout(loop, 2000);
}
initialize();
loop();

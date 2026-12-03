const listState = new URLSearchParams(location.search).get('list');
if (listState !== null) {
  const input = new URLSearchParams(listState);
  const state = new URLSearchParams();
  for (const key of ['country', 'axis', 'q']) if (input.get(key)) state.set(key, input.get(key));
  const listLink = document.querySelector('header.site nav a');
  const back = document.querySelector('#catalog-return');
  if (back && listLink) {
    const href = '../../index.html' + (state.size ? '?' + state.toString() : '') + '#results';
    back.href = listLink.href = href;
    back.textContent = '보고 있던 목록으로 돌아가기';
    for (const link of document.querySelectorAll('a[href^="../"]')) {
      const url = new URL(link.href);
      if (url.pathname.includes('/model/')) {
        url.searchParams.set('list', state.toString());
        link.href = url.href;
      }
    }
  }
}
const selector = document.querySelector('#sel');
if (selector) selector.addEventListener('change', () => {
  const url = new URL('../' + selector.value + '/index.html', location.href);
  if (listState !== null) url.searchParams.set('list', listState);
  location.assign(url.href);
});
document.querySelector('#copy-steps').addEventListener('click', async () => {
  const list = document.querySelector('#readable-steps');
  const status = document.querySelector('#copy-status');
  const text = [...list.children].map(item => {
    const refs = [...item.querySelectorAll('a[href]')].map(link => link.href);
    return [item.textContent.trim(), ...refs].join('\n');
  }).join('\n\n');
  try {
    await navigator.clipboard.writeText(text);
    status.textContent = '단계 목록을 복사했습니다.';
  } catch {
    const range = document.createRange();
    range.selectNodeContents(list);
    const selection = getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    status.textContent = '목록을 선택했습니다. 기기의 복사 기능을 사용하세요.';
  }
});

document.querySelector('#dbody')?.addEventListener('click', async event => {
  const button = event.target.closest('[data-copy-citation]');
  if (!button) return;
  const section = button.closest('details');
  const field = section.querySelector('textarea');
  const status = section.querySelector('[role="status"]');
  try {
    await navigator.clipboard.writeText(field.value);
    status.textContent = '인용 문장과 출처를 복사했습니다.';
  } catch {
    field.hidden = false;
    field.focus();
    field.select();
    status.textContent = '선택된 문장과 출처를 복사하세요.';
  }
});

const map = document.querySelector('.feature-map');
if (map) {
  const board = map.querySelector('#board');
  const cards = new Map([...board.querySelectorAll('.node')].map(card => [card.dataset.id, card]));
  const inspector = map.querySelector('#map-inspector');
  const picker = map.querySelector('#map-step');
  const frame = window.frameElement;
  const dialog = frame?.ownerDocument.querySelector('#bundle-evidence') || document.querySelector('#map-dialog');
  let returnFocus;

  function fitBundle() {
    if (frame && frame.classList.contains('fr')) requestAnimationFrame(() => frame.ownerDocument.defaultView.fit?.(frame));
  }

  function showEvidence(original, opener) {
    if (!original || !dialog) return;
    const body = dialog.querySelector('.map-dialog-body');
    body.replaceChildren(...Array.from(original.children, child => child.cloneNode(true)));
    body.querySelector('h3').id = 'map-dialog-title';
    dialog.onclick = event => { if (event.target === dialog) dialog.close(); };
    dialog.addEventListener('close', () => opener?.focus({preventScroll: true}), {once: true});
    dialog.showModal();
  }

  function setFragment(id) {
    if (location.protocol === 'https:' || location.protocol === 'http:') {
      history.replaceState(null, '', id ? '#workflow-' + id : '#workflow');
    }
  }

  function connectionLine(edge, incoming) {
    const other = incoming ? edge.source : edge.target;
    const line = document.createElement('p');
    const direction = document.createElement('b');
    direction.textContent = incoming ? '이전 업무' : '다음 업무';
    const jump = document.createElement('a');
    jump.href = '#workflow-' + other;
    jump.dataset.mapJump = other;
    jump.textContent = cards.get(other).querySelector('.nm').textContent;
    const condition = document.createElement('button');
    condition.type = 'button';
    condition.className = 'btn';
    condition.dataset.mapEdge = edge.id;
    condition.textContent = edge.label;
    condition.setAttribute('aria-label', edge.label + ' · 연결 근거 보기');
    line.append(direction, jump, condition);
    return line;
  }

  function selectNode(id, changeLocation, revealPanel) {
    const card = cards.get(id);
    if (!card) return;
    board.dataset.selected = id;
    for (const item of cards.values()) item.setAttribute('aria-pressed', String(item === card));
    peek(id, true);
    if (picker) picker.value = id;
    inspector.querySelector('.map-path').textContent = [map.dataset.model, card.dataset.feature, card.querySelector('.node-owner').textContent].join(' › ');
    inspector.querySelector('#map-selection-name').textContent = card.querySelector('.nm').textContent;
    inspector.querySelector('.selected-purpose').textContent = card.querySelector('.node-purpose').textContent;
    const links = inspector.querySelector('.map-connections');
    links.replaceChildren(...EDGES.filter(e => e.target === id).map(e => connectionLine(e, true)),
                          ...EDGES.filter(e => e.source === id).map(e => connectionLine(e, false)));
    if (!links.childElementCount) {
      const scope = document.createElement('p');
      scope.textContent = '원문 대조 범위는 이 기능의 요건과 결과까지입니다.';
      links.append(scope);
    }
    inspector.querySelector('.selected-facts').replaceChildren(document.getElementById('step-' + id).querySelector('dl').cloneNode(true));
    inspector.hidden = false;
    returnFocus = card;
    if (changeLocation) setFragment(id);
    card.scrollIntoView({block: 'nearest', inline: 'nearest'});
    if (revealPanel) {
      inspector.scrollIntoView({block: 'nearest'});
      inspector.querySelector('#map-selection-name').focus({preventScroll: true});
    } else {
      card.focus({preventScroll: true});
    }
    fitBundle();
  }

  function reset(changeLocation) {
    delete board.dataset.selected;
    for (const item of cards.values()) item.setAttribute('aria-pressed', 'false');
    peek('', false);
    if (picker) picker.value = '';
    inspector.hidden = true;
    if (changeLocation) {
      setFragment('');
      map.querySelector('.boardwrap').focus({preventScroll: true});
      map.scrollIntoView({block: 'nearest'});
    }
    fitBundle();
  }

  function openFragment() {
    if (location.hash.startsWith('#workflow-')) selectNode(location.hash.slice(10), false, false);
    else if (board.dataset.selected) reset(false);
  }

  map.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const view = event.target.closest('[data-map-view]');
    if (view) {
      board.dataset.view = map.dataset.view = view.dataset.mapView;
      for (const button of map.querySelectorAll('[data-map-view]')) button.setAttribute('aria-pressed', String(button === view));
      redraw();
      fitBundle();
      return;
    }
    const card = event.target.closest('button.node');
    const jump = event.target.closest('[data-map-jump]');
    if (card || jump) {
      event.preventDefault();
      selectNode(card ? card.dataset.id : jump.dataset.mapJump, true, true);
      return;
    }
    const edge = event.target.closest('[data-map-edge], .edge-hit, .edge-label-group');
    if (edge) {
      showEvidence(document.getElementById('relation-' + (edge.dataset.mapEdge || edge.dataset.edgeId)),
                   edge.tagName === 'BUTTON' ? edge : returnFocus || map.querySelector('.boardwrap'));
    } else if (event.target.closest('[data-map-proof]')) {
      showEvidence(document.getElementById('step-' + board.dataset.selected), event.target.closest('button'));
    } else if (event.target.closest('[data-map-reset]')) {
      reset(true);
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !dialog?.open && !inspector.hidden) reset(true);
  });
  picker?.addEventListener('change', () => picker.value ? selectNode(picker.value, true, false) : reset(true));
  map.querySelector('#map-density')?.addEventListener('change', event => {
    board.classList.toggle('show-node-roles', event.target.checked);
    redraw();
    fitBundle();
  });
  window.addEventListener('load', openFragment);
  window.addEventListener('hashchange', openFragment);
}

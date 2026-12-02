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

const map = document.querySelector('.map-viewport');
const hostDialog = window.frameElement?.ownerDocument.querySelector('#bundle-evidence');
const mapDialog = hostDialog || document.querySelector('#map-dialog');
const mapPicker = document.querySelector('#map-step');
function goToDiagramStep(key) {
  if (!map || !/^[BP][0-9]{2,3}$/.test(key)) return;
  const cards = map.querySelectorAll('[data-diagram-node="' + key + '"]');
  const card = Array.from(cards).find(item => item.getClientRects().length);
  if (!card) return;
  card.scrollIntoView({block: 'center'});
  card.focus({preventScroll: true});
  if (mapPicker) mapPicker.value = key;
}
function openDiagramFragment() {
  if (location.hash.startsWith('#workflow-')) goToDiagramStep(location.hash.slice(10));
}
function followDiagramStep(key) {
  goToDiagramStep(key);
  if (location.protocol === 'http:' || location.protocol === 'https:') {
    history.replaceState(null, '', '#workflow-' + key);
  }
}
if (map) {
  window.addEventListener('hashchange', openDiagramFragment);
  window.addEventListener('load', openDiagramFragment);
  mapPicker?.addEventListener('change', () => {
    if (!mapPicker.value) return;
    followDiagramStep(mapPicker.value);
  });
}
if (map && mapDialog && typeof mapDialog.showModal === 'function') {
  map.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const jump = event.target.closest('a[data-diagram-jump], a[data-diagram-summary]');
    if (jump) {
      const key = document.getElementById(jump.getAttribute('href').slice(1))?.dataset.diagramNode;
      if (!key) return;
      event.preventDefault();
      followDiagramStep(key);
      return;
    }
    const card = event.target.closest('a[data-diagram-node], a[data-diagram-edge], a[data-diagram-route]');
    if (!card) return;
    const edgeId = card.dataset.diagramEdge || card.dataset.diagramRoute;
    const target = edgeId ? 'relation-' + edgeId : 'step-' + card.dataset.diagramNode;
    const original = document.getElementById(target);
    if (!original) return;
    event.preventDefault();
    const opener = card.dataset.diagramRoute ? card.closest('svg').querySelector('[data-diagram-edge="' + edgeId + '"]') : card;
    const body = mapDialog.querySelector('.map-dialog-body');
    body.replaceChildren(...Array.from(original.children, child => child.cloneNode(true)));
    body.querySelector('h3').id = 'map-dialog-title';
    mapDialog.onclick = event => { if (event.target === mapDialog) mapDialog.close(); };
    mapDialog.addEventListener('close', () => opener?.focus({preventScroll: true}), {once: true});
    mapDialog.showModal();
  });
}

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

const map = document.querySelector('svg[data-reviewed-diagram]');
const mapDialog = document.querySelector('#map-dialog');
if (map && mapDialog && typeof mapDialog.showModal === 'function') {
  let opener;
  map.addEventListener('click', event => {
    const card = event.target.closest('a[data-diagram-node], a[data-diagram-edge], a[data-diagram-route]');
    if (!card || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const edgeId = card.dataset.diagramEdge || card.dataset.diagramRoute;
    const target = edgeId ? 'relation-' + edgeId : 'step-' + card.dataset.diagramNode;
    const original = document.getElementById(target);
    if (!original) return;
    event.preventDefault();
    opener = card.dataset.diagramRoute ? map.querySelector('[data-diagram-edge="' + edgeId + '"]') : card;
    const body = mapDialog.querySelector('.map-dialog-body');
    body.replaceChildren(...Array.from(original.children, child => child.cloneNode(true)));
    body.querySelector('h3').id = 'map-dialog-title';
    mapDialog.showModal();
  });
  mapDialog.querySelector('.close').addEventListener('click', () => mapDialog.close());
  mapDialog.addEventListener('click', event => { if (event.target === mapDialog) mapDialog.close(); });
  mapDialog.addEventListener('close', () => opener?.focus({preventScroll: true}));
}

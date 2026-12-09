// 프로필 첫 화면에서 실행. 최근 게시물 40개의 종류(R 릴스·S 여러 장·I 사진 한 장)와 고정 여부를 모읍니다. 읽기만 합니다.
// 결과 줄: 코드,종류,고정(1/0). window._grid 에 두고 900자씩 나눠 읽습니다.
window.scrollTo(0, 0); await new Promise(r => setTimeout(r, 1200));
const M = new Map();
for (let i = 0; i < 12 && M.size < 40; i++) {
  document.querySelectorAll('main a[href*="/p/"], main a[href*="/reel/"]').forEach(a => {
    const h = a.getAttribute('href'); const code = (h.match(/\/(?:p|reel)\/([^/]+)/) || [])[1];
    if (!code || M.has(code)) return;
    const l = [...a.querySelectorAll('svg[aria-label]')].map(s => s.getAttribute('aria-label')).join('/');
    const t = /클립|Clip|Reel/.test(l) || h.includes('/reel/') ? 'R' : /슬라이드|Carousel/.test(l) ? 'S' : 'I';
    M.set(code, t + ',' + (/고정|Pinned/.test(l) ? 1 : 0));
  });
  window.scrollBy(0, 900); await new Promise(r => setTimeout(r, 1000 + Math.random() * 400));
}
window._grid = [...M.entries()].slice(0, 40).map(([k, v]) => k + ',' + v).join('\n');
M.size + '개 ' + window._grid.length + '자';

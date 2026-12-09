// 릴스 탭(https://www.instagram.com/<아이디>/reels/)에서 실행. 뒤에서 천천히 내리며 최근 13개월 릴스를 모읍니다. 읽기만 합니다.
// 도구가 45초에 끊기므로 바로 돌아오고, 'window._reelsDone' 이 true 가 될 때까지 몇 초 뒤 다시 확인합니다.
// 결과 줄: 코드,조회수글자,고정(1/0). window._reels 에 두고 900자씩 나눠 읽습니다.
window._reelsDone = false;
(async () => {
  const A = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
  const ms = (c) => { let n = 0n; for (const ch of c.slice(0, 11)) n = n * 64n + BigInt(A.indexOf(ch)); return Number(n >> 23n) + 1314220021721; };
  const limit = Date.now() - 400 * 864e5;
  const M = new Map(); window.scrollTo(0, 0); await new Promise(r => setTimeout(r, 1500));
  let last = -1, same = 0, old = 0;
  for (let i = 0; i < 200 && same < 5 && old < 6; i++) {
    document.querySelectorAll('a[href*="/reel/"]').forEach(x => {
      const id = x.getAttribute('href').split('/reel/')[1].replace(/\/.*$/, '');
      if (M.has(id)) return;
      const pin = !!x.querySelector('svg[aria-label*="고정"], svg[aria-label*="inned"]');
      M.set(id, [id, x.innerText.split('\n')[0].replace(/,/g, ''), pin ? 1 : 0].join(','));  // '8,813' → '8813'
      if (!pin && ms(id) < limit) old++;
    });
    window._reelsCount = M.size;
    window.scrollBy(0, 700); await new Promise(r => setTimeout(r, 900 + Math.random() * 500));
    if (M.size === last) same++; else { same = 0; last = M.size; }
  }
  window._reels = [...M.values()].join('\n'); window._reelsDone = true;
})();
'시작함 — 잠시 뒤 [window._reelsDone, window._reelsCount] 확인';

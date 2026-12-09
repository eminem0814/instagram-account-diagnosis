// 아무 인스타 화면에서 실행. __IDS__ 자리에 정리 단계가 알려 준 릴스 코드 목록을 넣습니다. 읽기만 합니다.
// 뒤에서 돌고 바로 돌아옵니다. window._capsDone 이 true가 되면 window._caps 를 900자씩 나눠 읽습니다.
window._capsDone = false;
(async () => {
const IDS = __IDS__;
const ta = document.createElement('textarea'); const out = [];
const num = (s) => { if (!s) return null; s = s.replace(/,/g, ''); const m = s.match(/([0-9.]+)\s*(만|천|K|M)?/); if (!m) return null;
  return Math.round(parseFloat(m[1]) * ({'만': 1e4, '천': 1e3, 'K': 1e3, 'M': 1e6}[m[2]] || 1)); };
for (const id of IDS) {
  try {
    const h = await (await fetch('/reel/' + id + '/', {credentials: 'include'})).text();
    const g = (p) => { const m = h.match(p); return m ? m[1] : null; };
    ta.innerHTML = g(/<meta property="og:description" content="([^"]*)"/) || ''; const d = ta.value;
    const likes = num((d.match(/좋아요\s*([0-9.,]+\s*(?:만|천)?)/) || d.match(/([0-9.,]+\s*[KM]?)\s*likes/) || [])[1]);
    const comments = num((d.match(/댓글\s*([0-9.,]+\s*(?:만|천)?)/) || d.match(/([0-9.,]+\s*[KM]?)\s*comments/) || [])[1]);
    // 글 속 주소의 ?꼬리(추적값)는 지웁니다.
    const noQuery = (t) => (t || '').replace(/(\S+?)\?\S*/g, (m0, base) => /^(https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}(\/|$)/i.test(base) ? base : m0);
    const cap = noQuery((d.split(/:\s*["“]/).slice(1).join(': "') || '').replace(/["”]\s*$/, ''));
    const tags = cap.match(/#[^\s#]+/g) || [];
    out.push({id, likes, comments, cap: cap.replace(/#[^\s#]+/g, '').replace(/\s+/g, ' ').trim().slice(0, 150),
      ntags: tags.length, tags: tags.join(' ').slice(0, 90), dur: g(/"video_duration":([0-9.]+)/)});
  } catch (e) { out.push({id, err: String(e).slice(0, 60)}); }
  await new Promise(r => setTimeout(r, 1200 + Math.random() * 800));
}
window._caps = JSON.stringify(out); window._capsDone = true;
})();
'시작함 — 잠시 뒤 [window._capsDone, window._caps && window._caps.length] 확인';

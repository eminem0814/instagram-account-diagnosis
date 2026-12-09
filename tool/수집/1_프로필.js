// 프로필 첫 화면(https://www.instagram.com/<아이디>/)에서 실행. 읽기만 합니다.
// 결과는 window._prof 에 두고, 900자씩 나눠 읽습니다(도구 출력이 약 1,000자에서 잘림).
await new Promise(r => setTimeout(r, 2000));
const more = [...document.querySelectorAll('header span, header div[role=button]')].find(e => e.innerText.trim() === '더 보기');
if (more) { more.click(); await new Promise(r => setTimeout(r, 800)); }
const H = await (await fetch(location.pathname, {credentials: 'include'})).text();
const g = (p) => { const m = H.match(p); return m ? m[1] : null; };
const ta = document.createElement('textarea');
const dec = (s) => { ta.innerHTML = s || ''; return ta.value; };
// 링크의 추적용 꼬리(?u=…&e=…)는 지우고 목적지 주소만 남깁니다.
const clean = (h) => { try { let u = new URL(h); if (u.hostname.startsWith('l.instagram')) u = new URL(u.searchParams.get('u')); return u.origin + u.pathname; } catch (e) { return ''; } };
const me = location.pathname.split('/')[1];
const hdr = document.querySelector('header');
// 보이는 글 속 주소의 ?꼬리(추적값)도 지웁니다.
const noQuery = (t) => (t || '').replace(/(\S+?)\?\S*/g, (m0, base) => /^(https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}(\/|$)/i.test(base) ? base : m0);
const links = [...document.querySelectorAll('header a[href]')].map(a => ({text: noQuery(a.innerText.trim()).slice(0, 60), href: clean(a.href)}))
  .filter(l => l.href && !l.href.includes('instagram.com/' + me) && !l.href.includes('/stories/highlights/') && !l.href.includes('/explore/tags/'));
const hl = [...document.querySelectorAll('a[href*="/stories/highlights/"]')].map(a => noQuery(a.innerText.trim())).filter(Boolean);
window._prof = JSON.stringify({
  url: 'https://www.instagram.com/' + me + '/', collected_at: new Date().toISOString(),
  meta_description: noQuery(dec(g(/<meta property="og:description" content="([^"]*)"/))),
  og_title: noQuery(dec(g(/<meta property="og:title" content="([^"]*)"/))),
  header_text: hdr ? noQuery(hdr.innerText).slice(0, 700) : '', links, highlights: [...new Set(hl)].slice(0, 15),
  is_private: /비공개 계정|This account is private/.test(document.body.innerText),
  verified: !!document.querySelector('header svg[aria-label*="인증"], header svg[aria-label*="Verified"]')
});
window._prof.length + '자';

// 릴스 한 편의 화면(instagram.com/reel/<코드>/)에서 실행. 읽기만 합니다(누르지 않음).
// 지금 보는 릴스 오른쪽 세로 단추 줄의 숫자(좋아요·댓글·리포스트·공유)를 읽어 한 줄로 돌려줍니다.
// 숫자를 가려 둔 칸은 null. 아래로 이어지는 다른 계정 추천 릴스는 읽지 않습니다(맨 위 첫 줄만).
// 단추 줄을 확실히 못 찾으면(화면 모양이 바뀜 등) 엉뚱한 숫자를 읽지 않고 err를 돌려줍니다.
(() => {
  const code = (location.pathname.match(/\/reels?\/([A-Za-z0-9_-]+)/) || [])[1] || null;
  const name = {"좋아요": "likes", "좋아요 취소": "likes", "Like": "likes", "Unlike": "likes",
                "댓글": "comments", "댓글 달기": "comments", "Comment": "comments",
                "리포스트": "reposts", "Repost": "reposts",
                "공유하기": "shares", "공유": "shares", "게시물 공유": "shares", "Share": "shares", "Share Post": "shares"};
  const LIKE = 'svg[aria-label="좋아요"],svg[aria-label="좋아요 취소"],svg[aria-label="Like"],svg[aria-label="Unlike"]';
  const SAVE = 'svg[aria-label="저장"],svg[aria-label="저장 취소"],svg[aria-label="Save"],svg[aria-label="Remove"]';
  const fail = (why) => JSON.stringify({id: code, err: why});
  if (!code) return fail("릴스 화면이 아님");
  let col = document.querySelector(LIKE);
  for (let i = 0; col && !col.querySelector(SAVE) && i < 8; i++) col = col.parentElement;  // 단추 줄까지만 올라감
  if (!col || !col.querySelector(SAVE)) return fail("단추 줄을 못 찾음");
  if (col.children.length > 8 || col.querySelectorAll(LIKE).length !== 1) return fail("단추 줄이 아닌 큰 칸을 잡음");
  const COUNT = /^[0-9][0-9.,]*(만|천|억|[KkMm])?$/;  // 1,065 · 5.5만 · 12K 같은 숫자 하나만
  const row = {id: code, likes: null, comments: null, reposts: null, shares: null};
  for (const k of col.children) {
    const s = k.querySelector('svg[aria-label]');
    const key = s && name[s.getAttribute('aria-label')];
    if (!key) continue;
    const t = k.innerText.trim();
    const m = t.length <= 20 ? t.split(/\s+/).find(w => COUNT.test(w)) : null;
    row[key] = m || null;
  }
  return JSON.stringify(row);
})();

#!/usr/bin/env python3
"""인스타 계정 진단기.

  python3 계정진단/진단.py 정리 <아이디>   # 모은 원자료 → 데이터.json + 판정_틀.json
  python3 계정진단/진단.py 완성 <아이디>   # 데이터.json + 판정.json → 결과.json, 보고서.html, 보고서.md

원자료(계정진단/진단_<아이디>/): 프로필.json, 릴스.csv(코드,조회수글자,고정,순서), 설명글.json
기준(점수 규칙): 계정진단/기준.json  — 채점표.md와 같은 내용을 숫자로 둔 것.
표준 라이브러리만 씁니다.
"""
import html
import json
import math
import re
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))
ALPHA = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


# ---------- 읽기 도우미 ----------
def parse_count(s):
    """'8,813' '1.2만' '12.3K' '3M' '1,234명' → 정수. 못 읽으면 None."""
    if s is None:
        return None
    s = str(s).strip().replace(",", "").replace(" ", "")
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)(만|천|억|[KkMm])?", s)
    if not m:
        return None
    n = float(m.group(1))
    mul = {"만": 1e4, "천": 1e3, "억": 1e8, "K": 1e3, "k": 1e3, "M": 1e6, "m": 1e6}.get(m.group(2) or "", 1)
    return int(round(n * mul))


def shortcode_date(code):
    """릴스 주소 코드 → 올린 날(한국 시간)."""
    n = 0
    for ch in code[:11]:
        n = n * 64 + ALPHA.index(ch)
    ms = (n >> 23) + 1314220021721
    return datetime.fromtimestamp(ms / 1000, KST).date()


def profile_counts(prof):
    md = prof.get("meta_description") or ""
    out = {}
    pats = {
        "followers": [r"팔로워\s*([0-9.,]+\s*(?:만|천|억|[KkMm])?)", r"([0-9.,]+\s*[KkMm]?)\s*Followers"],
        "following": [r"팔로잉\s*([0-9.,]+\s*(?:만|천|억|[KkMm])?)", r"([0-9.,]+\s*[KkMm]?)\s*Following"],
        "posts": [r"게시물\s*([0-9.,]+\s*(?:만|천|억|[KkMm])?)", r"([0-9.,]+\s*[KkMm]?)\s*Posts"],
    }
    hdr = prof.get("header_text") or ""
    for k, ps in pats.items():
        for p in ps:
            m = re.search(p.replace("팔로잉", "(?:팔로잉|팔로우)"), hdr) or re.search(p, md)
            if m:
                out[k] = parse_count(m.group(1))
                break
    return out


def median(xs):
    return statistics.median(xs) if xs else None


# ---------- 정리 ----------
def read_lines(path):
    if not path.exists():
        return []
    return [l.strip().split(",") for l in path.read_text().splitlines() if l.strip() and not l.startswith("코드")]


def cmd_tidy(uid):
    d = ROOT / f"진단_{uid}"
    prof = json.loads((d / "프로필.json").read_text())
    if prof.get("is_private"):
        sys.exit("비공개 계정이라 진단할 수 없습니다.")
    counts = profile_counts(prof)
    if not counts.get("followers"):
        sys.exit("팔로워 수를 읽지 못했습니다. 프로필.json의 header_text·meta_description을 확인하세요.")
    today = datetime.fromisoformat(prof["collected_at"].replace("Z", "+00:00")).astimezone(KST).date()

    reels = []
    for parts in read_lines(d / "릴스.csv"):
        if len(parts) > 3:  # '8,813'처럼 쉼표가 든 조회수: 코드, 조회수 조각들, 고정
            parts = [parts[0], "".join(parts[1:-1]), parts[-1]]
        try:
            when = shortcode_date(parts[0])
        except ValueError:
            continue
        reels.append({"code": parts[0], "date": when.isoformat(), "views": parse_count(parts[1].split("|")[0]) if len(parts) > 1 else None,
                      "pinned": len(parts) > 2 and parts[2] == "1"})
    reels.sort(key=lambda r: r["date"], reverse=True)
    if not reels:
        print("주의: 릴스가 하나도 없습니다. 릴스가 닿는 힘은 '릴스 없음 0점'으로 매깁니다.")

    posts = {}
    for parts in read_lines(d / "격자.csv"):
        try:
            when = shortcode_date(parts[0])
        except ValueError:
            continue
        posts[parts[0]] = {"code": parts[0], "date": when.isoformat(), "type": parts[1] if len(parts) > 1 else "I",
                           "pinned": len(parts) > 2 and parts[2] == "1", "grid": True}
    for r in reels:  # 격자에 안 보인 릴스도 게시 날짜에는 넣습니다.
        posts.setdefault(r["code"], {"code": r["code"], "date": r["date"], "type": "R", "pinned": r["pinned"]})
    posts = sorted(posts.values(), key=lambda p: p["date"], reverse=True)
    if not posts:
        sys.exit("게시물을 하나도 읽지 못했습니다. 격자.csv·릴스.csv를 확인하세요.")

    caps = {c["id"]: c for c in (json.loads((d / "설명글.json").read_text()) if (d / "설명글.json").exists() else [])}
    for r in reels:
        c = caps.get(r["code"])
        if c and not c.get("err"):
            r["checked"] = True
            r["likes"], r["comments"] = c.get("likes"), c.get("comments")
            r["caption"] = re.sub(r'["”]\.?\s*$', "", c.get("cap") or "").strip()
            r["hashtags"] = re.sub(r'["”]\.?\s*$', "", c.get("tags") or "")
            r["hashtag_count"] = c.get("ntags")

    std = json.loads((ROOT / "기준.json").read_text())
    data = {"id": uid, "today": today.isoformat(), "profile": prof, "counts": counts, "grid_collected": (d / "격자.csv").exists(),
            "reels": reels, "posts": posts, "metrics": metrics(reels, posts, counts, today, std)}
    (d / "데이터.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))

    tmpl = {"summary": "", "items": {}, "flags": [], "strengths": [], "improvements": [], "plan": [], "unverified": [],
            "sample_checked": [], "_안내": "items: 눈으로 판정하는 항목만. points는 기준.json의 allowed 값 중 하나, null=확인 못 함. evidence에 본 게시물 예시를 꼭 적음. flags: [{name, detail}] (이름은 기준.json flags)."}
    for cat in std["categories"]:
        for it in cat["items"]:
            if not it.get("auto"):
                tmpl["items"][it["id"]] = {"points": None, "evidence": "", "_rule": it["rule"]}
    (d / "판정_틀.json").write_text(json.dumps(tmpl, ensure_ascii=False, indent=1))
    m = data["metrics"]
    print(f"정리됨: 릴스 {len(reels)}편, 게시물(격자+릴스) {len(posts)}개, 팔로워 {counts['followers']:,}")
    print("숫자:", json.dumps({k: v for k, v in m.items() if not isinstance(v, (list, dict))}, ensure_ascii=False))
    print("설명글을 읽을 릴스(최근 12·많이 본 5·적게 본 2):", " ".join(m["sample_codes"]))
    if not data["grid_collected"]:
        print("주의: 격자.csv가 없어 꾸준함·형식 섞기를 릴스만으로 계산했습니다.")
    print("다음: 판정_틀.json을 판정.json으로 채운 뒤 '완성'")


def metrics(reels, posts, counts, today, std):
    F = counts["followers"]
    fresh = std["fresh_days"]
    D = lambda x: date.fromisoformat(x["date"])
    ripe = [r for r in reels if r["views"] is not None and D(r) <= today - timedelta(days=fresh)]
    recent = ripe[:std["recent_reels"]]
    med = median([r["views"] for r in recent])
    hits = [r for r in recent if med and r["views"] >= 3 * med]

    checked = [r for r in recent if r.get("checked")]
    known = [r for r in checked if r.get("likes") is not None and r["views"]]
    eng = median([(r["likes"] + (r.get("comments") or 0)) / r["views"] for r in known]) if known else None
    eng_state = ("설명글을 읽지 않음" if not checked else
                 f"좋아요 수가 보이지 않는(숨김 등) 릴스가 {len(checked)-len(known)}/{len(checked)}편이라 측정 불가" if len(known) * 2 < len(checked) else "ok")

    pdates = sorted({D(p) for p in posts}, reverse=True)
    last = pdates[0]
    in8 = [p for p in posts if D(p) > today - timedelta(days=56)]
    win_start = today - timedelta(days=84)
    inside = sorted(x for x in pdates if x > win_start)
    before = [x for x in pdates if x <= win_start]
    anchors = ([before[0]] if before else [win_start]) + inside + [today]
    gaps = [(b - a).days for a, b in zip(anchors, anchors[1:])]
    longest = max(gaps)
    gi = gaps.index(longest)

    weeks = [sum(1 for x in pdates if today - timedelta(days=7 * (w + 1)) < x <= today - timedelta(days=7 * w)) for w in range(12)]
    last20 = [p for p in posts if not p.get("pinned")][:20]
    n20 = len(last20) or 1
    share = lambda t: sum(1 for p in last20 if p["type"] == t) / n20
    car8 = sum(1 for p in posts if p["type"] == "S" and D(p) > today - timedelta(days=56))

    y = [r for r in reels if r["views"] is not None and D(r) > today - timedelta(days=365)]
    top = sorted(y or reels, key=lambda r: r["views"] or 0, reverse=True)[:5]
    low = sorted(recent, key=lambda r: r["views"] or 0)[:2]
    sample = []
    for r in recent + top + low:
        if r["code"] not in sample:
            sample.append(r["code"])
    r30 = [r["views"] for r in ripe if D(r) > today - timedelta(days=30 + fresh)]
    r_prior = [r["views"] for r in ripe if today - timedelta(days=120 + fresh) < D(r) <= today - timedelta(days=30 + fresh)]
    return {
        "followers": F, "reel_total": len(reels), "recent_count": len(recent), "recent_from": recent[-1]["date"] if recent else None,
        "recent_to": recent[0]["date"] if recent else None,
        "median_views": med, "median_ratio": (med / F) if med and F else None,
        "hits": len(hits), "beyond_followers": sum(1 for r in recent if r["views"] >= F),
        "engagement": eng if eng_state == "ok" else None, "engagement_state": eng_state,
        "engagement_n": len(known), "likes_hidden": len(checked) - len(known), "captions_checked": len(checked),
        "per_week": len(in8) / 8, "posts_8w": len(in8),
        "days_since_last": (today - last).days, "last_date": last.isoformat(),
        "longest_gap": longest, "longest_gap_at": [anchors[gi].isoformat(), anchors[gi + 1].isoformat()],
        "active_weeks_12": sum(1 for w in weeks if w),
        "mix_n": len(last20), "grid_n": sum(1 for p in posts if p.get("grid") and not p.get("pinned")), "reel_share": share("R"), "carousel_share": share("S"), "image_share": share("I"),
        "carousels_8w": car8, "pinned": sum(1 for p in posts if p.get("pinned")),
        "trend_ratio": (median(r30) / median(r_prior)) if len(r30) >= 3 and len(r_prior) >= 3 else None,
        "count_365": len(y), "top_codes": [r["code"] for r in top], "sample_codes": sample[:19],
        "avg_comments": (sum(r.get("comments") or 0 for r in checked if r.get("comments") is not None) /
                         max(1, sum(1 for r in checked if r.get("comments") is not None))) if checked else None,
    }


# ---------- 점수 ----------
def band_points(value, bands, strict_top=False):
    """bands: [[이상값, 점수], ...] 큰 값부터. strict_top이면 맨 윗 구간만 '초과'(조사 보고서 점수표대로)."""
    if value is None:
        return None
    for i, (thr, pts) in enumerate(bands):
        if value > thr or (value == thr and not (strict_top and i == 0)):
            return pts
    return 0


def tier_of(F, tiers):
    for t in tiers:
        if F < t["under"]:
            return t
    return tiers[-1]


def auto_item(it, m, std):
    """숫자 항목: (점수 또는 None, 근거 글, 낮은 확신 메모)"""
    k = it["metric"]
    if k == "ratio":
        if not m.get("reel_total"):
            return 0, "릴스가 하나도 없음 (릴스 없음 0점)", None
        if m["recent_count"] < 3:
            return None, f"올린 지 7일 넘은 릴스가 {m['recent_count']}편이라 측정 불가", None
        t = tier_of(m["followers"], std["tiers"])
        b = std["ratio_bands"][t["use"]]
        low = t.get("low_confidence") or (f"7일 넘은 릴스가 {m['recent_count']}편뿐" if m["recent_count"] < 6 else None)
        return band_points(m["median_ratio"], b, strict_top=True), (
            f"최근 릴스 {m['recent_count']}편 가운데 값 {rn(m['median_views']):,}회 = 팔로워의 {m['median_ratio']:.2f}배 "
            f"({t['label']} 기준: {b[2][0]}배 이상 보통, {b[1][0]}배 이상 좋음, {b[0][0]}배 넘으면 아주 좋음)"), low
    if k == "engagement":
        if m["recent_count"] < 3:
            return None, f"올린 지 7일 넘은 릴스가 {m['recent_count']}편이라 측정 불가", None
        if m["engagement"] is None:
            return None, m["engagement_state"], None
        return band_points(m["engagement"], it["bands"], strict_top=True), (
            f"좋아요가 보이는 릴스 {m['engagement_n']}편의 가운데 값 {m['engagement']*100:.1f}% (업계 가운데 2.7%, 상위 4분의 1은 4.4%)"), None
    if k == "hits":
        if m["recent_count"] < 3:
            return None, "릴스가 적어 측정 불가", None
        return band_points(m["hits"], it["bands"]), f"최근 {m['recent_count']}편 중 {m['hits']}편이 내 보통 조회수의 3배 이상", None
    if k == "per_week":
        return band_points(m["per_week"], it["bands"]), f"최근 8주 게시물 {m['posts_8w']}개 = 주 {m['per_week']:.1f}개 (근거 있는 목표: 주 3~5개)", None
    if k == "days_since":
        return band_points(-m["days_since_last"], it["bands"]), f"마지막 게시 {m['last_date']} ({m['days_since_last']}일 전)", None
    if k == "longest_gap":
        a, b = m["longest_gap_at"]
        return band_points(-m["longest_gap"], it["bands"]), f"최근 12주 가장 긴 공백 {m['longest_gap']}일 ({a} → {b})", None
    if k == "format_mix":
        c = it["parts"]
        if m["grid_n"] < c["min_grid"]:
            return None, f"격자 게시물이 {m['grid_n']}개뿐이라({c['min_grid']}개 미만) 측정 불가", None
        p = ((c["reel_pts"] if m["reel_share"] >= c["reel_share_min"] else 0)
             + (c["carousel_pts"] if m["carousels_8w"] >= c["carousels_8w_min"] else 0)
             + (c["image_pts"] if m["image_share"] <= c["image_share_max"] else 0))
        return p, (f"최근 {m['mix_n']}개: 릴스 {m['reel_share']*100:.0f}%, 여러 장 {m['carousel_share']*100:.0f}%, "
                   f"사진 한 장 {m['image_share']*100:.0f}% / 최근 8주 여러 장 게시물 {m['carousels_8w']}개(2주에 1개꼴이면 4개)"), None
    raise ValueError(k)


def score(data, verdict, std):
    m = data["metrics"]
    cats, missing, problems, lows = [], [], [], []
    got_all = max_all = 0.0
    for cat in std["categories"]:
        rows, got, mx = [], 0.0, 0.0
        for it in cat["items"]:
            low = None
            if it.get("auto"):
                pts, ev, low = auto_item(it, m, std)
                if low:
                    lows.append(f"{it['name']}: {low}")
            else:
                v = verdict["items"].get(it["id"])
                if v is None:
                    problems.append(f"{it['id']} 판정이 없음")
                    continue
                pts, ev = v.get("points", "없음"), (v.get("evidence") or "").strip()
                if pts == "없음":
                    problems.append(f"{it['id']}에 points 칸이 없음 (모르면 null)")
                    continue
                if pts is not None and (isinstance(pts, bool) or not isinstance(pts, int) or pts not in it["allowed"]):
                    problems.append(f"{it['id']} 점수는 {it['allowed']} 중 하나인 정수 (지금 {pts!r})")
                    continue
                if len(ev) < 10:
                    problems.append(f"{it['id']} 근거(왜 그 점수인지, 왜 확인 못 했는지)를 10자 이상 적어야 함")
            if pts is None:
                missing.append(f"{it['name']}: {ev or '확인 못 함'}")
            else:
                got += pts
                mx += it["max"]
            rows.append({"id": it["id"], "name": it["name"], "max": it["max"], "points": pts, "evidence": ev,
                         "grade": it.get("grade", ""), "low": low})
        full = sum(i["max"] for i in cat["items"])
        cats.append({"id": cat["id"], "name": cat["name"], "max": full, "got": got, "checked_max": mx,
                     "scaled": round(got / mx * full, 1) if mx else None, "items": rows, "note": cat.get("note", "")})
        got_all += got
        max_all += mx
    raw = round(got_all / max_all * 100) if max_all else 0
    flags = []
    for f in verdict.get("flags", []):
        spec = std["flags"].get(f.get("name"))
        if not spec:
            problems.append(f"모르는 깃발 이름: {f.get('name')}")
            continue
        flags.append({"name": f["name"], "detail": f.get("detail", ""), "say": spec["say"], "grade": spec["grade"], "cap": spec.get("cap")})
    total = min([raw] + [f["cap"] for f in flags if f["cap"]])
    band = next(b for b in std["grade_bands"] if total >= b["min"])
    checked = max_all / 100
    conf = "높음" if checked >= 0.9 and not lows else "보통" if checked >= 0.75 else "낮음"
    return {"total": total, "raw": raw, "capped": total < raw, "band": band, "confidence": conf, "checked_share": checked,
            "categories": cats, "missing": missing, "low_notes": lows, "flags": flags, "problems": problems}


def check_verdict(v, data=None):
    p = []
    if not v.get("summary"):
        p.append("summary(한 줄 결론)가 비어 있음")
    if not 2 <= len(v.get("strengths", [])) <= 5:
        p.append("잘한 점은 2~5개")
    if not 3 <= len(v.get("improvements", [])) <= 5:
        p.append("보완할 점은 3~5개")
    for i, s in enumerate(v.get("improvements", [])):
        for k in ("title", "why", "how", "grade"):
            if not s.get(k):
                p.append(f"보완할 점 {i+1}에 {k} 없음")
    weeks = v.get("plan", [])
    if any(type(w.get("week")) is not int for w in weeks) or sorted(w.get("week") for w in weeks) != [1, 2, 3, 4]:
        p.append("콘텐츠 계획은 1~4주차가 한 번씩")
    for w in weeks:
        if not 2 <= len(w.get("items", [])) <= 5:
            p.append(f"{w.get('week')}주차 편수는 2~5")
        for it in w.get("items", []):
            for k in ("day", "format", "title", "hook", "caption", "why"):
                if not it.get(k):
                    p.append(f"{w.get('week')}주차 '{it.get('title','?')}'에 {k} 없음")
            hk = it.get("hook", "")
            if not re.fullmatch(r"[^\[\]]*(\[[^\[\]]+\][^\[\]]*)*", hk):
                p.append(f"첫 화면 글씨의 [대괄호] 짝이 맞지 않음: {hk}")
            if len(hk.replace("[", "").replace("]", "")) > 30:
                p.append(f"첫 화면 글씨가 30자를 넘음: {it.get('hook')}")
    seen = set(v.get("sample_checked", []))
    if data is not None:
        known = {r["code"] for r in data["reels"]} | {x["code"] for x in data["posts"]}
        bad = sorted(seen - known)
        if bad:
            p.append("모은 자료에 없는 게시물 코드: " + ", ".join(bad))
        seen &= known
    if len(seen) < 6:
        p.append("직접 본 게시물(sample_checked)이 서로 다른 6개 미만")
    return p


# ---------- 보고서 ----------
def esc(s):
    return html.escape(str(s if s is not None else ""))


def hook_html(t):
    return re.sub(r"\[(.+?)\]", r'<em>\1</em>', esc(t))


def rn(n):
    """반 올림 정수(파이썬 round는 짝수 쪽으로 가서 4,610.5가 4,610이 됨)."""
    return int(math.floor(n + 0.5))


def fmt_n(n):
    if n is None:
        return "—"
    if n >= 10000:
        return f"{n/10000:.1f}만".replace(".0만", "만")
    return f"{rn(n):,}"


def ring(total, color):
    r, c = 70, 2 * math.pi * 70
    off = c * (1 - (total or 0) / 100)
    return (f'<svg viewBox="0 0 170 170" class="ring" role="img" aria-label="종합 점수 {total}점">'
            f'<circle cx="85" cy="85" r="{r}" fill="none" stroke="var(--line)" stroke-width="12"/>'
            f'<circle cx="85" cy="85" r="{r}" fill="none" stroke="{color}" stroke-width="12" stroke-linecap="round" '
            f'stroke-dasharray="{c:.1f}" stroke-dashoffset="{off:.1f}" transform="rotate(-90 85 85)"/>'
            f'<text x="85" y="92" text-anchor="middle" class="ring-num">{total}</text>'
            f'<text x="85" y="118" text-anchor="middle" class="ring-sub">/ 100</text></svg>')


def views_chart(data):
    """릴스마다 점 하나(날짜×조회수, 로그 눈금). 가운데값 선과 팔로워 선은 글로 직접 이름을 붙입니다."""
    m = data["metrics"]
    today = date.fromisoformat(data["today"])
    start = today - timedelta(days=365)
    pts = [r for r in data["reels"] if r["views"] and date.fromisoformat(r["date"]) > start]
    if len(pts) < 3:
        return ""
    W, H, L, R, T, B = 720, 300, 52, 16, 18, 34
    vmax = max(max(r["views"] for r in pts), m["followers"]) * 1.4
    vmin = max(min(r["views"] for r in pts) / 1.6, 10)
    lx = lambda d: L + (d - start).days / 365 * (W - L - R)
    ly = lambda v: T + (math.log10(vmax) - math.log10(max(v, vmin))) / (math.log10(vmax) - math.log10(vmin)) * (H - T - B)
    out = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="최근 1년 릴스 조회수">']
    k = 10 ** math.floor(math.log10(vmin))
    while k <= vmax:
        for mul in (1, 3):
            v = k * mul
            if vmin <= v <= vmax:
                y = ly(v)
                out.append(f'<line x1="{L}" x2="{W-R}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>'
                           f'<text x="{L-8}" y="{y+4:.1f}" text-anchor="end" class="tick">{fmt_n(v)}</text>')
        k *= 10
    d = date(start.year, start.month, 1)
    while d <= today:
        if d > start:
            x = lx(d)
            out.append(f'<text x="{x:.1f}" y="{H-10}" text-anchor="middle" class="tick">{d.month}월</text>')
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    for label, v, cls in (("팔로워 수", m["followers"], "ref-f"), ("보통 조회수", m["median_views"], "ref-m")):
        if v:
            y = ly(v)
            out.append(f'<line x1="{L}" x2="{W-R}" y1="{y:.1f}" y2="{y:.1f}" class="{cls}"/>'
                       f'<text x="{W-R}" y="{y-6:.1f}" text-anchor="end" class="ref-label">{label} {fmt_n(v)}</text>')
    top = set(m["top_codes"][:3])
    for r in sorted(pts, key=lambda r: r["code"] in top):
        x, y = lx(date.fromisoformat(r["date"])), ly(r["views"])
        cls = "dot hot" if r["code"] in top else "dot"
        out.append(f'<a href="https://www.instagram.com/reel/{r["code"]}/" target="_blank" rel="noopener">'
                   f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{6 if r["code"] in top else 4.5}" class="{cls}">'
                   f'<title>{r["date"]} · 조회수 {r["views"]:,}회</title></circle></a>')
        if r["code"] in top:
            anchor = "end" if x > W - 90 else "start"
            dx = -10 if anchor == "end" else 10
            out.append(f'<text x="{x+dx:.1f}" y="{y+4:.1f}" text-anchor="{anchor}" class="hot-label">{fmt_n(r["views"])}</text>')
    out.append("</svg>")
    return "".join(out)


CSS = """
:root{--bg:#F5F2EC;--card:#FFFFFF;--ink:#1C1A17;--sub:#5E5A53;--mute:#8C877E;--line:#E4DFD6;
--accent:#2E5B4F;--accent-soft:#E3EDE8;--warm:#B8532F;--warm-soft:#F6E6DE;--gold:#9A7A2E}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font-family:Pretendard,"Pretendard Variable",-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;
font-size:16px;line-height:1.65;word-break:keep-all;-webkit-font-smoothing:antialiased}
.wrap{max-width:780px;margin:0 auto;padding:40px 20px 80px}
.eyebrow{font-size:13px;letter-spacing:.08em;color:var(--mute);font-weight:600}
h1{font-size:30px;line-height:1.3;margin:6px 0 4px;letter-spacing:-.02em}
h2{font-size:21px;margin:56px 0 14px;letter-spacing:-.01em}
h2 .n{color:var(--accent);margin-right:8px;font-variant-numeric:tabular-nums}
h3{font-size:17px;margin:0 0 6px}
p{margin:0 0 10px}.sub{color:var(--sub)}.mute{color:var(--mute);font-size:14px}
a{color:var(--accent)}
.hero{display:grid;grid-template-columns:170px 1fr;gap:28px;align-items:center;background:var(--card);border-radius:20px;padding:28px;margin-top:22px;
box-shadow:0 1px 0 var(--line),0 12px 32px -24px rgba(28,26,23,.25)}
.ring{width:170px;height:170px}.ring-num{font-size:46px;font-weight:800;fill:var(--ink);font-variant-numeric:tabular-nums}
.ring-sub{font-size:14px;fill:var(--mute)}
.band{display:inline-block;font-weight:700;font-size:15px;padding:4px 12px;border-radius:99px;margin-bottom:10px}
.summary{font-size:18px;font-weight:600;line-height:1.55;letter-spacing:-.01em}
.conf{margin-top:10px;font-size:13px;color:var(--mute)}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:14px}
.stat{background:var(--card);border-radius:14px;padding:14px 14px 12px}
.stat b{display:block;font-size:22px;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.stat span{font-size:13px;color:var(--sub)}
.cats{background:var(--card);border-radius:18px;padding:8px 22px}
.cat{display:grid;grid-template-columns:150px 1fr 64px;gap:14px;align-items:center;padding:14px 0;border-bottom:1px solid var(--line)}
.cat:last-child{border-bottom:0}.cat .nm{font-weight:700}.cat .nt{grid-column:1/-1;margin-top:-6px;font-size:14px;color:var(--sub)}
.bar{height:10px;background:var(--line);border-radius:99px;overflow:hidden}.bar i{display:block;height:100%;border-radius:99px;background:var(--accent)}
.bar i.low{background:var(--warm)}.cat .sc{text-align:right;font-weight:700;font-variant-numeric:tabular-nums}
.chartbox{background:var(--card);border-radius:18px;padding:18px 14px 8px}.chartscroll{overflow-x:auto;direction:rtl}.chartscroll svg{direction:ltr}
.chart{width:100%;height:auto;display:block}.swipe{display:none}.grid{stroke:var(--line);stroke-width:1}
.tick{font-size:11px;fill:var(--mute)}.ref-f{stroke:var(--gold);stroke-width:1.5;stroke-dasharray:5 4}
.ref-m{stroke:var(--ink);stroke-width:2}.ref-label{font-size:12px;fill:var(--sub);font-weight:600}
.dot{fill:var(--accent);opacity:.55;stroke:var(--card);stroke-width:2}.dot.hot{fill:var(--warm);opacity:1}
.dot:hover{opacity:1}.hot-label{font-size:12px;font-weight:700;fill:var(--warm)}
.cards{display:grid;gap:12px}
.card{background:var(--card);border-radius:16px;padding:18px 20px;border-left:4px solid var(--accent)}
.card.fix{border-left-color:var(--warm)}.card.flag{border-left-color:var(--gold);background:#FBF7EC}.line{margin-top:6px;font-size:14px;color:var(--sub)}
.card .why,.card .how{font-size:15px}.card .how{background:var(--bg);border-radius:10px;padding:10px 12px;margin-top:8px}
.card .how b{color:var(--accent)}
.tag{display:inline-block;font-size:12px;font-weight:700;border-radius:6px;padding:1px 7px;margin-left:6px;vertical-align:2px}
.tA{background:var(--accent-soft);color:var(--accent)}.tB{background:#ECE6D6;color:var(--gold)}.tC{background:var(--line);color:var(--sub)}
.eff{background:var(--warm-soft);color:var(--warm)}
table{width:100%;border-collapse:collapse;background:var(--card);border-radius:14px;overflow:hidden;font-size:15px}
th,td{padding:11px 12px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:13px;color:var(--mute);font-weight:600}td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.week{margin-bottom:22px}.week h3{display:flex;gap:10px;align-items:baseline}.week h3 small{font-weight:500;color:var(--sub);font-size:14px}
.plan{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}
.pc{background:var(--card);border-radius:14px;padding:14px 16px;display:flex;flex-direction:column;gap:6px}
.pc .d{font-size:13px;color:var(--mute);font-weight:600}.pc .f{font-size:12px;font-weight:700;color:var(--accent)}
.pc .t{font-weight:700;line-height:1.4}.pc .hk{background:var(--ink);color:#fff;border-radius:8px;padding:8px 10px;font-weight:700;font-size:15px}
.pc .hk em{font-style:normal;color:#F3C969}.pc .cp{font-size:14px;color:var(--sub)}.pc .w{font-size:13px;color:var(--mute);border-top:1px dashed var(--line);padding-top:6px}
.new{font-size:11px;font-weight:700;color:var(--warm);margin-left:4px}
ul.rules{background:var(--card);border-radius:16px;padding:16px 20px 16px 38px;margin:0}ul.rules li{margin:4px 0}
details{background:var(--card);border-radius:16px;padding:14px 20px;margin-top:12px}summary{cursor:pointer;font-weight:700}
.foot{margin-top:48px;font-size:13px;color:var(--mute)}
@media (max-width:640px){.wrap{padding:28px 16px 64px}h1{font-size:25px}.hero{grid-template-columns:1fr;justify-items:center;text-align:center;padding:24px 18px}
.stats{grid-template-columns:repeat(2,1fr)}.cat{grid-template-columns:1fr 54px}.cat .bar{grid-column:1/-1;grid-row:2}.cat .nt{grid-row:3}
.chart{min-width:560px}.swipe{display:inline}.tick{font-size:14px}.ref-label{font-size:15px}}
"""


def render(data, verdict, res, std):
    m, prof = data["metrics"], data["profile"]
    uid = data["id"]
    total, band = res["total"], res["band"]
    color = band["color"]
    name = (prof.get("og_title") or "").split("(")[0].strip() or uid
    stats = [
        (fmt_n(m["followers"]), "팔로워"),
        (fmt_n(m["median_views"]), f"보통 조회수 (최근 릴스 {m['recent_count']}편)"),
        (f"{m['per_week']:.1f}개", "주당 게시 (최근 8주)"),
        (f"{m['days_since_last']}일 전", "마지막 게시"),
    ]
    h = [f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>@{esc(uid)} 인스타 계정 진단</title>'
         '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">'
         f'<style>{CSS}</style></head><body><main class="wrap">'
         f'<div class="eyebrow">인스타그램 계정 진단 · {esc(data["today"])}</div>'
         f'<h1>@{esc(uid)}</h1><p class="sub">{esc(name)}</p>'
         f'<section class="hero">{ring(total, color)}<div>'
         f'<span class="band" style="background:{band["soft"]};color:{color}">{esc(band["letter"])}등급 · {esc(band["name"])}</span>'
         f'<p class="summary">{esc(verdict["summary"])}</p>'
         f'<p class="conf">믿을 수 있는 정도: {res["confidence"]} — 100점 중 {res["checked_share"]*100:.0f}점어치를 실제로 확인했습니다.'
         f'{" 확인 못 한 항목은 빼고 다시 100점으로 환산했습니다." if res["missing"] else ""}'
         f'{f" 위험 깃발 때문에 {res['raw']}점에서 {total}점으로 낮췄습니다." if res["capped"] else ""}</p>'
         f'<p class="line">{esc(band["line"])}</p></div></section>'
         '<div class="stats">' + "".join(f'<div class="stat"><b>{esc(a)}</b><span>{esc(b)}</span></div>' for a, b in stats) + '</div>']

    h.append('<h2><span class="n">1</span>한눈에 보기</h2><div class="cats">')
    for c in res["categories"]:
        pct = (c["got"] / c["checked_max"]) if c["checked_max"] else 0
        sc = f'{c["scaled"]:.0f}/{c["max"]}' if c["scaled"] is not None else "확인 못 함"
        h.append(f'<div class="cat"><div class="nm">{esc(c["name"])}</div><div class="bar"><i class="{"low" if pct < .5 else ""}" '
                 f'style="width:{pct*100:.0f}%"></i></div><div class="sc">{sc}</div><div class="nt">{esc(c["note"])}</div></div>')
    h.append('</div>')

    ch = views_chart(data)
    if ch:
        h.append('<h2><span class="n">2</span>최근 1년 조회수</h2><div class="chartbox"><div class="chartscroll">' + ch + '</div>' +
                 '<p class="mute" style="padding:0 6px">점 하나가 릴스 한 편입니다. 붉은 점은 가장 많이 본 3편, 점을 누르면 그 릴스가 열립니다. '
                 '세로 눈금은 위로 갈수록 넓게 벌어집니다(1천 → 1만 → 10만).<span class="swipe"> 휴대폰에서는 옆으로 밀면 지난 달이 보입니다.</span></p></div>')

    if res["flags"]:
        h.append('<h2><span class="n">!</span>먼저 확인할 것</h2><div class="cards">')
        for f in res["flags"]:
            h.append(f'<div class="card flag"><h3>{esc(f["name"])}<span class="tag t{esc(f["grade"][0])}">근거 {esc(f["grade"])}</span></h3>'
                     f'<p class="why">{esc(f["detail"])}</p><p class="mute">{esc(f["say"])}</p></div>')
        h.append('</div>')

    h.append('<h2><span class="n">3</span>잘하고 있는 점</h2><div class="cards">')
    for s in verdict["strengths"]:
        h.append(f'<div class="card"><h3>{esc(s["title"])}</h3><p class="why">{esc(s.get("detail",""))}</p>'
                 + (f'<p class="mute">{esc(s["evidence"])}</p>' if s.get("evidence") else "") + '</div>')
    h.append('</div>')

    h.append('<h2><span class="n">4</span>먼저 보완할 점 <span class="mute">효과가 큰 순서</span></h2><div class="cards">')
    for i, s in enumerate(verdict["improvements"], 1):
        g = s.get("grade", "C")
        h.append(f'<div class="card fix"><h3>{i}. {esc(s["title"])}<span class="tag t{esc(g[0])}">근거 {esc(g)}</span>'
                 + (f'<span class="tag eff">효과 {esc(s["effect"])}</span>' if s.get("effect") else "")
                 + f'</h3><p class="why">{esc(s["why"])}</p><div class="how"><b>이렇게 해 보세요</b> · {esc(s["how"])}</div></div>')
    h.append('</div><p class="mute" style="margin-top:8px">근거 A = 인스타그램 공식 발표, B = 큰 규모 데이터 연구, C = 현장 경험·의견</p>')

    h.append('<h2><span class="n">5</span>가장 많이 본 릴스</h2><table><tr><th>올린 날</th><th>설명글 첫머리</th><th style="text-align:right">조회수</th></tr>')
    byc = {r["code"]: r for r in data["reels"]}
    for c in m["top_codes"]:
        r = byc[c]
        cap = (r.get("caption") or "").split("\n")[0][:60] or "—"
        h.append(f'<tr><td>{r["date"]}</td><td><a href="https://www.instagram.com/reel/{c}/" target="_blank" rel="noopener">{esc(cap)}</a></td>'
                 f'<td class="num">{r["views"]:,}</td></tr>')
    h.append('</table>')

    h.append('<h2><span class="n">6</span>4주 콘텐츠 계획</h2>'
             '<p class="sub">검은 칸은 영상 첫 화면에 넣을 글씨, 그 아래는 설명글 첫 줄입니다.</p>')
    for w in verdict["plan"]:
        h.append(f'<div class="week"><h3>{esc(w["week"])}주차 <small>{esc(w.get("theme",""))}</small></h3><div class="plan">')
        for it in w["items"]:
            h.append(f'<div class="pc"><div class="d">{esc(it["day"])} · <span class="f">{esc(it["format"])}</span>'
                     + ('<span class="new">새 시험</span>' if it.get("new_test") else "") +
                     f'</div><div class="t">{esc(it["title"])}</div><div class="hk">{hook_html(it["hook"])}</div>'
                     f'<div class="cp">{esc(it["caption"])}</div><div class="w">{esc(it["why"])}</div></div>')
        h.append('</div></div>')

    h.append('<h2><span class="n">7</span>꼭 지킬 것</h2><ul class="rules">' +
             "".join(f"<li>{esc(x)}</li>" for x in std["always_rules"]) + '</ul>')

    h.append('<details><summary>점수를 어떻게 매겼나요</summary>')
    for c in res["categories"]:
        h.append(f'<p style="margin-top:14px"><b>{esc(c["name"])}</b></p><table><tr><th>항목</th><th>근거</th><th style="text-align:right">점수</th></tr>')
        for it in c["items"]:
            p = "확인 못 함" if it["points"] is None else f'{it["points"]:g}/{it["max"]}'
            low = f'<br><span class="mute">낮은 확신: {esc(it["low"])}</span>' if it.get("low") else ""
            h.append(f'<tr><td>{esc(it["name"])}<span class="tag t{esc((it["grade"] or "C")[0])}">{esc(it["grade"].split(" /")[0])}</span></td>'
                     f'<td>{esc(it["evidence"])}{low}</td><td class="num">{p}</td></tr>')
        h.append('</table>')
    h.append('<p class="mute" style="margin-top:12px">숫자 항목 55점은 공개 숫자로 자동 계산, 눈 항목 45점은 게시물을 직접 보고 정해진 구간 중에서 고릅니다. '
             '항목 비중과 등급 구간은 업계 표준이 없어 우리가 정한 첫 판입니다. 다른 가게와 순위를 매기기보다 지난번보다 나아졌는지 보는 데 쓰세요.</p>')
    h.append('</details>')
    unv = list(verdict.get("unverified", [])) + res["missing"]
    if unv:
        h.append('<details><summary>확인하지 못한 것</summary><ul>' + "".join(f"<li>{esc(x)}</li>" for x in unv) + '</ul></details>')
    h.append(f'<p class="foot">공개된 화면만 읽어 만든 진단입니다(로그인한 화면에서 읽기만 함, 인사이트·예약 수는 볼 수 없음). '
             f'릴스 {len(data["reels"])}편, 직접 본 게시물 {len(verdict.get("sample_checked", []))}개. 기준: 채점표 {esc(std["version"])}.</p>')
    h.append('</main></body></html>')
    return "".join(h)


def render_md(data, verdict, res, std):
    m = data["metrics"]
    L = [f"# @{data['id']} 인스타 계정 진단 ({data['today']})", "",
         f"**{res['total']}점 · {res['band']['letter']}등급 {res['band']['name']}** (믿을 수 있는 정도 {res['confidence']})", "", verdict["summary"], "",
         "## 한눈에 보기", "", "| 분야 | 점수 |", "|---|---:|"]
    for c in res["categories"]:
        sc = "확인 못 함" if c["scaled"] is None else f"{c['scaled']:.0f}/{c['max']}"
        L.append(f"| {c['name']} | {sc} |")
    if res["flags"]:
        L += ["", "## 먼저 확인할 것", ""] + [f"- **{f['name']}** — {f['detail']} {f['say']}" for f in res["flags"]]
    L += ["", "## 잘하고 있는 점", ""] + [f"- **{s['title']}** — {s.get('detail','')}" for s in verdict["strengths"]]
    L += ["", "## 먼저 보완할 점", ""]
    for i, s in enumerate(verdict["improvements"], 1):
        L += [f"{i}. **{s['title']}** (근거 {s['grade']}) — {s['why']}", f"   - 이렇게: {s['how']}"]
    L += ["", "## 4주 콘텐츠 계획", ""]
    for w in verdict["plan"]:
        L.append(f"### {w['week']}주차 {w.get('theme','')}")
        for it in w["items"]:
            L.append(f"- {it['day']} · {it['format']}{' (새 시험)' if it.get('new_test') else ''} — **{it['title']}** / 첫 화면: “{it['hook']}” / 설명글: {it['caption']} / 왜: {it['why']}")
        L.append("")
    L += ["## 꼭 지킬 것", ""] + [f"- {r}" for r in std["always_rules"]]
    miss = [f"{x['id']} {x['name']}: {x['why']}" if isinstance(x, dict) else str(x) for x in res.get("missing", [])]
    unv = list(verdict.get("unverified", [])) + [f"재지 못한 항목 — {x}" for x in miss] + [f"낮은 확신 — {x}" for x in res.get("low_notes", [])]
    if unv:
        L += ["", "## 확인하지 못한 것", ""] + [f"- {x}" for x in unv]
    L += ["", f"점수는 남과 순위를 매기기보다 4주 뒤 같은 기준으로 다시 진단해 비교하는 데 쓰세요. 기준: 채점표 {std['version']}."]
    return "\n".join(L)


def cmd_finish(uid):
    d = ROOT / f"진단_{uid}"
    data = json.loads((d / "데이터.json").read_text())
    verdict = json.loads((d / "판정.json").read_text())
    std = json.loads((ROOT / "기준.json").read_text())
    res = score(data, verdict, std)
    probs = res["problems"] + check_verdict(verdict, data)
    if probs:
        print("판정.json을 고쳐 주세요:")
        for p in probs:
            print(" -", p)
        sys.exit(2)
    (d / "결과.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    (d / "보고서.html").write_text(render(data, verdict, res, std))
    (d / "보고서.md").write_text(render_md(data, verdict, res, std))
    print(f"완성: {res['total']}점 · {res['band']['name']} · 믿을 수 있는 정도 {res['confidence']}")
    for c in res["categories"]:
        print(f"  {c['name']}: {c['scaled']}/{c['max']}")
    print("보고서:", d / "보고서.html")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("정리", "완성"):
        sys.exit(__doc__)
    uid = sys.argv[2].strip("@/").split("/")[-1].split("?")[0]
    (cmd_tidy if sys.argv[1] == "정리" else cmd_finish)(uid)

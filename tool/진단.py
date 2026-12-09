#!/usr/bin/env python3
"""인스타 계정 진단기.

  python3 계정진단/진단.py 정리 <아이디>   # 모은 원자료 → 데이터.json + 판정_틀.json
  python3 계정진단/진단.py 신호 <아이디>   # 인사이트.json → 신호표·가장 크게 벌어진 숫자 (판정 쓰기 전에 봄)
  python3 계정진단/진단.py 완성 <아이디>   # 데이터.json + 판정.json (+ 인사이트.json) → 결과.json, 보고서.html, 보고서.md, 기록/<날짜>.json
  python3 계정진단/진단.py 비교 <아이디>   # 기록/ 속 진단들 → 비교.md (예약·문의 수가 첫 줄)

원자료(계정진단/진단_<아이디>/): 프로필.json, 릴스.csv(코드,조회수글자,고정,순서), 설명글.json
인사이트.json(있으면): 가게가 보내 준 인사이트 캡처 숫자. 점수에는 넣지 않고 신호표·할 일·전후 비교에 씀.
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


def follower_range(data):
    """화면에 '1만'·'10K'처럼 줄여 보인 팔로워 수 → (가장 작은 수, 가장 큰 수, 화면 글자). 정확한 수가 보였으면 None.
    반올림인지 버림인지 공식 설명이 없어 둘 다 덮습니다('1만' → 9,500~10,999)."""
    if data.get("followers_exact"):
        return None  # 인사이트의 정확한 총 팔로워를 씀
    prof = data.get("profile") or {}
    mul = {"만": 1e4, "천": 1e3, "억": 1e8, "K": 1e3, "k": 1e3, "M": 1e6, "m": 1e6}
    num_re = r"([0-9][0-9,]*(?:\.[0-9]+)?)"
    unit_re = r"(?:(만|천|억)(?=명(?![가-힣])|[^가-힣]|$)|([KkMm])(?![A-Za-z]))"
    pats = (rf"팔로워[ \t]*{num_re}[ \t]*{unit_re}?", rf"{num_re}[ \t]*{unit_re}?(?=[ \t]*(?i:followers)\b)")
    for src in (prof.get("header_text") or "", prof.get("meta_description") or ""):
        for pat in pats:
            m = re.search(pat, src)
            if not m:
                continue
            unit = m.group(2) or m.group(3)
            if not unit:
                return None
            num = m.group(1).replace(",", "")
            u, val = mul[unit], float(num)
            dec = len(num.split(".")[1]) if "." in num else 0
            step = u / 10 ** dec if dec else (u / 10 if val < 10 else u)
            v = val * u
            return max(1, int(round(v - step / 2))), max(1, int(round(v + step - 1))), m.group(0).replace("팔로워", "").strip()
    return None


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

    reacts = {x.get("id"): x for x in (json.loads((d / "반응.json").read_text()) if (d / "반응.json").exists() else []) if not x.get("err")}
    for r in reels:  # 릴스 화면 단추 줄에서 읽은 공개 숫자 (가린 칸은 None)
        x = reacts.get(r["code"])
        if x:
            r["react"] = {k: parse_count(x.get(k)) for k in ("likes", "comments", "reposts", "shares")}

    std = json.loads((ROOT / "기준.json").read_text())
    data = {"id": uid, "today": today.isoformat(), "profile": prof, "counts": counts, "grid_collected": (d / "격자.csv").exists(),
            "reels": reels, "posts": posts, "metrics": metrics(reels, posts, counts, today, std)}
    (d / "데이터.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))

    tmpl = {"summary": "", "items": {}, "flags": [], "strengths": [], "improvements": [], "plan": [], "unverified": [],
            "sample_checked": [], "keep_formats": [], "_안내": "improvements·plan 항목마다 target(기준.json signals 이름: 이 일로 올리려는 숫자). keep_formats: 계속 다시 찍을 형식 3개 [{name, why, target}]. 4·8주 재진단이면 plan_done: [{title, done, evidence}]. items: 눈으로 판정하는 항목만. points는 기준.json의 allowed 값 중 하나, null=확인 못 함. evidence에 본 게시물 예시를 꼭 적음. flags: [{name, detail}] (이름은 기준.json flags)."}
    for cat in std["categories"]:
        for it in cat["items"]:
            if not it.get("auto"):
                tmpl["items"][it["id"]] = {"points": None, "evidence": "", "_rule": it["rule"]}
    (d / "판정_틀.json").write_text(json.dumps(tmpl, ensure_ascii=False, indent=1))
    (d / "인사이트_틀.json").write_text(json.dumps(insight_template(data, std["fresh_days"]), ensure_ascii=False, indent=1))
    m = data["metrics"]
    print(f"정리됨: 릴스 {len(reels)}편, 게시물(격자+릴스) {len(posts)}개, 팔로워 {counts['followers']:,}")
    print("숫자:", json.dumps({k: v for k, v in m.items() if not isinstance(v, (list, dict))}, ensure_ascii=False))
    print("설명글을 읽을 릴스(최근 12·많이 본 5·적게 본 2):", " ".join(m["sample_codes"]))
    rc = [r["code"] for r in reels if r.get("views") and not r.get("pinned") and date.fromisoformat(r["date"]) <= today - timedelta(days=std["fresh_days"])][:std["recent_reels"]]
    print("반응 숫자(5_반응.js)를 읽을 릴스(올린 지 7일 넘은 최근 릴스, 고정 제외):", " ".join(rc))
    nr = sum(1 for r in reels if r.get("react"))
    print(f"반응 숫자(5_반응.js)를 읽은 릴스: {nr}편" + ("" if nr else " — 위 릴스를 하나씩 열어 5_반응.js로 읽고 반응.json에 모은 뒤 정리를 다시 돌리세요."))
    if not data["grid_collected"]:
        print("주의: 격자.csv가 없어 꾸준함·형식 섞기를 릴스만으로 계산했습니다.")
    print("다음: 가게에 인사이트 캡처를 요청(인사이트_받는법.md). 받으면 인사이트_틀.json → 인사이트.json으로 채움. 못 받으면 건너뜀.")
    print("      판정_틀.json을 판정.json으로 채운 뒤 '완성'")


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
    caps = [f["cap"] for f in flags if f["cap"]]
    total = min([raw] + caps)
    letter = lambda t: next(b for b in std["grade_bands"] if t >= b["min"])["letter"]
    band = next(b for b in std["grade_bands"] if total >= b["min"])
    # 팔로워가 '1만'처럼 줄여 보이면 가능한 양 끝으로 N1을 다시 계산
    ends, follower_note = [], None
    fr = follower_range(data)
    n1 = next((r for c in cats for r in c["items"] if r["id"] == "N1"), None)
    if (fr and n1 and n1["points"] is not None and max_all and m.get("reel_total")
            and m.get("recent_count", 0) >= 3 and m.get("median_views") is not None):
        it1 = next(i for c in std["categories"] for i in c["items"] if i["id"] == "N1")
        edges = [x for t in std["tiers"] for b in [int(min(t["under"], 1e15))] if fr[0] < b <= fr[1] for x in (b - 1, b)]
        alts = []
        for F in sorted({fr[0], fr[1], *edges}):  # 구간표가 바뀌는 자리(1만 명 등)도 함께 봄
            mm = dict(m, followers=F, median_ratio=m["median_views"] / F)
            a = auto_item(it1, mm, std)[0]
            if a is None:
                continue
            alts.append(a)
            ends.append(min([round((got_all - n1["points"] + a) / max_all * 100)] + caps))
        follower_note = (f"팔로워 수가 줄여 표시되어(화면 표시 '{fr[2]}') 실제 {fr[0]:,}~{fr[1]:,}명일 수 있습니다. "
                         + ("어느 쪽이든 보통 조회수 점수는 같습니다." if len(set(alts + [n1["points"]])) == 1
                            else f"그 범위에서 보통 조회수 점수가 {min(alts + [n1['points']])}~{max(alts + [n1['points']])}점으로 달라집니다."))
    w = std.get("score_wobble", 5)
    lo, hi = max(0, min([total - w] + ends)), min([100, max([total + w] + ends)] + caps)
    near = sorted({letter(t) for t in range(lo, hi + 1)} - {band["letter"]})
    border = "·".join(sorted({band["letter"], *near})) + " 경계" if near else None
    checked = max_all / 100
    conf = "높음" if checked >= 0.9 and not lows else "보통" if checked >= 0.75 else "낮음"
    return {"total": total, "raw": raw, "capped": total < raw, "band": band, "range": [lo, hi], "border": border,
            "follower_note": follower_note, "confidence": conf, "checked_share": checked,
            "categories": cats, "missing": missing, "low_notes": lows, "flags": flags, "problems": problems}


def check_verdict(v, data=None, std=None):
    p = []
    sigs = (std or {}).get("signals")
    def tgt(where, t):
        if sigs is not None and t not in sigs:
            p.append(f"{where}의 target(올릴 숫자)은 기준.json signals 중 하나: {', '.join(sigs)} (지금 {t!r})")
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
        tgt(f"보완할 점 {i+1}", s.get("target"))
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
            tgt(f"{w.get('week')}주차 '{it.get('title','?')}'", it.get("target"))
            hk = it.get("hook", "")
            if not re.fullmatch(r"[^\[\]]*(\[[^\[\]]+\][^\[\]]*)*", hk):
                p.append(f"첫 화면 글씨의 [대괄호] 짝이 맞지 않음: {hk}")
            if len(hk.replace("[", "").replace("]", "")) > 30:
                p.append(f"첫 화면 글씨가 30자를 넘음: {it.get('hook')}")
    kf = v.get("keep_formats") or []
    if sigs is not None and len(kf) != 3:
        p.append("계속 다시 찍을 형식(keep_formats)은 3개")
    for i, f in enumerate(kf):
        for k in ("name", "why"):
            if not f.get(k):
                p.append(f"계속 찍을 형식 {i+1}에 {k} 없음")
        tgt(f"계속 찍을 형식 {i+1}", f.get("target"))
    for i, x in enumerate(v.get("plan_done") or []):
        if not x.get("title") or type(x.get("done")) is not bool or len((x.get("evidence") or "").strip()) < 10:
            p.append(f"지난 계획 확인 {i+1}: title, done(true/false), evidence(본 게시물 등 10자 이상)가 필요")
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


# ---------- 인사이트 (가게 주인만 보는 숫자) ----------
INSIGHT_NUM = {"views", "reach", "interactions", "engaged", "followers_total", "profile_visits", "link_taps"}
REEL_NUM = {"length_s", "views", "reach", "watch_time_s", "avg_watch_s", "likes", "comments", "shares", "saves", "follows", "skip_rate"}


def _num(v):
    return v is not None and not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and v >= 0


def check_insight(ins):
    """인사이트.json 모양 점검. 문제 목록을 돌려줌."""
    p = []
    per = ins.get("period") or {}
    try:
        a, b = date.fromisoformat(per.get("from", "")), date.fromisoformat(per.get("to", ""))
        if not 1 <= (b - a).days + 1 <= 90:
            p.append("인사이트 기간은 1~90일 (앱이 최근 90일까지만 보여 줌)")
    except (TypeError, ValueError):
        p.append("인사이트 period.from/to를 YYYY-MM-DD로 적어야 함")
    if len((ins.get("source") or "").strip()) < 5:
        p.append("인사이트 source(언제 받은 어떤 캡처인지)를 적어야 함")
    for k, v in (ins.get("account") or {}).items():
        if k in INSIGHT_NUM and v is not None and not _num(v):
            p.append(f"인사이트 account.{k}는 0 이상의 숫자 또는 null")
    seen = set()
    for i, r in enumerate(ins.get("reels") or []):
        c = r.get("code")
        if not c:
            p.append(f"인사이트 릴스 {i+1}에 code 없음")
        else:
            try:
                shortcode_date(c)
            except (TypeError, ValueError):
                p.append(f"인사이트 릴스 {i+1}의 code가 릴스 주소 코드가 아님")
            if c in seen:
                p.append(f"인사이트 릴스 {c}가 두 번 적힘 (가운데 값이 틀어짐)")
            seen.add(c)
        for k, v in r.items():
            if k in REEL_NUM and v is not None and not _num(v):
                p.append(f"인사이트 릴스 {r.get('code')}의 {k}는 0 이상의 숫자 또는 null")
        if r.get("skip_rate") is not None and _num(r["skip_rate"]) and r["skip_rate"] > 1:
            p.append(f"인사이트 릴스 {r.get('code')}의 skip_rate는 0~1 (65%면 0.65)")
    biz = ins.get("business") or {}
    for k in ("bookings", "inquiries"):
        if biz.get(k) is not None and not _num(biz[k]):
            p.append(f"인사이트 business.{k}는 0 이상의 숫자 또는 null")
    return p


def insight_signals(ins, today, std):
    """신호별 {value, n, best:(code, value)}. 값이 없으면 value None과 이유."""
    fresh = std["fresh_days"]
    out = {}
    rows = []
    for r in ins.get("reels") or []:
        try:
            d = shortcode_date(r["code"])
        except (ValueError, KeyError):
            continue
        if d > today - timedelta(days=fresh):
            continue  # 올린 지 7일이 안 된 릴스는 숫자가 아직 자라는 중
        reach = r.get("reach")
        v = {}
        if _num(reach) and reach > 0:
            for k, src in (("shares_per_reach", "shares"), ("likes_per_reach", "likes"), ("saves_per_reach", "saves"), ("follows_per_reach", "follows")):
                if _num(r.get(src)):
                    v[k] = r[src] / reach
        if _num(r.get("avg_watch_s")) and _num(r.get("length_s")) and r["length_s"] > 0:
            v["watch_ratio"] = r["avg_watch_s"] / r["length_s"]
        if _num(r.get("skip_rate")):
            v["skip_rate"] = r["skip_rate"]
        rows.append((r["code"], v))
    need = std.get("insight_min_reels", 3)
    for k in ("watch_ratio", "shares_per_reach", "likes_per_reach", "saves_per_reach", "follows_per_reach", "skip_rate"):
        vals = [(c, v[k]) for c, v in rows if k in v]
        if len(vals) < need:
            out[k] = {"value": None, "n": len(vals), "why": f"이 숫자가 적힌 7일 넘은 릴스가 {len(vals)}편({need}편 필요)"}
            continue
        best = (min if k == "skip_rate" else max)(vals, key=lambda x: x[1])
        out[k] = {"value": median([x for _, x in vals]), "n": len(vals), "best": list(best)}
    acc = ins.get("account") or {}
    reach, pv, lt = acc.get("reach"), acc.get("profile_visits"), acc.get("link_taps")
    out["profile_visit_rate"] = ({"value": pv / reach, "n": 1} if _num(reach) and reach > 0 and _num(pv)
                                 else {"value": None, "why": "조회한 사람·프로필 방문 숫자를 받지 못함"})
    out["link_tap_rate"] = ({"value": lt / pv, "n": 1} if _num(pv) and pv > 0 and _num(lt)
                            else {"value": None, "why": "프로필 방문·링크 누름 숫자를 받지 못함"})
    biz = ins.get("business") or {}
    parts = [k for k in ("bookings", "inquiries") if _num(biz.get(k))]
    out["bookings"] = ({"value": sum(biz[k] for k in parts), "n": 1, "parts": parts} if parts else {"value": None, "why": "예약·문의 수를 받지 못함"})
    return out


PUB = {"pub_shares_per_view": "shares", "pub_likes_per_view": "likes", "pub_reposts_per_view": "reposts", "pub_comments_per_view": "comments"}
PUB_WHAT = {"shares": "공유", "likes": "좋아요", "reposts": "리포스트", "comments": "댓글"}


def public_signals(data, std):
    """공개 릴스 화면의 반응 숫자 ÷ 조회수. 최근(7일 넘은) 릴스 기준, 신호별 {value, n, best}."""
    today = date.fromisoformat(data["today"])
    ripe = [r for r in data["reels"] if r.get("views") and date.fromisoformat(r["date"]) <= today - timedelta(days=std["fresh_days"])]
    recent = [r for r in ripe if not r.get("pinned")][:std["recent_reels"]]
    read = [r for r in recent if r.get("react")]
    if not read:
        return {}
    need = std.get("insight_min_reels", 3)
    out = {}
    for k, src in PUB.items():
        vals = [(r["code"], r["react"][src] / r["views"]) for r in read if r["react"].get(src) is not None]
        if len(vals) < need:
            out[k] = {"value": None, "n": len(vals), "why": f"{PUB_WHAT[src]} 수가 보인 릴스가 {len(vals)}/{len(read)}편({need}편 필요, 가려 두면 안 보임)"}
            continue
        best = max(vals, key=lambda x: x[1])
        out[k] = {"value": median([x for _, x in vals]), "n": len(vals), "total": len(read), "best": list(best)}
    return out


SKIP_REF = "팔로워 1천~5천 브랜드 계정의 참고 평균 65.5%(Socialinsider 2026)"


def skip_note(data):
    f = (data.get("metrics") or {}).get("followers")
    return "" if f is None or 1000 <= f <= 5000 else " (이 계정은 팔로워 규모가 달라 참고로만 보세요)"


def weakest_signal(sig):
    """내 가장 좋았던 릴스와 가운데 값의 차이가 가장 큰 릴스 신호. (키, 배수) 또는 None."""
    # 인스타가 꼽은 상위 신호 셋(인사이트)만 보고, 인사이트가 없으면 공개 화면의 공유·좋아요로 봄
    for group in (("watch_ratio", "shares_per_reach", "likes_per_reach"), ("pub_shares_per_view", "pub_likes_per_view")):
        best = None
        for k in group:
            x = sig.get(k) or {}
            if x.get("value") is None or not x.get("best") or x["best"][1] <= x["value"]:
                continue
            times = x["best"][1] / x["value"] if x["value"] > 0 else float("inf")
            if best is None or times > best[1]:
                best = (k, times)
        if best:
            return best
    return None


def signal_values(data, sig):
    """보고서·기록에 쓸 신호값 한 벌 (인사이트 + 공개 화면)."""
    m = data["metrics"]
    vals = {k: (sig.get(k) or {}).get("value") for k in sig}
    vals["median_views"] = m.get("median_views")
    vals["per_week"] = m.get("per_week")
    vals["followers"] = m.get("followers")
    return vals


def disp(k, v, std):
    """화면에 보이는 자리까지 반올림한 숫자 (%는 퍼센트 단위)."""
    u = std["signals"][k]["unit"]
    if u == "%":
        return rn(v * 1000) / 10 if v < 0.1 else rn(v * 100)
    if u == "개":
        return rn(v * 10) / 10
    return rn(v)


def fmt_sig(k, v, std):
    if v is None:
        return "모름"
    u, x = std["signals"][k]["unit"], disp(k, v, std)  # 반올림은 disp 한 곳에서만
    if u == "%":
        return f"{x:.1f}%" if v < 0.1 else f"{x}%"
    if u == "개":
        return f"{x:.1f}개"
    return f"{x:,}{u}"


def save_snapshot(d, data, verdict, res, sig, ins, std):
    snap = {"date": data["today"], "method": {"insight": "인사이트+공개 화면", "bookings": "예약 수+공개 화면", None: "공개 화면만"}[insight_kind(ins)],
            "period": (ins or {}).get("period"), "score": res["total"], "range": res["range"], "grade": res["band"]["letter"],
            "values": signal_values(data, sig), "rules": std["version"], "followers_exact": follower_range(data) is None,
            "bookings_parts": (sig.get("bookings") or {}).get("parts")}
    pd = verdict.get("plan_done")
    if pd:
        snap["plan_done"] = [sum(1 for x in pd if x.get("done") is True), len(pd)]
    hist = d / "기록"
    hist.mkdir(exist_ok=True)
    (hist / f"{data['today']}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1))
    return snap


def load_history(d):
    hist = d / "기록"
    out = []
    for f in sorted(hist.glob("????-??-??.json")) if hist.exists() else []:  # 날짜 이름만 (지난 판정·인사이트 사본은 뺌)
        try:
            s = json.loads(f.read_text())
            date.fromisoformat(s["date"])
            if not isinstance(s.get("values"), dict) or "method" not in s:
                continue  # 모양이 망가진 기록은 건너뜀
            out.append(s)
        except (ValueError, KeyError, json.JSONDecodeError):
            continue
    return sorted(out, key=lambda s: s["date"])


def compare(hist, std):
    """전후 비교 표: 행 = 신호(예약·문의 첫 줄), 열 = 진단 날짜. 둘 이상일 때만."""
    if len(hist) < 2:
        return None
    first = date.fromisoformat(hist[0]["date"])
    cols = [("처음" if i == 0 else f"+{(date.fromisoformat(s['date']) - first).days}일") + f" ({s['date']})" for i, s in enumerate(hist)]
    rows = []
    for k in std["signals_order"]:
        vs = [s["values"].get(k) for s in hist]
        if all(v is None for v in vs):
            continue
        a, b = vs[0], vs[-1]
        lower_better = k == "skip_rate"
        if a is None or b is None:
            ch = "—"
        else:
            delta = round(disp(k, b, std) - disp(k, a, std), 1)  # 화면에 보이는 숫자끼리의 차이
            if delta == 0:
                ch = "같음"
            else:
                up = delta > 0
                good = up != lower_better
                u = std["signals"][k]["unit"]
                amt = (f"{abs(delta):.1f}".rstrip("0").rstrip(".") + "%p" if u == "%" else
                       f"{abs(delta):.1f}개" if u == "개" else f"{rn(abs(delta)):,}{u}")
                ch = ("▲ " if up else "▼ ") + amt + (" 좋아짐" if good else " 나빠짐")
        rows.append({"key": k, "name": std["signals"][k]["name"], "cells": [fmt_sig(k, v, std) for v in vs], "change": ch})
    rows.append({"key": "score", "name": "진단 점수", "cells": [f"{s['score']}점 {s['grade']}" for s in hist], "change":
                 "같음" if hist[0]["score"] == hist[-1]["score"] else f"{hist[-1]['score'] - hist[0]['score']:+d}점"})
    done = [s.get("plan_done") for s in hist]
    if any(done):
        rows.append({"key": "plan_done", "name": "지난 계획 중 한 것", "cells": [f"{x[0]}/{x[1]}" if x else "—" for x in done], "change": "—"})
    notes = ["한 가게만 보면, 나아진 것이 조언 덕분인지 계절·행사 같은 다른 이유인지까지는 증명하지 못합니다. 그래서 '지난 계획 중 한 것'을 함께 봅니다."]
    if len({s["method"] for s in hist}) > 1:
        notes.append("진단마다 쓴 자료가 다릅니다(인사이트·예약 수·공개 화면 중 무엇을 썼는지). 숫자는 두 진단 모두에 있는 칸만 비교하세요.")
    pers = [s.get("period") for s in hist if s.get("period")]
    lens = {(date.fromisoformat(p["to"]) - date.fromisoformat(p["from"])).days + 1 for p in pers if p.get("from") and p.get("to")}
    if len(lens) > 1:
        notes.append("인사이트 기간 길이가 진단마다 달라 예약·문의 수를 그대로 비교하기 어렵습니다. 매번 '최근 30일'로 받으세요.")
    if len({bool(s.get("followers_exact")) for s in hist}) > 1:
        notes.append("팔로워 수를 한 번은 화면의 줄인 표시('1만' 등)로, 한 번은 인사이트의 정확한 수로 계산해 보통 조회수 점수가 조금 다를 수 있습니다.")
    if len({tuple(s.get("bookings_parts") or ()) for s in hist if s["values"].get("bookings") is not None}) > 1:
        notes.append("예약·문의 수에 넣은 것이 진단마다 다릅니다(예약만 / 예약+문의). 같은 것끼리 세어 주세요.")
    if len({s.get("rules") for s in hist}) > 1:
        notes.append("채점 기준판이 바뀌어 점수 차이에는 기준 변화도 섞여 있습니다. 숫자 줄을 먼저 보세요.")
    return {"cols": cols, "rows": rows, "notes": notes}


def compare_md(cmp):
    L = ["| 숫자 | " + " | ".join(cmp["cols"]) + " | 처음 → 지금 |", "|---|" + "---:|" * len(cmp["cols"]) + "---|"]
    for r in cmp["rows"]:
        L.append(f"| {r['name']} | " + " | ".join(r["cells"]) + f" | {r['change']} |")
    return L + [""] + [f"- {n}" for n in cmp["notes"]]


def insight_template(data, fresh_days=7):
    cut = date.fromisoformat(data["today"]) - timedelta(days=fresh_days)
    codes = [r["code"] for r in data["reels"] if not r.get("pinned") and date.fromisoformat(r["date"]) <= cut][:12]
    return {"_안내": "인사이트_받는법.md대로 받은 캡처를 보고 Claude가 채움. 안 보이는 칸은 null. 비율이 아니라 화면 숫자 그대로. skip_rate만 0~1.",
            "source": "", "period": {"from": "", "to": ""},
            "account": {"views": None, "reach": None, "interactions": None, "engaged": None, "followers_total": None,
                        "profile_visits": None, "link_taps": None},
            "reels": [{"code": c, "length_s": None, "views": None, "reach": None, "watch_time_s": None, "avg_watch_s": None,
                       "likes": None, "comments": None, "shares": None, "saves": None, "follows": None, "skip_rate": None} for c in codes],
            "business": {"bookings": None, "inquiries": None, "source": ""}}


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
.range{font-size:15px;font-weight:600;margin:10px 0 4px}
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
.tgt{margin-top:8px;font-size:14px;font-weight:600;color:var(--accent);background:var(--accent-soft);border-radius:8px;padding:6px 10px}
.pc .tg{font-size:12px;font-weight:700;color:var(--accent)}
.tablewrap{overflow-x:auto}tr.first td{background:var(--accent-soft);font-weight:700}
td.up{color:var(--accent);font-weight:700}td.down{color:var(--warm);font-weight:700}
.weak{background:var(--warm-soft);border-radius:12px;padding:12px 16px;margin:0 0 10px;font-size:15px}.weak b{color:var(--warm)}
tr.weakrow td{background:var(--warm-soft)}
table.cmp td:first-child{min-width:132px}table.cmp th small{display:block;font-weight:500}table.cmp td:last-child{white-space:nowrap}
.funnel{background:var(--card);border-radius:14px;padding:12px 16px;margin-top:10px;font-size:15px}
@media (max-width:640px){.wrap{padding:28px 16px 64px}h1{font-size:25px}.hero{grid-template-columns:1fr;justify-items:center;text-align:center;padding:24px 18px}
.stats{grid-template-columns:repeat(2,1fr)}.cat{grid-template-columns:1fr 54px}.cat .bar{grid-column:1/-1;grid-row:2}.cat .nt{grid-row:3}
.chart{min-width:560px}.swipe{display:inline}.tick{font-size:14px}.ref-label{font-size:15px}}
"""


def seen_note(x):
    """공개 화면 숫자가 일부 릴스에서만 보였으면 몇 편 중 몇 편인지 (가린 릴스를 0으로 세지 않았다는 표시)."""
    return f' (보인 {x["n"]}/{x["total"]}편)' if x.get("total") and x.get("n", 0) < x["total"] else ""


def tgt_line(k, vals, std):
    if k not in std["signals"]:
        return ""
    v = vals.get(k)
    src = std["signals"][k]["src"]
    now = fmt_sig(k, v, std) if v is not None else ("인사이트를 받으면 잽니다" if src == "인사이트" else "가게에 물어 적으면 잽니다" if src == "가게" else
                                                  "공개 화면에서 못 읽음(가려 둠 등)" if src == "공개 릴스" else "모름")
    return f'{std["signals"][k]["name"]} · 지금 {now}'


def render(data, verdict, res, std, sig=None, cmp=None):
    sig = sig or {}
    vals = signal_values(data, sig)
    m, prof = data["metrics"], data["profile"]
    uid = data["id"]
    total, band = res["total"], res["band"]
    color = band["color"]
    name = (prof.get("og_title") or "").split("(")[0].strip() or uid
    stats = [
        (f'{m["followers"]:,}' if data.get("followers_exact") else fmt_n(m["followers"]), "팔로워"),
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
         f'<p class="range">대략 {res["range"][0]}~{res["range"][1]}점{" · " + esc(res["border"]) if res["border"] else ""}'
         f' <span class="mute">(같은 계정을 다시 매기면 이만큼 흔들릴 수 있습니다)</span></p>'
         f'<p class="summary">{esc(verdict["summary"])}</p>'
         f'<p class="conf">믿을 수 있는 정도: {res["confidence"]} — 100점 중 {res["checked_share"]*100:.0f}점어치를 실제로 확인했습니다.'
         f'{" 확인 못 한 항목은 빼고 다시 100점으로 환산했습니다." if res["missing"] else ""}'
         f'{f" 위험 깃발 때문에 {res['raw']}점에서 {total}점으로 낮췄습니다." if res["capped"] else ""}'
         f'{" " + esc(res["follower_note"]) if res.get("follower_note") else ""}</p>'
         f'<p class="line">{esc(band["line"])}</p></div></section>'
         '<div class="stats">' + "".join(f'<div class="stat"><b>{esc(a)}</b><span>{esc(b)}</span></div>' for a, b in stats) + '</div>']

    if cmp:
        h.append('<h2><span class="n">0</span>지난 진단과 비교</h2><div class="tablewrap"><table class="cmp"><tr><th>숫자</th>'
                 + "".join(f'<th>{esc(c.split(" (")[0])}<small>{esc(c.split(" (")[-1].rstrip(")"))}</small></th>' for c in cmp["cols"]) + '<th>처음 → 지금</th></tr>')
        for r in cmp["rows"]:
            cls = "up" if "좋아짐" in r["change"] else "down" if "나빠짐" in r["change"] else ""
            h.append(f'<tr{" class=first" if r["key"] == "bookings" else ""}><td>{esc(r["name"])}</td>'
                     + "".join(f'<td class="num">{esc(c)}</td>' for c in r["cells"]) + f'<td class="num {cls}">{esc(r["change"])}</td></tr>')
        h.append('</table></div><ul class="mute">' + "".join(f"<li>{esc(n)}</li>" for n in cmp["notes"]) + '</ul>')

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

    h.append('<h2><span class="n">!</span>먼저 확인할 것</h2><div class="cards">')
    st = std["status_check"]
    h.append(f'<div class="card flag"><h3>{esc(st["title"])}<span class="tag t{esc(st["grade"][0])}">근거 {esc(st["grade"])}</span></h3>'
             f'<p class="why">{esc(st["why"])}</p><div class="how"><b>이렇게 해 보세요</b> · {esc(st["how"])}</div></div>')
    for f in res["flags"]:
        h.append(f'<div class="card flag"><h3>{esc(f["name"])}<span class="tag t{esc(f["grade"][0])}">근거 {esc(f["grade"])}</span></h3>'
                 f'<p class="why">{esc(f["detail"])}</p><p class="mute">{esc(f["say"])}</p></div>')
    h.append('</div>')

    h.append('<h2><span class="n">2</span>인스타가 실제로 보는 신호</h2>')
    if sig:
        wk = weakest_signal(sig)
        if wk:
            x = sig[wk[0]]
            times = "0에서 차이" if wk[1] == float("inf") else f"{wk[1]:.1f}배"
            h.append(f'<p class="weak"><b>가장 크게 벌어진 숫자: {esc(std["signals"][wk[0]]["name"])}</b> — 지금 {esc(fmt_sig(wk[0], x["value"], std))}{esc(seen_note(x))}, '
                     f'가장 좋았던 내 릴스는 {esc(fmt_sig(wk[0], x["best"][1], std))} ({times}). 이미 한 번 해낸 숫자라 다시 닿을 수 있습니다.</p>')
        sk = (sig.get("skip_rate") or {}).get("value")
        if sk is not None and sk > 0.655:
            h.append(f'<p class="weak"><b>넘김 비율 {esc(fmt_sig("skip_rate", sk, std))}</b> — {esc(SKIP_REF)}보다 높습니다{esc(skip_note(data))}. 첫 화면부터 고치세요.</p>')
        h.append('<p class="mute">근거 A = 인스타그램 공식 발표, B = 큰 규모 데이터 연구, C = 현장 경험·의견'
                 + (', A 어림 = 공식 신호를 공개 화면 숫자로 비슷하게 잰 값' if any(k in sig for k in PUB) else '') + '</p>')
        h.append('<div class="tablewrap"><table><tr><th>숫자</th><th style="text-align:right">지금 (가운데 값)</th><th>가장 좋았던 릴스</th></tr>')
        for k in std["signals_order"]:
            spec = std["signals"][k]
            if spec["src"] == "공개 화면" or k not in sig:
                continue
            x = sig[k]
            best = ""
            if x.get("best"):
                best = f'<a href="https://www.instagram.com/reel/{esc(x["best"][0])}/" target="_blank" rel="noopener">{esc(fmt_sig(k, x["best"][1], std))}</a>'
            if x["value"] is not None:
                now = f'<td class="num">{esc(fmt_sig(k, x["value"], std))}<span class="mute">{esc(seen_note(x))}</span></td>'
            else:
                now = f'<td><span class="mute">{esc(x.get("why", "모름"))}</span></td>'
            h.append(f'<tr{" class=first" if k == "bookings" else " class=weakrow" if wk and k == wk[0] else ""}><td>{esc(spec["name"])}<span class="tag t{esc(spec["grade"][0]) if spec["grade"][0] in "ABC" else "C"}">{"근거 " if spec["grade"][0] in "ABC" else ""}{esc(spec["grade"])}</span>'
                     f'<br><span class="mute">{esc(spec["why"])}</span></td>{now}<td>{best}</td></tr>')
        h.append('</table></div>')
        acc = (data.get("insight") or {}).get("account") or {}
        steps = [("조회한 사람", acc.get("reach")), ("프로필 방문", acc.get("profile_visits")), ("링크 누름", acc.get("link_taps")), ("예약·문의", vals.get("bookings"))]
        if sum(1 for _, v in steps if v is not None) >= 2:
            h.append('<p class="funnel">' + ' → '.join(f'{esc(n)} <b>{"모름" if v is None else f"{rn(v):,}"}</b>' for n, v in steps) + '</p>')
        per = (data.get("insight") or {}).get("period") or {}
        where = (f'인사이트 기간 {esc(per.get("from"))} ~ {esc(per.get("to"))}. ' if per.get("from") else "") + \
            ('공개 릴스 화면 숫자는 최근 릴스(고정 제외) 기준. ' if any(k in sig for k in PUB) else "")
        h.append(f'<p class="mute">{where}올린 지 7일이 안 된 릴스는 숫자가 아직 자라는 중이라 뺐습니다. {esc(std["signals_why"])}</p>')
    if not any((sig.get(k) or {}).get("value") is not None for k in ("watch_ratio", "shares_per_reach", "likes_per_reach")):
        h.append('<div class="card flag"><h3>인사이트를 받으면 시청 시간까지 채워집니다</h3>'
                 '<p class="why">인스타가 추천을 정할 때 보는 시청 시간과 도달한 사람 대비 공유·좋아요 비율은 가게 주인 휴대폰의 인사이트에만 나옵니다. '
                 + esc(CARD_TEXT[insight_kind(data.get("insight"))]) + (' 위 표의 공개 화면 숫자는 조회수로 나눈 어림값입니다.' if any(k in sig for k in PUB) else '') + '</p><div class="how"><b>이렇게 해 보세요</b> · 인스타 앱 프로필 화면의 인사이트에서 '
                 '위쪽 기간을 최근 30일로 두고 개요 화면을, 릴스 5편 이상은 릴스 아래 「인사이트 보기」 화면을 캡처해 보내 주세요. 같은 기간의 예약·문의 수도 함께 적어 주세요.</div></div>')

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
                 + f'</h3><p class="why">{esc(s["why"])}</p><div class="how"><b>이렇게 해 보세요</b> · {esc(s["how"])}</div>'
                 + (f'<div class="tgt">올릴 숫자 · {esc(tgt_line(s.get("target"), vals, std))}</div>' if s.get("target") else "") + '</div>')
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
                     f'<div class="cp">{esc(it["caption"])}</div><div class="w">{esc(it["why"])}</div>'
                     + (f'<div class="tg">올릴 숫자: {esc(std["signals"].get(it.get("target"), {}).get("name", ""))}</div>' if it.get("target") else "") + '</div>')
        h.append('</div></div>')

    if verdict.get("keep_formats"):
        h.append('<h2><span class="n">7</span>계속 다시 찍을 형식 3개 <span class="mute">4주가 지나도 이어 갈 것</span></h2><div class="cards">')
        for f in verdict["keep_formats"]:
            h.append(f'<div class="card"><h3>{esc(f["name"])}</h3><p class="why">{esc(f["why"])}</p>'
                     + (f'<div class="tgt">올릴 숫자 · {esc(tgt_line(f.get("target"), vals, std))}</div>' if f.get("target") else "") + '</div>')
        h.append('</div>')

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
    kind = insight_kind(data.get("insight"))
    src = KIND_TEXT[kind] + (f"받은 자료: {(data.get('insight') or {}).get('source', '')}. " if data.get("insight") else "")
    h.append(f'<p class="foot">{esc(src)}'
             f'릴스 {len(data["reels"])}편, 직접 본 게시물 {len(verdict.get("sample_checked", []))}개. 기준: 채점표 {esc(std["version"])}.</p>')
    h.append('</main></body></html>')
    n = iter(range(1, 100))
    return re.sub(r'<span class="n">\d+</span>', lambda _: f'<span class="n">{next(n)}</span>', "".join(h))


def render_md(data, verdict, res, std, sig=None, cmp=None):
    m = data["metrics"]
    sig = sig or {}
    vals = signal_values(data, sig)
    L = [f"# @{data['id']} 인스타 계정 진단 ({data['today']})", "",
         f"**{res['total']}점 · {res['band']['letter']}등급 {res['band']['name']}** (믿을 수 있는 정도 {res['confidence']}, 100점 중 {res['checked_share']*100:.0f}점어치 확인)", "",
         f"대략 {res['range'][0]}~{res['range'][1]}점{' · ' + res['border'] if res['border'] else ''} (같은 계정을 다시 매기면 이만큼 흔들릴 수 있습니다)"
         + (f" {res['follower_note']}" if res.get("follower_note") else ""), "", verdict["summary"], "",
         ]
    if cmp:
        L += ["## 지난 진단과 비교", ""] + compare_md(cmp) + [""]
    L += ["## 한눈에 보기", "", "| 분야 | 점수 |", "|---|---:|"]
    for c in res["categories"]:
        sc = "확인 못 함" if c["scaled"] is None else f"{c['scaled']:.0f}/{c['max']}"
        L.append(f"| {c['name']} | {sc} |")
    st = std["status_check"]
    L += ["", "## 먼저 확인할 것", "", f"- **{st['title']}** (근거 {st['grade']}) — {st['why']} 이렇게: {st['how']}"]
    L += [f"- **{f['name']}** — {f['detail']} {f['say']}" for f in res["flags"]]
    L += ["", "## 인스타가 실제로 보는 신호", ""]
    if sig:
        L += ["| 숫자 | 지금 (가운데 값) | 가장 좋았던 릴스 |", "|---|---:|---|"]
        for k in std["signals_order"]:
            if std["signals"][k]["src"] == "공개 화면" or k not in sig:
                continue
            x = sig[k]
            best = f"{fmt_sig(k, x['best'][1], std)} ({x['best'][0]})" if x.get("best") else ""
            L.append(f"| {std['signals'][k]['name']} | {fmt_sig(k, x['value'], std) + seen_note(x) if x['value'] is not None else x.get('why', '모름')} | {best} |")
        wk = weakest_signal(sig)
        if wk:
            x = sig[wk[0]]
            times = "0에서 차이" if wk[1] == float("inf") else f"{wk[1]:.1f}배"
            L += ["", f"**가장 크게 벌어진 숫자: {std['signals'][wk[0]]['name']}** — 지금 {fmt_sig(wk[0], x['value'], std)}{seen_note(x)}, 가장 좋았던 내 릴스는 {fmt_sig(wk[0], x['best'][1], std)} ({times})."]
        sk = (sig.get("skip_rate") or {}).get("value")
        if sk is not None and sk > 0.655:
            L += ["", f"**넘김 비율 {fmt_sig('skip_rate', sk, std)}** — {SKIP_REF}보다 높습니다{skip_note(data)}. 첫 화면부터 고치세요."]
        acc = (data.get("insight") or {}).get("account") or {}
        steps = [("조회한 사람", acc.get("reach")), ("프로필 방문", acc.get("profile_visits")), ("링크 누름", acc.get("link_taps")), ("예약·문의", vals.get("bookings"))]
        if sum(1 for _, v in steps if v is not None) >= 2:
            L += ["", " → ".join(f"{n} {'모름' if v is None else f'{rn(v):,}'}" for n, v in steps)]
        per = (data.get("insight") or {}).get("period") or {}
        where = (f"인사이트 기간 {per.get('from')} ~ {per.get('to')}. " if per.get("from") else "") + \
            ("공개 릴스 화면 숫자는 최근 릴스(고정 제외) 기준. " if any(k in sig for k in PUB) else "")
        L += ["", f"{where}올린 지 7일이 안 된 릴스는 뺐습니다. {std['signals_why']}"]
    if not any((sig.get(k) or {}).get("value") is not None for k in ("watch_ratio", "shares_per_reach", "likes_per_reach")):
        L += ["", "- " + CARD_TEXT[insight_kind(data.get("insight"))] + " 인스타 앱 프로필 화면의 인사이트(최근 30일) 개요와 릴스 5편 이상의 「인사이트 보기」 화면, 같은 기간 예약·문의 수를 받으면 시청 시간까지 채워집니다."]
    L += ["", "## 잘하고 있는 점", ""] + [f"- **{s['title']}** — {s.get('detail','')}" for s in verdict["strengths"]]
    L += ["", "## 먼저 보완할 점", ""]
    for i, s in enumerate(verdict["improvements"], 1):
        L += [f"{i}. **{s['title']}** (근거 {s['grade']}) — {s['why']}", f"   - 이렇게: {s['how']}"]
        if s.get("target"):
            L.append(f"   - 올릴 숫자: {tgt_line(s['target'], vals, std)}")
    L += ["", "## 4주 콘텐츠 계획", ""]
    for w in verdict["plan"]:
        L.append(f"### {w['week']}주차 {w.get('theme','')}")
        for it in w["items"]:
            L.append(f"- {it['day']} · {it['format']}{' (새 시험)' if it.get('new_test') else ''} — **{it['title']}** / 첫 화면: “{it['hook']}” / 설명글: {it['caption']} / 왜: {it['why']}"
                     + (f" / 올릴 숫자: {std['signals'].get(it.get('target'), {}).get('name', '')}" if it.get("target") else ""))
        L.append("")
    if verdict.get("keep_formats"):
        L += ["## 계속 다시 찍을 형식 3개", ""] + [f"- **{f['name']}** — {f['why']}" + (f" (올릴 숫자: {tgt_line(f.get('target'), vals, std)})" if f.get("target") else "") for f in verdict["keep_formats"]] + [""]
    L += ["## 꼭 지킬 것", ""] + [f"- {r}" for r in std["always_rules"]]
    miss = [f"{x['id']} {x['name']}: {x['why']}" if isinstance(x, dict) else str(x) for x in res.get("missing", [])]
    unv = list(verdict.get("unverified", [])) + [f"재지 못한 항목 — {x}" for x in miss] + [f"낮은 확신 — {x}" for x in res.get("low_notes", [])]
    if unv:
        L += ["", "## 확인하지 못한 것", ""] + [f"- {x}" for x in unv]
    L += ["", KIND_TEXT[insight_kind(data.get("insight"))].strip(), "", f"점수는 남과 순위를 매기기보다 4주 뒤 같은 기준으로 다시 진단해 비교하는 데 쓰세요. 기준: 채점표 {std['version']}."]
    return "\n".join(L)


def insight_kind(ins):
    """가게에서 받은 자료가 무엇인지 한 곳에서 정함: "insight"(인사이트 숫자가 하나라도 있음) / "bookings"(예약·문의 수만) / None."""
    if not ins:
        return None
    if any(_num(r.get(k)) for r in (ins.get("reels") or []) for k in REEL_NUM - {"length_s"}) or \
            any(_num(v) for k, v in (ins.get("account") or {}).items() if k in INSIGHT_NUM):
        return "insight"
    if any(_num((ins.get("business") or {}).get(k)) for k in ("bookings", "inquiries")):
        return "bookings"
    return None


KIND_TEXT = {"insight": "공개 화면(로그인한 화면에서 읽기만 함)과 가게가 보내 준 인사이트 캡처로 만든 진단입니다. ",
             "bookings": "공개 화면(로그인한 화면에서 읽기만 함)과 가게가 알려 준 예약·문의 수로 만든 진단입니다(인사이트 캡처는 받지 못함). ",
             None: "공개된 화면만 읽어 만든 진단입니다(로그인한 화면에서 읽기만 함, 인사이트·예약 수는 받지 못함). "}
CARD_TEXT = {"bookings": "이번 진단은 공개 화면과 가게가 알려 준 예약·문의 수로 했습니다.", None: "이번 진단은 공개 화면만으로 했습니다.",
             "insight": "이번 인사이트 캡처에는 시청 시간·공유·좋아요 숫자가 3편 이상 없었습니다."}


def load_insight(d, data, std):
    """인사이트.json 읽기·점검·신호 계산 (신호·완성 명령이 같이 씀). → (ins, 문제 목록, 신호)"""
    ins, iprobs = None, []
    pub = public_signals(data, std)
    if (d / "인사이트.json").exists():
        ins = json.loads((d / "인사이트.json").read_text())
        iprobs = check_insight(ins)
        try:
            gap = abs((date.fromisoformat(data["today"]) - date.fromisoformat(ins["period"]["to"])).days)
            if gap > 14:
                iprobs.append(f"인사이트 기간 끝({ins['period']['to']})이 진단 날({data['today']})과 {gap}일 떨어짐 (14일 안이어야 같은 때의 숫자)")
        except (KeyError, TypeError, ValueError):
            pass
    sig = {}
    if ins and not iprobs:
        data["insight"] = ins
        F = (ins.get("account") or {}).get("followers_total")
        if _num(F) and F > 0:  # 인사이트의 정확한 팔로워 수를 씀 (화면의 '1만' 같은 줄인 표시 대신)
            m = data["metrics"]
            m["followers"] = int(F)
            m["median_ratio"] = m["median_views"] / F if m.get("median_views") is not None else None
            data["followers_exact"] = True
        sig = insight_signals(ins, date.fromisoformat(ins["period"]["to"]), std)  # 7일은 캡처한 기간 끝 날 기준
        if insight_kind(ins) != "insight":  # 예약 수만 받았으면 빈 인사이트 줄은 보이지 않음
            sig = {k: v for k, v in sig.items() if std["signals"].get(k, {}).get("src") != "인사이트"}
    return ins, iprobs, {**pub, **sig}


def cmd_signals(uid):
    """판정.json을 쓰기 전에 신호표·가장 크게 벌어진 숫자를 봄 (판정의 올릴 숫자를 고르는 데 씀)."""
    d = ROOT / f"진단_{uid}"
    data = json.loads((d / "데이터.json").read_text())
    std = json.loads((ROOT / "기준.json").read_text())
    ins, iprobs, sig = load_insight(d, data, std)
    if iprobs:
        print("인사이트.json을 고쳐 주세요:")
        for p in iprobs:
            print(" -", p)
        sys.exit(2)
    if not sig:
        sys.exit("인사이트.json도 반응.json도 없습니다. 5_반응.js로 릴스 반응 숫자를 읽거나 인사이트를 받아 주세요(올릴 숫자는 공개 화면 숫자 중에서 고름).")
    print(f"{'인사이트' if insight_kind(ins) == 'insight' else '받은 자료'} 기간 {ins['period']['from']} ~ {ins['period']['to']}" if ins else "인사이트 없음 — 공개 릴스 화면 숫자로 봄 (시청 시간은 인사이트가 있어야 잼)")
    for k in std["signals_order"]:
        if k not in sig:
            continue
        x, sd = sig[k], std["signals"][k]
        best = f" | 가장 좋았던 릴스 {fmt_sig(k, x['best'][1], std)}" if x.get("best") else ""
        print(f"  {k} ({sd['name']}): {fmt_sig(k, x.get('value'), std)}{best}" + (f"  — {x['why']}" if x.get("value") is None and x.get("why") else ""))
    wk = weakest_signal(sig)
    print("가장 크게 벌어진 숫자:", f"{wk[0]} ({std['signals'][wk[0]]['name']})" if wk else "없음")
    sk = (sig.get("skip_rate") or {}).get("value")
    if sk is not None and sk > 0.655:
        print(f"넘김 비율 {fmt_sig('skip_rate', sk, std)} — {SKIP_REF}보다 높음")


def cmd_finish(uid):
    d = ROOT / f"진단_{uid}"
    data = json.loads((d / "데이터.json").read_text())
    verdict = json.loads((d / "판정.json").read_text())
    std = json.loads((ROOT / "기준.json").read_text())
    ins, iprobs, sig = load_insight(d, data, std)
    res = score(data, verdict, std)
    probs = res["problems"] + check_verdict(verdict, data, std) + iprobs
    if probs:
        vp = [p for p in probs if p not in iprobs]
        for head, group in (("판정.json을 고쳐 주세요:", vp), ("인사이트.json을 고쳐 주세요:", iprobs)):
            if group:
                print(head)
                for p in group:
                    print(" -", p)
        sys.exit(2)
    res["signals"] = sig
    save_snapshot(d, data, verdict, res, sig, ins, std)
    cmp = compare(load_history(d), std)
    (d / "결과.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    (d / "보고서.html").write_text(render(data, verdict, res, std, sig, cmp))
    (d / "보고서.md").write_text(render_md(data, verdict, res, std, sig, cmp))
    print(f"완성: {res['total']}점 · {res['band']['name']} · 믿을 수 있는 정도 {res['confidence']}")
    for c in res["categories"]:
        print(f"  {c['name']}: {c['scaled']}/{c['max']}")
    print("가게 자료:", {"insight": "인사이트 씀", "bookings": "예약·문의 수만 씀", None: "없음 (공개 화면만)"}[insight_kind(ins) if not iprobs else None], "| 공개 반응 숫자:", "씀" if any(k in sig for k in PUB) else "없음", "| 지난 진단과 비교:", "보고서 맨 위에 넣음" if cmp else "기록이 하나뿐이라 아직 없음")
    print("보고서:", d / "보고서.html")


def cmd_compare(uid):
    d = ROOT / f"진단_{uid}"
    std = json.loads((ROOT / "기준.json").read_text())
    cmp = compare(load_history(d), std)
    if not cmp:
        sys.exit("비교하려면 '완성'을 다른 날 두 번 이상 해서 기록/에 진단이 둘 이상 있어야 합니다.")
    md = "\n".join([f"# @{uid} 전후 비교", ""] + compare_md(cmp))
    (d / "비교.md").write_text(md)
    print(md)


if __name__ == "__main__":
    cmds = {"정리": cmd_tidy, "신호": cmd_signals, "완성": cmd_finish, "비교": cmd_compare}
    if len(sys.argv) != 3 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    uid = sys.argv[2].strip("@/").split("/")[-1].split("?")[0]
    cmds[sys.argv[1]](uid)

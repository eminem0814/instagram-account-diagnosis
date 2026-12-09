# 인스타 계정 진단 (instagram-account-diagnosis)

동네 가게(미용실 등) 인스타그램 계정의 주소만 주면, 공개 화면을 **읽기만 해서** 아래 내용이 담긴 쉬운 한국어 보고서(HTML·MD)를 만드는 Claude Code 스킬입니다.

- 100점 기준 점수와 등급
- 잘하는 점
- 먼저 보완할 점
- 4주 콘텐츠 계획

## 쓰는 법

Claude Code에 "이 계정 진단해 줘"라는 말과 함께 인스타 주소(또는 @아이디)를 주면 됩니다.

## 설치

1. 이 저장소를 `~/Projects/instagram-account-diagnosis`에 내려받습니다.
   ```bash
   git clone https://github.com/eminem0814/instagram-account-diagnosis.git ~/Projects/instagram-account-diagnosis
   ```
2. 스킬 설명서를 Claude Code 스킬 폴더에 복사합니다.
   ```bash
   mkdir -p ~/.claude/skills/instagram-account-diagnosis && cp ~/Projects/instagram-account-diagnosis/SKILL.md ~/.claude/skills/instagram-account-diagnosis/
   ```
3. Claude Code에서 새 대화를 열면 스킬이 잡힙니다.

다른 위치에 내려받았다면 `SKILL.md`의 `D=` 줄만 그 위치로 바꾸세요.

## 필요한 것

- Python 3. 표준 라이브러리만 씁니다.
- Claude in Chrome. 인스타에 로그인된 크롬에서 공개 화면을 읽습니다.

## 폴더

| 위치 | 내용 |
|---|---|
| `SKILL.md` | 스킬 순서와 꼭 지킬 것 |
| `tool/진단.py` | 정리(원자료 → 숫자), 완성(판정 → 점수·보고서) |
| `tool/기준.json` | 점수 규칙의 정본 |
| `tool/채점표.md` | 사람이 읽는 판 |
| `tool/수집/*.js` | 크롬에서 돌리는 읽기 전용 수집 스크립트 |
| `tool/점검/점검지침.md` | 다른 AI 점검용 고정 지침 |
| `docs/점수 기준 보고서.md` | 점수표의 근거가 된 조사 보고서 |

## 지키는 것

- 좋아요·팔로우·댓글·DM 등 계정을 바꾸는 버튼은 누르지 않습니다. 프로필의 '더 보기' 펼치기만 예외입니다.
- 숫자는 읽은 그대로만 씁니다. 못 읽은 것은 '측정 불가'로 두고 점수에서 뺍니다.
- 동의·광고 표시·음원·원본성·정지 회피 안내는 보고서에 자동으로 들어갑니다.

"""고객사용 사이트 ← 내부(직원용) 사이트 자동 동기화.

내부 사이트 저장소(jongkukwon-ai/halla-yn-construction-status)의 화면 파일을 그대로 복사하고,
고객사용으로 바꾸기로 한 부분만 고친다(화면 디자인은 내부 사이트 그대로):
  - 착공현황의 데이터 품질 결과(data/quality.js — 검증 상태 표시)는 가져오고, 내부 전용 「데이터 품질 관리」 링크·화면은 빼기
  - 첫 화면 제목·탭 제목을 「건설 정보 조회 시스템 (고객사용)」으로 교체, 제목 아래에 「고객사 : 업체명」 자리 추가
  - 날씨(첫 화면 지도·「날씨 조회」 화면)는 복사하지 않고 내부 사이트의 최신 자료를 바로 읽음 → 내부와 항상 같은 값
  - 각 정보 화면 왼쪽 위 「← 영남지사」 버튼을 「🏠 돌아가기」로 교체
  - 건설 동향 리포트(report/: 화면·호수 목록·각 호 본문/그림/워드 파일)도 그대로 가져옴(도구 report/tools/ 는 제외)
  - 통계 화면: 「영남권 조회」·「영남권 누적 조회」 카드 삭제, 「전국 조회」→「월간 지역별 조회 [전국 조회 가능]」,
    「전국 누적 조회」→「18개월 누적 면적 [전국 조회 가능]」
  - 모든 화면(<head> 끝)에 로그인 잠금 스크립트(auth/customers.js, auth/auth.js) 연결 — 주소 뒤에 ?v=내용지문을 붙여
    스크립트를 고치면 방문자 브라우저가 옛 파일을 쓰지 않게 한다(login.html 도 같이 갱신)
    (login.html·auth/ 는 고객사용 저장소에만 있고 이 스크립트가 건드리지 않는다)

모양·문구를 바꾸는 자리를 못 찾으면 그 항목만 건너뛰고 「경고」를 남긴다(뉴스 등 나머지는 계속 갱신 —
워크플로가 반영을 마친 뒤 실패로 표시해 메일로 알림). 로그인 잠금을 넣을 수 없으면 아무것도 반영하지 않고 멈춘다.

  python .github/scripts/sync_from_internal.py <내부 저장소를 받은 폴더>

표준 라이브러리만 사용. 바뀐 파일 수를 출력한다.
"""
import hashlib
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # 고객사용 저장소 맨 위
INTERNAL_SITE = 'https://jongkukwon-ai.github.io/halla-yn-construction-status/'   # 날씨 자료를 바로 읽는 곳
WARNINGS = []                                       # 건너뛴 항목(끝에 알림)
# 고객 사이트에 가져올 화면 파일(도구·문서·자동화 설정은 가져오지 않음)
FILES = ['index.html', 'manifest.json', 'sw.js', 'news-data.js',
         'news/index.html', 'construction/index.html', 'construction/soc.html', 'construction/trend.html',
         'report/index.html', 'report/issues.js', 'weather/index.html']
OPTIONAL = ['data/quality.js']                     # 데이터 품질 결과(착공현황 검증 표시) — 내부에 없으면 건너뜀
DIRS = ['assets', 'report/issues']                   # 폴더째 복사(내부에서 지운 파일은 여기서도 지움)
CUSTOMER_TITLE = '건설 정보 조회 시스템 (고객사용)'   # 첫 화면 제목·브라우저 탭 제목
TREND_MONTHLY = '월간 지역별 조회 [전국 조회 가능]'    # 통계 화면: 옛 「전국 조회」 카드 이름
TREND_CUMUL = '18개월 누적 면적 [전국 조회 가능]'      # 통계 화면: 옛 「전국 누적 조회」 카드 이름
BACK_PAGES = ['construction/index.html', 'construction/trend.html', 'news/index.html', 'report/index.html',
              'weather/index.html']                # 「← 영남지사」 버튼이 있는 화면
# 고객사용에만 있는 모양: 제목 아래 「고객사 : 업체명」(업체명·시작 위치는 auth/auth.js가 채움),
# 오른쪽 아래 「업체명·로그아웃」 칸이 사업자 정보 글을 가리지 않게 아래 여백. 나머지는 내부 사이트 디자인 그대로.
CUSTOMER_CSS = '''<style id="customer-hero">
    .hero-greeting{margin-top:clamp(8px,1.4vh,14px);font-size:clamp(16px,1.3vw,20px);line-height:1.4;
      color:var(--text2);word-break:keep-all}
    .hero-greeting[hidden]{display:none}
    .hero-greeting strong{margin-left:.4em;font-weight:700;font-size:calc(1em + 1.3px);color:var(--accent)}
    .page-wrap>.biz-info{padding-bottom:calc(72px + env(safe-area-inset-bottom))!important}
  </style>
'''


def auth_version(name):
    """auth/ 안 스크립트의 내용 지문(앞 8자리). 주소 뒤에 ?v=지문 으로 붙여, 스크립트를 고치면 브라우저가 옛 파일(GitHub Pages는 10분간 캐시)을 쓰지 않고 바로 새로 받게 한다."""
    data = (ROOT / 'auth' / name).read_bytes().replace(b'\r\n', b'\n')     # 줄바꿈 차이로 지문이 흔들리지 않게
    return hashlib.sha1(data).hexdigest()[:8]


def stamp_login():
    """login.html(동기화 대상이 아닌 고객사용 전용 파일)의 auth 스크립트 주소에도 같은 지문을 붙인다. 바뀌었으면 True"""
    f = ROOT / 'login.html'
    old = f.read_text(encoding='utf-8')
    new = re.sub(r'(src="\./auth/(auth|customers)\.js)(\?v=[0-9a-f]+)?"',
                 lambda m: f'{m.group(1)}?v={auth_version(m.group(2) + ".js")}"', old)
    if new != old:
        f.write_text(new, encoding='utf-8', newline='')
        return True
    return False


def remove_card(text, title):
    """trend.html 의 조회 카드(<div class="card">…</div>) 중 제목이 title 인 것을 통째로 뺀다."""
    h = f'<h2 style="margin-bottom:2px">{title}</h2>'
    i = text.find(h)
    start = text.rfind('\n  <div class="card">', 0, i) if i >= 0 else -1
    end = text.find('\n  </div>\n', i) if i >= 0 else -1
    if i < 0 or start < 0 or end < 0:
        sys.exit(f'통계 화면에서 「{title}」 카드를 찾지 못했습니다 — 내부 사이트 구조가 바뀌었는지 확인하세요.')
    return text[:start] + text[end + len('\n  </div>\n'):]


def customize_trend(text):
    """영남권 착공·인허가 통계 화면: 영남권 조회·누적 조회 카드를 빼고 전국 카드 이름을 바꾼다."""
    # 내부 사이트가 이미 같은 모양으로 고쳐져 있으면(영남권 카드 없음·이름 변경 끝) 그 단계는 건너뛴다.
    for title in ('영남권 조회', '영남권 누적 조회'):
        if f'<h2 style="margin-bottom:2px">{title}</h2>' in text:
            text = remove_card(text, title)
    # 카드를 뺐으니 화면 쪽 초기화 목록에서도 뺀다(남겨 두면 없는 칸을 찾다가 오류)
    for line in ("  queryCard(q, ids('yq', { chart: 'yqChart', chartCap: 'yqChartCap' })),\n",
                 "  cumCard(cq, ids('yc', { chart: 'ycChart', chartCap: 'ycChartCap' })),\n"):
        text = text.replace(line, '', 1)
    if ('id="yqChart"' in text) != ("ids('yq'" in text) or ('id="ycChart"' in text) != ("ids('yc'" in text):
        sys.exit('통계 화면의 영남권 카드와 초기화 목록이 서로 맞지 않습니다 — 내부 사이트 구조가 바뀌었는지 확인하세요.')
    for old, new in (('전국 조회', TREND_MONTHLY), ('전국 누적 조회', TREND_CUMUL)):
        h_old, h_new = (f'<h2 style="margin-bottom:2px">{t}</h2>' for t in (old, new))
        if h_old in text:
            text = text.replace(h_old, h_new, 1)
        elif h_new not in text:
            sys.exit(f'통계 화면에서 「{old}」 카드를 찾지 못했습니다 — 내부 사이트 구조가 바뀌었는지 확인하세요.')
    # 안내 문구의 카드 이름도 맞춘다(문구가 바뀌어 못 찾으면 건너뜀 — 동기화를 막을 일은 아니다)
    for old, new in (('「영남권 조회」·「전국 조회」의 시·군·구 값:', '「월간 지역별 조회」의 시·군·구 값:'),
                     ('<br>「전국 조회」: 시도는', '<br>「월간 지역별 조회」·「18개월 누적 면적」: 시도는'),
                     ('<br>「영남권 누적 조회」·「전국 누적 조회」: 각 기준월마다', '<br>「18개월 누적 면적」: 각 기준월마다'),
                     ('시도·시·군·구 기준은 ${s.name} 조회와 같습니다', '시도·시·군·구 기준은 월간 지역별 조회와 같습니다')):
        if old in text:
            text = text.replace(old, new, 1)
    return text


def swap(text, rel, old, new, what):
    """old → new. 못 찾으면 그 항목만 건너뛰고 경고(나머지 갱신은 계속)."""
    if old not in text:
        WARNINGS.append(f'{rel}: {what} 자리를 찾지 못해 건너뜀 — 내부 사이트 구조가 바뀌었는지 확인하세요.')
        return text
    return text.replace(old, new, 1)


def customize(rel, text):
    """고객사용으로 바꾸는 부분"""
    if rel == 'construction/trend.html':
        text = customize_trend(text)
    if rel == 'index.html':
        text = swap(text, rel, '<div class="hero-title">영남지사 정보 조회 시스템</div>',
                    f'<div class="hero-title">{CUSTOMER_TITLE}</div>\n'
                    '      <div class="hero-greeting" id="hero-greeting" hidden></div>', '첫 화면 제목')
        text = swap(text, rel, '<title>영남지사</title>', f'<title>{CUSTOMER_TITLE}</title>', '탭 제목')
        # 날씨 자료는 내부 사이트 것을 바로 읽는다(복사본을 두면 3시간 넘게 늦어질 수 있음)
        text = swap(text, rel, 'src="./weather-data.js?t=', f'src="{INTERNAL_SITE}weather-data.js?t=', '날씨 자료')
        text = swap(text, rel, '</head>', CUSTOMER_CSS + '</head>', '고객사용 모양')
    if rel == 'weather/index.html':                       # 「날씨 조회」 화면의 지역·예보·지난 날씨 자료도 내부 사이트 것
        text, n = re.subn(r'(getJSON\([\'`])\./data/', rf'\g<1>{INTERNAL_SITE}weather/data/', text)
        if not n:
            WARNINGS.append(f'{rel}: 날씨 자료 주소를 찾지 못해 건너뜀 — 내부 사이트 구조가 바뀌었는지 확인하세요.')
    if rel == 'sw.js':                                    # 고객사용엔 없는 파일을 미리 저장하려다 설치가 실패하지 않게
        text = re.sub(r"(,\n\s*'\./weather-data\.js'|\n\s*'\./weather-data\.js',)", '', text)
    if rel == 'construction/index.html':                  # 내부 전용 링크(데이터 품질 관리 화면)는 고객사용에서 뺌
        text = re.sub(r'<a class="internal-only"[^>]*>.*?</a>', '', text, flags=re.S)
    if rel in BACK_PAGES:
        text = swap(text, rel, '>← 영남지사</a>', '>🏠 돌아가기</a>', '「돌아가기」 버튼')
    if rel.endswith('.html'):                              # 모든 화면에 로그인 잠금(auth/) 연결
        up = '../' * rel.count('/')
        tags = (f'<script src="{up}auth/customers.js?v={auth_version("customers.js")}"></script>'
                f'<script src="{up}auth/auth.js?v={auth_version("auth.js")}"></script>\n')
        if '</head>' not in text:
            sys.exit(f'{rel}: </head> 를 찾지 못했습니다 — 로그인 잠금을 넣을 수 없습니다.')
        text = text.replace('</head>', tags + '</head>', 1)
    return text


def main():
    src = Path(sys.argv[1]).resolve()
    if not (src / 'construction' / 'index.html').exists():
        sys.exit(f'{src}: 내부 사이트 저장소가 아닙니다.')
    changed = 0
    for rel in FILES + [o for o in OPTIONAL if (src / o).exists()]:
        a, b = src / rel, ROOT / rel
        new = customize(rel, a.read_text(encoding='utf-8'))
        if not b.exists() or b.read_text(encoding='utf-8') != new:
            b.parent.mkdir(parents=True, exist_ok=True)
            b.write_text(new, encoding='utf-8', newline='')
            changed += 1
            print('  갱신', rel)
    for d in DIRS:
        if not (src / d).is_dir():
            sys.exit(f'{src}: {d} 폴더가 없습니다 — 내부 사이트 구조가 바뀌었는지 확인하세요.')
        for a in (src / d).rglob('*'):
            if a.is_file():
                b = ROOT / a.relative_to(src)
                if not b.exists() or b.read_bytes() != a.read_bytes():
                    b.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(a, b)
                    changed += 1
                    print('  갱신', b.relative_to(ROOT).as_posix())
        for b in (ROOT / d).rglob('*'):                   # 내부에서 지운 파일은 고객 사이트에서도 지움
            if b.is_file() and not (src / b.relative_to(ROOT)).exists():
                b.unlink()
                changed += 1
                print('  삭제', b.relative_to(ROOT).as_posix())
    if stamp_login():
        changed += 1
        print('  갱신 login.html')
    print(f'바뀐 파일 {changed}개')
    for w in WARNINGS:
        print(f'::warning::{w}')
    if WARNINGS and os.environ.get('SYNC_WARNINGS'):      # 워크플로가 반영을 마친 뒤 이 파일이 있으면 실패 처리(메일 알림)
        Path(os.environ['SYNC_WARNINGS']).write_text('\n'.join(WARNINGS) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

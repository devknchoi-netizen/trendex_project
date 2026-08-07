"""
KRX 정보데이터시스템(data.krx.co.kr) ETF 원본 CSV 자동 다운로드.

transform(db/transform.py)이 실제로 쓰는 3개 파일만 받아
data/<날짜>/ 폴더에 저장합니다.
  · basic_<날짜>.csv  ← ETF > 전종목 기본정보   (MDCSTAT04601)
  · sise_<날짜>.csv   ← ETF > 전종목 시세       (MDCSTAT04301)
  · 상품검색.csv       ← ETF > ETF 상세검색      (MDCSTAT05101)

KRX는 다운로드에 '로그인'이 필요합니다(비로그인 시 OTP가 막혀 403).
그래서 '영속 프로필(persistent profile)' 방식을 씁니다:
  · 로그인 1회만 → 세션이 krx/profile 폴더에 저장됨
  · 이후 실행은 저장된 세션으로 자동 다운로드 (메뉴 클릭 없이 다운로드 API 직접 호출)
  · 세션이 만료되면 자동 감지 → 다시 login 안내

다운로드 원리 (브라우저가 하는 것과 동일한 2단계):
  1) POST /comm/fileDn/GenerateOTP/generate.cmd  (bld/조건 → OTP 코드 발급)
  2) POST /comm/fileDn/download_csv/download.cmd  (code=OTP → euc-kr CSV 응답)

사용법 (프로젝트 루트, TrendX 파이썬 환경):
  1) 최초 1회 / 세션 만료 시 로그인:
      (A) 자동 로그인 — 환경변수로 계정 전달(코드/깃엔 저장 안 됨):
            export KRX_ID="아이디"
            export KRX_PW="비밀번호"
            python krx/krx_download.py login
      (B) 수동 로그인 — 환경변수 없이 실행하면 창이 뜨고, 직접 로그인 후 Enter:
            python krx/krx_download.py login
      ※ 캡차/추가인증이 뜨면 자동이 멈추고 (B)처럼 사람이 마무리하도록 대기함

  2) 이후 언제든 (오늘 날짜로 저장):
        python krx/krx_download.py
     특정 날짜로:
        python krx/krx_download.py 20260805
     브라우저 보이게(디버깅):
        python krx/krx_download.py 20260805 --headed
"""
import os
import sys
import pathlib
import datetime
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).parent
PROFILE = HERE / "profile"                 # 로그인 세션(쿠키) — git 제외 대상
DATA_DIR = HERE.parent / "data"            # 여기 아래 <날짜> 폴더로 저장
BASE = "https://data.krx.co.kr"
OTP_URL = BASE + "/comm/fileDn/GenerateOTP/generate.cmd"
DL_URL = BASE + "/comm/fileDn/download_csv/download.cmd"
REFERER = BASE + "/contents/MDC/MDI/mdiLoader/index.cmd"
# 로그인 필요 페이지(비로그인 시 로그인 화면으로 자동 리다이렉트됨)
LOGIN_GATE = BASE + "/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201030104"
FORM_CT = "application/x-www-form-urlencoded; charset=UTF-8"

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0 Safari/537.36")


# ── 다운로드 파라미터 (브라우저에서 캡처. trdDd만 날짜로 치환) ──────────────
def _basic_body(d):   # 전종목 기본정보: 날짜 파라미터 없음(현재 상장목록 스냅샷)
    return ("locale=ko_KR&share=1&csvxls_isNo=false&name=fileDown"
            "&url=dbms/MDC/STAT/standard/MDCSTAT04601")


def _sise_body(d):    # 전종목 시세: 거래일(trdDd) 기준
    return (f"locale=ko_KR&trdDd={d}&share=1&money=1&csvxls_isNo=false"
            "&name=fileDown&url=dbms/MDC/STAT/standard/MDCSTAT04301")


def _search_body(d):  # ETF 상세검색(상품검색): 전체 조건(기본값) + 거래일
    return (
        "locale=ko_KR&idxMktClssId2=&inqCondTpCd1=0&inqCondTpCd3=0&inqCondTpCd4=0"
        "&inqCondTpCd2=0&srchStrNm=&idxAsstClssId1=00&idxMktClssId=00&idxMktClssId3=01"
        "&idxMktClssId1=02&countryBox2=0208&countryBox1=&idxAsstClssId2=00&idxAsstClssId3=00"
        "&taxTpCd=0&idxLvrgInvrsTpCd=TT&asstcomId=00000&gubun=1"
        f"&trdDd={d}&strtDd={d}&endDd={d}"
        "&inqCondTp1_Box1=0&inqCondTp2_Box1=0&inqCondTp3_Box1=0&inqCondTp4_Box1=0"
        "&inqCondTpCd5=0&inqCondTp1_Box2=0&inqCondTp3_Box2=0&inqCondTp4_Box2=0"
        "&inqCondTpCd6=1&sortMethdTpCd=2&inqCondTp2_Box2=0&inqCondTpCd7=0&inqCondTpCd8=0"
        "&inqCondTpCd9=0&money=3&csvxls_isNo=false&name=fileDown"
        "&url=dbms/MDC/STAT/standard/MDCSTAT05101")


FILES = [  # (저장파일명 템플릿, body 생성함수)
    ("basic_{d}.csv", _basic_body),
    ("sise_{d}.csv", _sise_body),
    ("상품검색.csv", _search_body),
]


class SessionExpired(Exception):
    pass


def _context(p, headless):
    return p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE),
        headless=headless,
        accept_downloads=True,
        args=["--disable-blink-features=AutomationControlled"],
        user_agent=UA,
    )


def _fetch_csv(ctx, body):
    """브라우저 세션(쿠키 공유)으로 2단계 다운로드 → euc-kr CSV bytes."""
    hdr = {"Content-Type": FORM_CT, "Referer": REFERER}
    r1 = ctx.request.post(OTP_URL, data=body, headers=hdr)
    otp = r1.text()
    # 정상 OTP는 200자 내외의 토큰. 짧거나 LOGOUT이면 세션 만료.
    if len(otp) < 20 or "LOGOUT" in otp:
        raise SessionExpired()
    r2 = ctx.request.post(DL_URL, data={"code": otp}, headers=hdr)
    data = r2.body()
    # HTML(에러페이지)이 내려오면 실패로 간주
    if data[:15].lstrip().lower().startswith(b"<html") or b"<title>\xec\x97\x90\xeb\x9f\xac" in data[:400]:
        raise SessionExpired()
    return data


def do_download(date, headless=True):
    """저장된 세션으로 3개 CSV를 data/<날짜>/ 에 저장."""
    if not PROFILE.exists():
        print(" 먼저 로그인이 필요합니다:  python krx/krx_download.py login")
        return
    out_dir = DATA_DIR / date
    out_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        ctx = _context(p, headless=headless)
        try:
            for tmpl, body_fn in FILES:
                fname = tmpl.format(d=date)
                data = _fetch_csv(ctx, body_fn(date))
                (out_dir / fname).write_bytes(data)
                print(f"   · 저장: {out_dir.name}/{fname}  ({len(data):,} bytes)")
            print(f"\n 다운로드 완료 → {out_dir}")
            print(" 이제 적재:  docker compose up -d   (loader가 새 날짜만 자동 적재)")
        except SessionExpired:
            print(" 세션이 만료됐습니다. 다시 로그인하세요:")
            print("   python krx/krx_download.py login")
        finally:
            ctx.close()


def do_login():
    """로그인 → 세션을 profile 폴더에 저장.
       · KRX_ID / KRX_PW 환경변수가 있으면 자동 로그인
       · 없거나 자동 로그인이 막히면(추가인증 등) 사람이 직접 로그인 후 Enter
       (아이디/비번은 환경변수로만 받으며 코드/깃엔 저장되지 않습니다)
    """
    krx_id = os.environ.get("KRX_ID")
    krx_pw = os.environ.get("KRX_PW")

    with sync_playwright() as p:
        ctx = _context(p, headless=False)   # 로그인은 항상 창을 띄움(추가인증 대비)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        # 로그인 필요 페이지로 가면 자동으로 로그인 화면(iframe)으로 리다이렉트됨
        page.goto(LOGIN_GATE)

        auto_ok = False
        if krx_id and krx_pw:
            try:
                frame = page.frame_locator("iframe")           # 로그인 폼은 iframe 안
                frame.locator("#mbrId").fill(krx_id, timeout=10000)
                frame.locator("input[name=pw]").fill(krx_pw)
                frame.locator("a.jsLoginBtn").click()
                # 로그인 성공 = 게이트 페이지(mdiLoader)로 복귀
                page.wait_for_url("**/mdiLoader/**", timeout=15000)
                auto_ok = True
                print(" 자동 로그인 성공 → 세션 저장(krx/profile)")
            except Exception as e:
                print(f" 자동 로그인 미완료({type(e).__name__}). 캡차/추가인증일 수 있어요.")
        else:
            print(" (KRX_ID/KRX_PW 환경변수가 없어 수동 로그인으로 진행합니다)")

        if not auto_ok:
            # 자동이 안 되면 사람이 창에서 직접 마무리
            print("\n" + "=" * 60)
            print(" 브라우저 창에서 로그인을 완료한 뒤,")
            print(" 이 터미널로 돌아와 Enter 를 누르세요.")
            print("=" * 60)
            input(" 로그인 완료 후 Enter > ")

        print(" 세션 저장 완료(krx/profile). 이제:  python krx/krx_download.py")
        ctx.close()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    headless = "--headed" not in args
    args = [a for a in args if a != "--headed"]

    if args and args[0] == "login":
        do_login()
    else:
        # 날짜 인자 없으면 오늘(KST 아님 — 로컬시간 기준). 형식 YYYYMMDD
        date = args[0] if args else datetime.date.today().strftime("%Y%m%d")
        do_download(date, headless=headless)

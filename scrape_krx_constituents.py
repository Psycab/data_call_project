import pandas as pd
import time
import datetime
import argparse

# Selenium 기본 import (항상 필요)
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains

# undetected-chromedriver 사용 (자동화 탐지 우회)
try:
    import undetected_chromedriver as uc
    UNDETECTED_AVAILABLE = True
except ImportError:
    UNDETECTED_AVAILABLE = False
    print("경고: undetected-chromedriver가 설치되지 않았습니다. 자동화 탐지 우회를 위해 설치하세요: pip install undetected-chromedriver")

# PyAutoGUI 추가 (실제 마우스 제어용)
try:
    import pyautogui
    PYAUTOGUI_AVAILABLE = True
except ImportError:
    PYAUTOGUI_AVAILABLE = False
    print("경고: pyautogui가 설치되지 않았습니다. 실제 마우스 제어를 위해 설치하세요: pip install pyautogui")

# 출력 제어 플래그 (불필요한 로그 억제)
VERBOSE = False

# 디버그: 그리드 스냅샷 출력 (헤더/행수/페이지네이션 단서)
def debug_grid_snapshot(tag: str):
    try:
        info = driver.execute_script(
            """
            var wrap = document.querySelector('.CI-GRID-MAIN-WRAPPER');
            var tb = wrap ? wrap.querySelector('tbody') : null;
            var thead = wrap ? wrap.querySelector('thead') : null;
            var headers = [];
            if (thead) {
                var ths = thead.querySelectorAll('th');
                for (var i=0;i<ths.length;i++){ headers.push((ths[i].innerText||'').trim()); }
            }
            var rows = tb ? tb.querySelectorAll('tr').length : 0;

            var btns = Array.from(document.querySelectorAll('a,button,[role="button"]')).map(function(b){
              var t=(b.textContent||'').trim(); return t;
            }).filter(function(t){ return /^\d+$/.test(t) || /다음|Next/i.test(t); });

            var attrs = {};
            if (wrap) {
              for (var i=0;i<wrap.attributes.length;i++){
                var a=wrap.attributes[i];
                if (/page|size|row/i.test(a.name) || /page|size|row/i.test(a.value||'')) {
                  attrs[a.name]=a.value;
                }
              }
            }
            return {rows: rows, headers: headers, pagingButtons: btns.slice(0,20), wrapperAttrs: attrs};
            """
        )
        print(f"[GRID {tag}] rows={info.get('rows')}")
        print(f"[GRID {tag}] headers={info.get('headers')}")
        print(f"[GRID {tag}] pagingButtons={info.get('pagingButtons')}")
        print(f"[GRID {tag}] wrapperAttrs={info.get('wrapperAttrs')}")
    except Exception as e:
        print(f"[GRID {tag}] debug failed: {e}")

# Windows multiprocessing 지원을 위한 메인 보호
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", dest="start_date", help="시작일(YYYY-MM-DD)")
    parser.add_argument("--end-date", dest="end_date", help="종료일(YYYY-MM-DD)")
    parser.add_argument("--index", dest="index", choices=["KRX300", "KOSDAQ150", "KOSPI200"], 
                        default="KOSPI200", help="지수명 선택 (KRX300, KOSDAQ150, KOSPI200)")
    args, _ = parser.parse_known_args()

    # 엑셀 파일에서 rebalancing_date 읽기
    df = pd.read_excel('excel_data/expiration_rebalancing_dates_jun_dec.xlsx')

    # 날짜 컬럼을 datetime으로 변환
    df['rebalancing_date'] = pd.to_datetime(df['rebalancing_date'])

    """시작/종료일 입력: 인자 없으면 input()으로 받기"""
    start_input = args.start_date
    end_input = args.end_date
    if not start_input:
        start_input = input("시작일을 입력하세요(YYYY-MM-DD, 기본값 2004-01-02): ").strip() or "2004-01-02"
    if end_input is None:
        end_input = input("종료일을 입력하세요(YYYY-MM-DD, 공백 입력 시 전체): ").strip()
        if end_input == "":
            end_input = None

    # 시작/종료일 파싱
    try:
        start_ts = pd.to_datetime(start_input)
    except Exception:
        raise ValueError(f"시작일 형식이 올바르지 않습니다: {start_input}")
    end_ts = None
    if end_input:
        try:
            end_ts = pd.to_datetime(end_input)
        except Exception:
            raise ValueError(f"종료일 형식이 올바르지 않습니다: {end_input}")

    # 구간 필터링 (종료일이 있으면 사이 구간, 없으면 시작일 이상)
    if end_ts is not None:
        df_filtered = df[(df['rebalancing_date'] >= start_ts) & (df['rebalancing_date'] <= end_ts)].copy()
    else:
        df_filtered = df[df['rebalancing_date'] >= start_ts].copy()

    print(f"전체 데이터: {len(df)}개")
    if end_ts is not None:
        print(f"필터링: {start_ts.date()} ~ {end_ts.date()} → {len(df_filtered)}개")
    else:
        print(f"필터링: {start_ts.date()} 이후 → {len(df_filtered)}개")

    if len(df_filtered) == 0:
        print("처리할 데이터가 없습니다. 프로그램을 종료합니다.")
        exit()

    # 필터링된 데이터 사용
    df = df_filtered

    # 지수명 매핑 설정
    INDEX_MAPPING = {
        "KRX300": {"input_name": "KRX 300", "save_name": "KRX300", "min_stocks": 290, "max_stocks": 300},
        "KOSDAQ150": {"input_name": "코스닥150", "save_name": "KOSDAQ150", "min_stocks": 140, "max_stocks": 150},
        "KOSPI200": {"input_name": "코스피 200", "save_name": "KOSPI200", "min_stocks": 190, "max_stocks": 200}
    }

    # 선택된 지수 정보 가져오기
    selected_index = args.index
    index_input_name = INDEX_MAPPING[selected_index]["input_name"]
    index_save_name = INDEX_MAPPING[selected_index]["save_name"]
    min_stocks = INDEX_MAPPING[selected_index]["min_stocks"]
    max_stocks = INDEX_MAPPING[selected_index]["max_stocks"]

    print(f"선택된 지수: {selected_index} ({index_input_name})")

    # 드라이버 초기화 (undetected-chromedriver 우선 사용)
    if UNDETECTED_AVAILABLE:
        print("자동화 탐지 우회 모드: undetected-chromedriver 사용")
        try:
            options = uc.ChromeOptions()
            # 이미지 비활성화
            prefs = {"profile.managed_default_content_settings.images": 2}
            options.add_experimental_option("prefs", prefs)
            options.add_argument('--blink-settings=imagesEnabled=false')
            
            # 드라이버 초기화 (undetected-chromedriver가 자동으로 탐지 우회 처리)
            # 브라우저가 꺼지지 않도록 안정적인 설정 적용
            print("  드라이버 초기화 중... (시간이 걸릴 수 있습니다)")
            # Windows multiprocessing 문제 방지를 위해 use_subprocess=False 사용
            driver = uc.Chrome(
                options=options, 
                version_main=None, 
                use_subprocess=False,  # multiprocessing 문제 방지
                driver_executable_path=None,  # 자동 감지
                browser_executable_path=None,  # 자동 감지
                keep_alive=True  # 브라우저 유지
            )
            print("  브라우저 창 크기 설정 중...")
            driver.set_window_size(1366, 900)
            time.sleep(1)  # 브라우저 안정화 대기
            
            # 추가 자동화 탐지 우회 스크립트 (이중 보장)
            driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
                'source': '''
                // 모든 자동화 탐지 속성 제거 (이미 정의되어 있을 수 있으므로 확인 후 처리)
                try {
                    const descriptor = Object.getOwnPropertyDescriptor(navigator, 'webdriver');
                    if (!descriptor || descriptor.configurable) {
                        Object.defineProperty(navigator, 'webdriver', {
                            get: () => undefined
                        });
                    }
                } catch(e) {
                    // 이미 정의되어 있거나 재정의 불가능한 경우 무시
                }
                
                // chrome 객체 완전히 구성
                window.chrome = {
                    runtime: {},
                    loadTimes: function() {},
                    csi: function() {},
                    app: {}
                };
                
                // permissions API 우회
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                        Promise.resolve({ state: Notification.permission }) :
                        originalQuery(parameters)
                );
                
                // plugins 배열 완전히 구성
                Object.defineProperty(navigator, 'plugins', {
                    get: () => {
                        const plugins = [];
                        for (let i = 0; i < 5; i++) {
                            plugins.push({
                                name: `Plugin ${i}`,
                                description: `Plugin ${i} Description`,
                                filename: `plugin${i}.dll`
                            });
                        }
                        return plugins;
                    }
                });
                
                // languages 속성
                Object.defineProperty(navigator, 'languages', {
                    get: () => ['ko-KR', 'ko', 'en-US', 'en']
                });
                
                // hardwareConcurrency 속성
                Object.defineProperty(navigator, 'hardwareConcurrency', {
                    get: () => 8
                });
                
                // deviceMemory 속성
                Object.defineProperty(navigator, 'deviceMemory', {
                    get: () => 8
                });
                
                // webdriver 속성 완전 제거
                try {
                    delete navigator.__proto__.webdriver;
                } catch(e) {}
                
                // $cdc_ 변수 제거 (Chrome DevTools Protocol 관련)
                if (window.document) {
                    try {
                        Object.defineProperty(window.document, '$cdc_asdjflasutopfhvcZLmcfl_', {
                            get: () => undefined,
                            set: () => {}
                        });
                    } catch(e) {}
                }
                
                // $chrome_asyncScriptInfo 제거
                try {
                    delete window.$chrome_asyncScriptInfo;
                } catch(e) {}
                
                // __selenium_unwrapped 제거
                try {
                    delete window.__selenium_unwrapped;
                    delete window.__selenium_evaluate;
                    delete window.__webdriver_evaluate;
                    delete window.__webdriver_script_fn;
                    delete window.__webdriver_script_func;
                    delete window.__fxdriver_unwrapped;
                    delete window.__driver_unwrapped;
                    delete window.__fxdriver_evaluate;
                } catch(e) {}
                '''
            })
            print("  ✓ undetected-chromedriver 초기화 완료")
        except Exception as e:
            print(f"  ✗ undetected-chromedriver 초기화 실패: {e}")
            print("  → 일반 Selenium 모드로 전환합니다...")
            UNDETECTED_AVAILABLE = False
            # 아래 else 블록으로 폴백

    if not UNDETECTED_AVAILABLE:
        print("일반 Selenium 모드: 기본 자동화 탐지 우회 설정 사용")
        chrome_options = Options()
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--disable-extensions')
        chrome_options.add_argument('--disable-accelerated-2d-canvas')
        chrome_options.add_argument('--disable-background-networking')
        chrome_options.add_argument('--disable-background-timer-throttling')
        chrome_options.add_argument('--disable-breakpad')
        chrome_options.add_argument('--disable-client-side-phishing-detection')
        chrome_options.add_argument('--disable-default-apps')
        chrome_options.add_argument('--disable-hang-monitor')
        chrome_options.add_argument('--disable-popup-blocking')
        chrome_options.add_argument('--disable-prompt-on-repost')
        chrome_options.add_argument('--metrics-recording-only')
        chrome_options.add_argument('--no-first-run')
        chrome_options.add_argument('--no-zygote')
        chrome_options.add_argument('--log-level=3')
        chrome_options.add_argument('--blink-settings=imagesEnabled=false')
        
        # 자동화 탐지 우회 설정
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # User-Agent 설정
        chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        
        # 이미지 비활성화
        prefs = {"profile.managed_default_content_settings.images": 2}
        chrome_options.add_experimental_option("prefs", prefs)
        chrome_options.page_load_strategy = 'eager'
        
        # 드라이버 초기화
        service = Service(executable_path='chromedriver/chromedriver.exe')
        driver = webdriver.Chrome(service=service, options=chrome_options)
        
        # 자동화 탐지 우회 JavaScript
        driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
            'source': '''
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
                window.chrome = { runtime: {} };
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                        Promise.resolve({ state: Notification.permission }) :
                        originalQuery(parameters)
                );
                Object.defineProperty(navigator, 'plugins', {
                    get: () => [1, 2, 3, 4, 5]
                });
                Object.defineProperty(navigator, 'languages', {
                    get: () => ['ko-KR', 'ko', 'en-US', 'en']
                });
                delete navigator.__proto__.webdriver;
            '''
        })
        
        try:
            driver.set_window_size(1366, 900)
        except Exception:
            pass

    # 결과를 저장할 리스트
    all_results = []

    try:
        # KRX 사이트 접속
        url = "https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201010106"
        driver.get(url)
        
        # 페이지 로드 후 추가 자동화 탐지 우회 스크립트 실행
        driver.execute_script("""
            // 페이지 로드 후 즉시 실행되는 추가 우회 스크립트
            (function() {
                // webdriver 속성은 이미 정의되어 있을 수 있으므로 확인 후 처리
                try {
                    if (!Object.getOwnPropertyDescriptor(navigator, 'webdriver')) {
                        Object.defineProperty(navigator, 'webdriver', {
                            get: () => undefined,
                            configurable: true
                        });
                    }
                } catch(e) {
                    // 이미 정의되어 있거나 재정의 불가능한 경우 무시
                }
                
                // Chrome 객체 완전 구성
                if (!window.chrome) {
                    window.chrome = {};
                }
                window.chrome.runtime = window.chrome.runtime || {};
                window.chrome.loadTimes = window.chrome.loadTimes || function() {};
                window.chrome.csi = window.chrome.csi || function() {};
                
                // $cdc_ 변수 제거
                Object.keys(window.document).forEach(key => {
                    if (key.includes('$cdc_') || key.includes('__selenium') || key.includes('__webdriver')) {
                        try {
                            delete window.document[key];
                        } catch(e) {}
                    }
                });
                
                // 모든 selenium/webdriver 관련 변수 제거
                Object.keys(window).forEach(key => {
                    if (key.includes('selenium') || key.includes('webdriver') || key.includes('__driver') || key.includes('__fxdriver')) {
                        try {
                            delete window[key];
                        } catch(e) {}
                    }
                });
            })();
        """)
        
        # 페이지 로딩 대기
        wait = WebDriverWait(driver, 10)
        # 초기 하드슬립 축소
        # time.sleep(5)
        # 첫 진입 시 핵심 입력 필드가 나타날 때까지만 대기
        try:
            wait.until(EC.presence_of_element_located((By.ID, "trdDd")))
            wait.until(EC.presence_of_element_located((By.ID, "tboxindIdx_finder_equidx0_0")))
        except Exception:
            pass

        # 각 날짜별로 데이터 수집
        total_count = len(df)
        for pos, row in df.reset_index(drop=True).iterrows():
            rebalancing_date = row['rebalancing_date']
            
            # 날짜 형식 변환 (YYYY-MM-DD -> YYYYMMDD)
            if isinstance(rebalancing_date, datetime.date):
                date_str = rebalancing_date.strftime('%Y%m%d')
            elif isinstance(rebalancing_date, pd.Timestamp):
                date_str = rebalancing_date.strftime('%Y%m%d')
            else:
                date_str = str(rebalancing_date).replace('-', '')[:8]
            
            print(f"\n[{pos+1}/{total_count}] 처리 중: {date_str}")
            
            # 종목 수 검증 및 재시도 로직
            max_retries = 3  # 최대 재시도 횟수
            retry_count = 0
            stock_data_all = []  # 전체 종목 데이터
            success = False  # 해당 날짜 성공 여부
            force_requery = False  # 강제 재조회 (사전 점검 skip 우회)
            
            while retry_count <= max_retries and not success:
                if retry_count > 0:
                    if VERBOSE:
                        print(f"  재시도 {retry_count}/{max_retries}: 종목 수가 부족하여 다시 조회합니다.")
                    time.sleep(2)  # 재시도 전 대기
                
                # 사전 점검: 이미 올바른 조회일자 + 테이블 행 존재 시 재입력 스킵 후 바로 추출 진행
                skip_input = False
                try:
                    if not force_requery:
                        probe_input = None
                    try:
                        probe_input = driver.find_element(By.ID, "trdDd")
                    except Exception:
                        try:
                            probe_input = driver.find_element(By.NAME, "trdDd")
                        except Exception:
                            probe_input = None
                    probe_val = ""
                    if probe_input is not None:
                        try:
                            probe_val = (probe_input.get_attribute("value") or "").strip()
                        except Exception:
                            probe_val = ""
                    probe_digits = ''.join([c for c in probe_val if c.isdigit()])
                    rows_now = 0
                    try:
                        rows_now = int(driver.execute_script(
                            "var tb=document.querySelector('.CI-GRID-MAIN-WRAPPER tbody'); return tb?tb.querySelectorAll('tr').length:0;"))
                    except Exception:
                        rows_now = 0
                    if probe_digits == date_str and rows_now > 0:
                        if VERBOSE and retry_count == 0:
                            print(f"  입력 스킵: 기존 값 유지({probe_digits}), 현재 행수={rows_now}")
                        skip_input = True
                    else:
                        # 강제 재조회인 경우 사전 점검을 건너뛰어 입력 과정을 다시 수행
                        skip_input = False
                except Exception:
                    pass

                # (중복된 사전 점검 블록 제거됨)

                # 조회일자 입력 필드 찾기(강화 버전)
                date_input = None
                try:
                    date_input = wait.until(EC.presence_of_element_located((By.ID, "trdDd")))
                except Exception:
                    try:
                        date_input = wait.until(EC.presence_of_element_located((By.NAME, "trdDd")))
                    except Exception:
                        print(f"  경고: 조회일자 입력 필드를 찾을 수 없습니다.")
                        retry_count += 1
                        continue

                if not skip_input:
                    # 화면 노출 및 포커스 보장
                    try:
                        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", date_input)
                    except Exception:
                        pass

                # 값 입력 + 검증(최대 3회 재시도)
                set_ok = False
                for _ in range(3 if not skip_input else 0):
                    try:
                        date_input.click()
                        # 전체 선택 후 삭제로 확실히 비우기
                        date_input.send_keys(Keys.CONTROL, 'a')
                        date_input.send_keys(Keys.DELETE)
                    except Exception:
                        try:
                            date_input.clear()
                        except Exception:
                            pass

                    try:
                        date_input.send_keys(date_str)
                        # 블러로 변경 이벤트 유도
                        driver.execute_script("arguments[0].blur();", date_input)
                    except Exception:
                        pass

                    # 값 검증 (하이픈 포함 포맷 대응)
                    try:
                        v = (date_input.get_attribute("value") or "").strip()
                        digits = ''.join([c for c in v if c.isdigit()])
                        if digits == date_str:
                            set_ok = True
                            break
                    except Exception:
                        pass

                    time.sleep(0.2)

                # JS 폴백
                if not set_ok and not skip_input:
                    try:
                        driver.execute_script(
                            "arguments[0].value = arguments[1];"
                            "arguments[0].dispatchEvent(new Event('input', {bubbles:true}));"
                            "arguments[0].dispatchEvent(new Event('change', {bubbles:true}));",
                            date_input, date_str
                        )
                        v = (date_input.get_attribute("value") or "").strip()
                        digits = ''.join([c for c in v if c.isdigit()])
                        set_ok = (digits == date_str)
                    except Exception:
                        set_ok = False

                if not set_ok and not skip_input:
                    print(f"  경고: 조회일자 입력 검증 실패 - {date_str}")
                    retry_count += 1
                    continue

                if not skip_input:
                    if VERBOSE:
                        print(f"  조회일자 입력 완료: {date_str}")

                if not skip_input:
                    # 지수명 입력 필드에 선택된 지수명 입력 후 엔터 (자동 조회)
                    index_input = None
                    try:
                        index_input = driver.find_element(By.ID, "tboxindIdx_finder_equidx0_0")
                    except:
                        print(f"  경고: 지수명 입력 필드를 찾을 수 없습니다.")
                        retry_count += 1
                        continue

                if index_input:
                    # 지수명 입력칸을 먼저 비우기
                    try:
                        index_input.click()
                        time.sleep(0.1)
                        # 전체 선택 후 삭제
                        index_input.send_keys(Keys.CONTROL, 'a')
                        time.sleep(0.1)
                        index_input.send_keys(Keys.DELETE)
                        time.sleep(0.1)
                        # 추가로 clear() 호출
                        index_input.clear()
                        time.sleep(0.1)
                        # JavaScript로도 값 초기화 (확실한 비우기)
                        driver.execute_script("arguments[0].value = '';", index_input)
                        time.sleep(0.1)
                    except Exception:
                        # 클릭 실패 시 clear()만 시도
                        try:
                            index_input.clear()
                        except Exception:
                            pass
                
                # 지수명 입력
                index_input.send_keys(index_input_name)
                time.sleep(0.8)  # 자동완성 대기 (단축)

            if not skip_input:
                # 스페이스 한 번, 백스페이스 한 번, 엔터 처리
                index_input.send_keys(Keys.SPACE)
                time.sleep(0.1)
                index_input.send_keys(Keys.BACKSPACE)
                time.sleep(0.1)
                index_input.send_keys(Keys.ENTER)
                if VERBOSE:
                    print(f"  지수명 입력 및 조회 실행 (스페이스->백스페이스->엔터): {index_input_name}")
            # 명시적 대기로 변경 (테이블이 나타날 때까지)
            try:
                wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '.CI-GRID-MAIN-WRAPPER tbody tr')))
                time.sleep(0.2)  # 최소 대기로 단축
            except:
                # 타임아웃이어도 실제로는 로드가 끝난 경우가 있어 JS로 최종 확인
                time.sleep(2)
                try:
                    rows_present = driver.execute_script(
                        "var tb=document.querySelector('.CI-GRID-MAIN-WRAPPER tbody'); return tb?tb.querySelectorAll('tr').length:0;")
                except Exception:
                    rows_present = 0
                if not rows_present or int(rows_present) == 0:
                    print("  경고: 테이블 로드 지연 - 재시도")
                    retry_count += 1
                    continue

            # 테이블 데이터 추출 (하단 테이블) - CI-GRID-MAIN-WRAPPER 사용
            try:
                # CI-GRID-MAIN-WRAPPER 클래스를 가진 그리드 찾기
                grid_wrapper = None
                grid_wrapper = wait.until(EC.presence_of_element_located(
                    (By.CSS_SELECTOR, '.CI-GRID-MAIN-WRAPPER')
                ))
            except:
                print(f"  경고: CI-GRID-MAIN-WRAPPER를 찾을 수 없습니다.")
                retry_count += 1
                continue
            
            # 가상 스크롤 문제 해결: 테이블 끝까지 확실하게 스크롤
            try:
                print(f"  가상 스크롤 처리 시작...")
                
                # 스크롤 컨테이너 찾기
                scroll_container = None
                try:
                    scroll_container = driver.execute_script("""
                        var wrap = document.querySelector('.CI-GRID-MAIN-WRAPPER');
                        if(!wrap) return null;
                        
                        // 스크롤 가능한 요소 찾기
                        var scrollableElements = [];
                        var nodes = [wrap].concat(Array.from(wrap.querySelectorAll('*')));
                        for(var i=0;i<nodes.length;i++){
                            var n = nodes[i];
                            try{
                                var sh = n.scrollHeight||0, ch = n.clientHeight||0;
                                var cs = window.getComputedStyle(n);
                                if(sh > ch+5 && (cs.overflowY==='auto' || cs.overflowY==='scroll' || cs.overflowY==='overlay')){
                                    scrollableElements.push(n);
                                }
                            }catch(e){}
                        }
                        return scrollableElements.length > 0 ? scrollableElements[0] : wrap;
                    """)
                except:
                    pass
                
                # 초기 행 수 확인
                initial_rows = int(driver.execute_script(
                    "var tb=document.querySelector('.CI-GRID-MAIN-WRAPPER tbody'); return tb?tb.querySelectorAll('tr').length:0;"))
                print(f"  초기 행 수: {initial_rows}개")
                
                # 점진적 스크롤로 모든 데이터 로드
                last_row_count = initial_rows
                stable_count = 0
                max_scroll_attempts = 50
                
                # 테이블 내부의 스크롤 컨테이너 찾기
                scroll_container = None
                try:
                    # JavaScript로 테이블 내부의 실제 스크롤 가능한 요소 찾기
                    scroll_container = driver.execute_script("""
                        var wrap = document.querySelector('.CI-GRID-MAIN-WRAPPER');
                        if(!wrap) return null;
                        
                        // 스크롤 가능한 요소 찾기 (테이블 내부)
                        var scrollableElements = [];
                        var nodes = [wrap].concat(Array.from(wrap.querySelectorAll('*')));
                        for(var i=0;i<nodes.length;i++){
                            var n = nodes[i];
                            try{
                                var sh = n.scrollHeight||0, ch = n.clientHeight||0;
                                var cs = window.getComputedStyle(n);
                                if(sh > ch+5 && (cs.overflowY==='auto' || cs.overflowY==='scroll' || cs.overflowY==='overlay')){
                                    scrollableElements.push(n);
                                }
                            }catch(e){}
                        }
                        return scrollableElements.length > 0 ? scrollableElements[0] : wrap;
                    """)
                except:
                    pass
                
                for scroll_attempt in range(max_scroll_attempts):
                    # 스크롤 전 행 수
                    rows_before = int(driver.execute_script(
                        "var tb=document.querySelector('.CI-GRID-MAIN-WRAPPER tbody'); return tb?tb.querySelectorAll('tr').length:0;"))
                    
                    # 실제 마우스로 테이블 위에서 스크롤 (사용자 상호작용과 동일하게)
                    try:
                        # 테이블 요소 찾기
                        table_element = None
                        try:
                            table_element = driver.find_element(By.CSS_SELECTOR, '.CI-GRID-MAIN-WRAPPER tbody')
                        except:
                            try:
                                table_element = driver.find_element(By.CSS_SELECTOR, '.CI-GRID-MAIN-WRAPPER')
                            except:
                                pass
                        
                        if table_element:
                            # 마우스를 테이블 위로 이동
                            actions = ActionChains(driver)
                            actions.move_to_element(table_element)
                            actions.perform()
                            time.sleep(0.1)
                            
                            # 테이블 내부의 스크롤 가능한 컨테이너 찾기
                            scroll_container_info = driver.execute_script("""
                                var wrap = document.querySelector('.CI-GRID-MAIN-WRAPPER');
                                if(!wrap) return null;
                                
                                var scrollableElements = [];
                                var nodes = [wrap].concat(Array.from(wrap.querySelectorAll('*')));
                                for(var i=0;i<nodes.length;i++){
                                    var n = nodes[i];
                                    try{
                                        var sh = n.scrollHeight||0, ch = n.clientHeight||0;
                                        var cs = window.getComputedStyle(n);
                                        if(sh > ch+5 && (cs.overflowY==='auto' || cs.overflowY==='scroll' || cs.overflowY==='overlay')){
                                            var rect = n.getBoundingClientRect();
                                            scrollableElements.push({
                                                element: n,
                                                x: rect.left + rect.width/2,
                                                y: rect.top + rect.height/2,
                                                scrollHeight: sh,
                                                clientHeight: ch
                                            });
                                        }
                                    }catch(e){}
                                }
                                return scrollableElements.length > 0 ? scrollableElements[0] : null;
                            """)
                            
                            if scroll_container_info:
                                # 스크롤 컨테이너의 중앙 좌표 계산
                                scroll_x = scroll_container_info['x']
                                scroll_y = scroll_container_info['y']
                                
                                # 실제 마우스 커서를 테이블 위로 이동 (PyAutoGUI 사용)
                                if PYAUTOGUI_AVAILABLE:
                                    try:
                                        # 브라우저 창의 위치 계산
                                        browser_window = driver.get_window_position()
                                        browser_size = driver.get_window_size()
                                        
                                        # 실제 화면 좌표로 변환
                                        absolute_x = browser_window['x'] + scroll_x + 8  # 브라우저 탭/경계 고려
                                        absolute_y = browser_window['y'] + scroll_y + 80  # 탭바 높이 고려
                                        
                                        # 마우스를 테이블 위로 이동
                                        pyautogui.moveTo(absolute_x, absolute_y, duration=0.1)
                                        time.sleep(0.1)
                                        
                                        # 마우스 휠로 스크롤 (실제 마우스 이벤트)
                                        scroll_clicks = -3  # 아래로 스크롤 (음수)
                                        pyautogui.scroll(scroll_clicks, x=absolute_x, y=absolute_y)
                                        time.sleep(0.2)
                                        
                                        if VERBOSE:
                                            print(f"    실제 마우스 휠 스크롤: ({absolute_x}, {absolute_y})")
                                    except Exception as e:
                                        if VERBOSE:
                                            print(f"    PyAutoGUI 마우스 스크롤 실패: {e}")
                                        # PyAutoGUI 실패 시 ActionChains로 폴백
                                        actions = ActionChains(driver)
                                        actions.move_to_element(table_element)
                                        actions.send_keys(Keys.PAGE_DOWN)
                                        actions.perform()
                                        time.sleep(0.2)
                                else:
                                    # PyAutoGUI가 없으면 ActionChains 사용
                                    actions = ActionChains(driver)
                                    actions.move_to_element(table_element)
                                    actions.send_keys(Keys.PAGE_DOWN)
                                    actions.perform()
                                    time.sleep(0.2)
                                
                                # JavaScript로도 마우스 휠 이벤트 생성 (이중 보장)
                                driver.execute_script(f"""
                                    (function(){{
                                        var wrap = document.querySelector('.CI-GRID-MAIN-WRAPPER');
                                        if(!wrap) return;
                                        
                                        var scrollableElements = [];
                                        var nodes = [wrap].concat(Array.from(wrap.querySelectorAll('*')));
                                        for(var i=0;i<nodes.length;i++){{
                                            var n = nodes[i];
                                            try{{
                                                var sh = n.scrollHeight||0, ch = n.clientHeight||0;
                                                var cs = window.getComputedStyle(n);
                                                if(sh > ch+5 && (cs.overflowY==='auto' || cs.overflowY==='scroll' || cs.overflowY==='overlay')){{
                                                    scrollableElements.push(n);
                                                }}
                                            }}catch(e){{}}
                                        }}
                                        
                                        if(scrollableElements.length > 0){{
                                            var el = scrollableElements[0];
                                            var currentScroll = el.scrollTop;
                                            var scrollStep = el.clientHeight * 0.7;
                                            var newScroll = Math.min(currentScroll + scrollStep, el.scrollHeight - el.clientHeight);
                                            
                                            // 마우스 휠 이벤트 생성 및 전송 (실제 좌표 포함)
                                            var wheelEvent = new WheelEvent('wheel', {{
                                                deltaY: scrollStep,
                                                deltaMode: 0,
                                                bubbles: true,
                                                cancelable: true,
                                                clientX: {scroll_x},
                                                clientY: {scroll_y}
                                            }});
                                            
                                            el.dispatchEvent(wheelEvent);
                                            
                                            // 스크롤 위치 업데이트
                                            el.scrollTop = newScroll;
                                            
                                            // scroll 이벤트도 발생
                                            var scrollEvent = new Event('scroll', {{
                                                bubbles: true,
                                                cancelable: true
                                            }});
                                            el.dispatchEvent(scrollEvent);
                                            
                                            // 10번 이후에는 끝까지
                                            if({scroll_attempt} >= 10){{
                                                el.scrollTop = el.scrollHeight - el.clientHeight;
                                            }}
                                        }}
                                    }})();
                                """)
                            else:
                                # 스크롤 컨테이너를 찾지 못한 경우 테이블 요소에서 직접 키보드 이벤트
                                table_element.click()
                                time.sleep(0.1)
                                
                                actions = ActionChains(driver)
                                actions.move_to_element(table_element)
                                actions.send_keys(Keys.PAGE_DOWN)
                                actions.perform()
                                time.sleep(0.2)
                                
                                for _ in range(5):
                                    actions = ActionChains(driver)
                                    actions.move_to_element(table_element)
                                    actions.send_keys(Keys.ARROW_DOWN)
                                    actions.perform()
                                    time.sleep(0.05)
                                
                    except Exception as e:
                        if VERBOSE:
                            print(f"    마우스 스크롤 실패: {e}")
                    
                    # 방법 2: 테이블 내부 스크롤 컨테이너에 직접 JavaScript 스크롤 적용
                    driver.execute_script(f"""
                        (function(){{
                            // 테이블 내부의 스크롤 가능한 요소만 찾기
                            var wrap = document.querySelector('.CI-GRID-MAIN-WRAPPER');
                            if(!wrap) return;
                            
                            var scrollableElements = [];
                            // 테이블 래퍼 내부의 요소만 검색 (body나 window 제외)
                            var nodes = [wrap].concat(Array.from(wrap.querySelectorAll('*')));
                            for(var i=0;i<nodes.length;i++){{
                                var n = nodes[i];
                                try{{
                                    var sh = n.scrollHeight||0, ch = n.clientHeight||0;
                                    var cs = window.getComputedStyle(n);
                                    // 테이블 내부의 스크롤 가능한 요소만 (overflowY가 auto, scroll, overlay인 요소)
                                    if(sh > ch+5 && (cs.overflowY==='auto' || cs.overflowY==='scroll' || cs.overflowY==='overlay')){{
                                        scrollableElements.push(n);
                                    }}
                                }}catch(e){{}}
                            }}
                            
                            // 테이블 내부의 스크롤 가능한 요소에만 스크롤 적용
                            scrollableElements.forEach(function(el){{
                                var currentScroll = el.scrollTop;
                                var scrollHeight = el.scrollHeight;
                                var clientHeight = el.clientHeight;
                                var maxScroll = scrollHeight - clientHeight;
                                
                                // 화면 높이의 70%씩 점진적으로 스크롤
                                var scrollStep = clientHeight * 0.7;
                                var newScroll = Math.min(currentScroll + scrollStep, maxScroll);
                                
                                // 스크롤 위치 설정
                                el.scrollTop = newScroll;
                                
                                // 마우스 휠 이벤트 시뮬레이션 (테이블 내부 스크롤 트리거)
                                var wheelEvent = new WheelEvent('wheel', {{
                                    deltaY: scrollStep,
                                    deltaMode: 0,
                                    bubbles: true,
                                    cancelable: true
                                }});
                                el.dispatchEvent(wheelEvent);
                                
                                // scroll 이벤트도 발생시켜 가상 스크롤 트리거
                                var scrollEvent = new Event('scroll', {{
                                    bubbles: true,
                                    cancelable: true
                                }});
                                el.dispatchEvent(scrollEvent);
                                
                                // 끝까지 스크롤 시도 (10번 이후)
                                if({scroll_attempt} >= 10){{
                                    el.scrollTop = maxScroll;
                                }}
                            }});
                            
                            // 마지막 행도 테이블 내부 viewport로 스크롤
                            var tb = document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
                            if(tb){{
                                var rows = tb.querySelectorAll('tr');
                                if(rows.length > 0){{
                                    var lastRow = rows[rows.length - 1];
                                    // 테이블 내부 스크롤 컨테이너를 찾아서 그 안에서 스크롤
                                    var container = scrollableElements.length > 0 ? scrollableElements[0] : null;
                                    if(container){{
                                        var rowTop = lastRow.offsetTop;
                                        var containerHeight = container.clientHeight;
                                        container.scrollTop = rowTop - containerHeight/2 + lastRow.offsetHeight/2;
                                    }}else{{
                                        lastRow.scrollIntoView({{block: 'center', behavior: 'auto'}});
                                    }}
                                }}
                            }}
                        }})();
                    """)
                    
                    # 스크롤 후 충분한 대기 시간 (가상 스크롤이 데이터를 로드할 시간)
                    time.sleep(0.5)
                    
                    # 스크롤 후 행 수 확인
                    rows_after = int(driver.execute_script(
                        "var tb=document.querySelector('.CI-GRID-MAIN-WRAPPER tbody'); return tb?tb.querySelectorAll('tr').length:0;"))
                    
                    # 5번마다 진행 상황 출력
                    if scroll_attempt % 5 == 0 or rows_after > last_row_count:
                        print(f"    스크롤 {scroll_attempt+1}/{max_scroll_attempts}: {rows_before}개 → {rows_after}개 행")
                    
                    # 행 수가 증가하지 않으면 안정화 카운트 증가
                    if rows_after <= rows_before:
                        stable_count += 1
                    else:
                        stable_count = 0
                    
                    # 최소 종목 수 이상이고 안정화되면 종료
                    if rows_after >= min_stocks and stable_count >= 5:
                        print(f"    스크롤 완료: {rows_after}개 행 로드됨 (안정화)")
                        break
                    
                    # 최대 종목 수에 도달하면 종료
                    if rows_after >= max_stocks:
                        print(f"    스크롤 완료: {rows_after}개 행 로드됨 (최대치 도달)")
                        break
                    
                    last_row_count = rows_after
                
                # 최종 행 수 확인 및 추가 스크롤 시도
                final_row_count = int(driver.execute_script(
                    "var tb=document.querySelector('.CI-GRID-MAIN-WRAPPER tbody'); return tb?tb.querySelectorAll('tr').length:0;"))
                
                # 여전히 부족하면 강제로 끝까지 스크롤
                if final_row_count < min_stocks:
                    print(f"  행 수 부족 ({final_row_count}개), 강제 스크롤 시도...")
                    for force_scroll in range(10):
                        driver.execute_script("""
                            var wrap = document.querySelector('.CI-GRID-MAIN-WRAPPER');
                            if(wrap){
                                var nodes = [wrap].concat(Array.from(wrap.querySelectorAll('*')));
                                nodes.forEach(function(n){
                                    try{
                                        var sh = n.scrollHeight||0, ch = n.clientHeight||0;
                                        var cs = window.getComputedStyle(n);
                                        if(sh > ch+5 && (cs.overflowY==='auto' || cs.overflowY==='scroll' || cs.overflowY==='overlay')){
                                            n.scrollTop = n.scrollHeight;
                                        }
                                    }catch(e){}
                                });
                            }
                            window.scrollTo(0, document.body.scrollHeight);
                        """)
                        time.sleep(0.3)
                        
                        new_count = int(driver.execute_script(
                            "var tb=document.querySelector('.CI-GRID-MAIN-WRAPPER tbody'); return tb?tb.querySelectorAll('tr').length:0;"))
                        if new_count > final_row_count:
                            final_row_count = new_count
                            print(f"    강제 스크롤 {force_scroll+1}: {final_row_count}개 행")
                        else:
                            break
                
                print(f"  최종 행 수: {final_row_count}개")
                    
            except Exception as e:
                print(f"  스크롤 처리 오류: {e}")
                if VERBOSE:
                    import traceback
                    traceback.print_exc()
                pass

            # 현재 그리드 구조 스냅샷 출력 (날짜 태그로 구분)
            if VERBOSE:
                debug_grid_snapshot(str(date_str))

            # 1) JS 기반 추출 (스크롤은 이미 완료되었으므로 데이터 추출만)
            stock_data = []
            seen_codes = set()
            
            # 여러 번 추출 시도 (스크롤이 완료되었어도 DOM이 완전히 업데이트되지 않을 수 있음)
            for extract_attempt in range(3):
                try:
                    page_stocks = driver.execute_script("""
                        var tb = document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
                        if (!tb) return [];
                        var rows = tb.querySelectorAll('tr');
                        var stocks = [];
                        for (var i = 0; i < rows.length; i++) {
                            try {
                                var cells = rows[i].querySelectorAll('td');
                                if (cells.length >= 2) {
                                    var code = (cells[0].innerText || cells[0].textContent || '').trim();
                                    var name = (cells[1].innerText || cells[1].textContent || '').trim();
                                    if (code && name && code !== '' && name !== '') {
                                        var low = code.toLowerCase();
                                        if (low !== '종목코드' && low !== 'code' && low !== 'stock code') {
                                            stocks.push([code, name]);
                                        }
                                    }
                                }
                            } catch (e) { continue; }
                        }
                        return stocks;
                    """)
                except Exception:
                    page_stocks = []
                
                added = 0
                for code_js, name_js in page_stocks:
                    if code_js not in seen_codes:
                        stock_data.append({
                            'date': date_str,
                            'index_name': index_save_name,
                            'stock_code': code_js,
                            'stock_name': name_js
                        })
                        seen_codes.add(code_js)
                        added += 1
                
                if VERBOSE:
                    print(f"    추출 시도 {extract_attempt+1}: {len(stock_data)}개 종목 수집")
                
                # 최대 종목 수 도달 시 종료
                if len(stock_data) >= max_stocks:
                    break
                
                # 마지막 시도가 아니면 잠시 대기
                if extract_attempt < 2:
                    time.sleep(0.3)

            # 2) 부족 시 Selenium 요소 기반 보완 추출
            if len(stock_data) < min_stocks:
                try:
                    rows = driver.find_elements(By.CSS_SELECTOR, '.CI-GRID-MAIN-WRAPPER tbody tr')
                except Exception:
                    rows = []
                for table_row in rows:
                    try:
                        cells = table_row.find_elements(By.TAG_NAME, 'td')
                        if len(cells) >= 2:
                            stock_code = cells[0].text.strip()
                            stock_name = cells[1].text.strip()
                            if stock_code and stock_name:
                                low = stock_code.lower().strip()
                                if low not in ['종목코드', 'code', 'stock code'] and stock_code not in seen_codes:
                                    stock_data.append({
                                        'date': date_str,
                                        'index_name': index_save_name,
                                        'stock_code': stock_code,
                                        'stock_name': stock_name
                                    })
                                    seen_codes.add(stock_code)
                    except Exception:
                        continue

            stock_count = len(stock_data)
            if stock_count < min_stocks:
                print(f"  경고: 종목 수 {stock_count}개(<{min_stocks}). 재시도합니다.")
                retry_count += 1
                continue
            stock_data_all = stock_data
            print(f"  종목 수 확인: {stock_count}개")
            success = True
            break
                
        
        # 재시도 로직 종료 후 결과 저장
        if len(stock_data_all) > 0:
            print(f"  최종 수집 완료: {len(stock_data_all)}개 종목")
            all_results.extend(stock_data_all)
        else:
            print(f"  경고: 모든 재시도 실패 또는 데이터 없음")
        
        # 다음 날짜 처리를 위한 짧은 대기
        time.sleep(0.5)  # 대기 시간 단축

    finally:
        driver.quit()

    # 결과를 DataFrame으로 변환
    if all_results:
        result_df = pd.DataFrame(all_results)
    
    # 컬럼 순서 지정: date/index_name/stock_code/stock_name
    result_df = result_df[['date', 'index_name', 'stock_code', 'stock_name']]
    
    # 전처리 후 터미널에 출력
    print(f"\n{'='*80}")
    print(f"전처리 완료 - 수집된 데이터:")
    print(f"{'='*80}")
    print(f"총 {len(result_df)}개의 종목 데이터")
    print(f"\n날짜별 데이터 수:")
    date_counts = result_df.groupby('date').size().reset_index(name='count')
    print(date_counts)
    print(f"\n컬럼 구조: date/index_name/stock_code/stock_name")
    print(f"\n전체 데이터:")
    print(result_df)
    print(f"\n{'='*80}")
    
    # 결과를 엑셀 파일로 저장 (기존 데이터와 병합)
    output_file = 'excel_data/krx_constituents_data.xlsx'
    
    # 기존 파일이 있으면 읽어서 병합
    try:
        existing_df = pd.read_excel(output_file)
        # 기존 데이터와 새 데이터 병합
        combined_df = pd.concat([existing_df, result_df], ignore_index=True)
        
        # 중복 제거 (같은 date, stock_code 조합은 하나만 유지)
        combined_df = combined_df.drop_duplicates(subset=['date', 'stock_code'], keep='last')
        combined_df = combined_df.sort_values(['date', 'stock_code']).reset_index(drop=True)
        
        print(f"\n기존 데이터: {len(existing_df)}개")
        print(f"새 데이터: {len(result_df)}개")
        print(f"병합 후 (중복 제거): {len(combined_df)}개")
        
        result_df = combined_df
    except FileNotFoundError:
        # 파일이 없으면 새로 생성
        print(f"\n새 파일 생성")
    except Exception as e:
        print(f"\n기존 파일 읽기 오류: {e} - 새 파일로 저장합니다.")
    
        # 최종 데이터 저장
        result_df.to_excel(output_file, index=False, engine='openpyxl')
        
        print(f"결과가 '{output_file}'에 저장되었습니다. (총 {len(result_df)}개 데이터)")
    else:
        print("\n수집된 데이터가 없습니다.")


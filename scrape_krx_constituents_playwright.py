import pandas as pd
import time
import datetime
import argparse
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
from typing import List, Dict, Optional
import json

# 출력 제어 플래그
VERBOSE = True  # API 감지 모드에서는 True로 설정

# 지수명 매핑 설정
INDEX_MAPPING = {
    "KRX300": {
        "input_name": "KRX 300",
        "save_name": "KRX300",
        "min_stocks": 290,
        "max_stocks": 300
    },
    "KOSDAQ150": {
        "input_name": "코스닥150",
        "save_name": "KOSDAQ150",
        "min_stocks": 140,
        "max_stocks": 150
    },
    "KOSPI200": {
        "input_name": "코스피 200",
        "save_name": "KOSPI200",
        "min_stocks": 190,
        "max_stocks": 200
    }
}

def detect_api_endpoint(page, date_str: str, index_input_name: str) -> Optional[Dict]:
    """
    Playwright를 사용하여 실제 API 엔드포인트와 파라미터를 감지합니다.
    """
    detected_requests = []
    
    def handle_request(request):
        url = request.url
        # API 관련 요청만 필터링
        if 'getJsonData' in url or 'getJson' in url or 'json' in url.lower():
            detected_requests.append({
                'url': url,
                'method': request.method,
                'headers': request.headers,
                'post_data': request.post_data
            })
    
    def handle_response(response):
        url = response.url
        if 'getJsonData' in url or 'getJson' in url or 'json' in url.lower():
            try:
                # 응답 본문을 가져오려고 시도
                body = response.body()
                if body:
                    try:
                        json_data = json.loads(body.decode('utf-8'))
                        print(f"\n  [API 감지] 발견된 API 요청:")
                        print(f"    URL: {url}")
                        print(f"    응답 데이터 키: {list(json_data.keys()) if isinstance(json_data, dict) else '리스트'}")
                        print(f"    응답 샘플: {str(json_data)[:300]}")
                    except:
                        pass
            except:
                pass
    
    # 요청/응답 리스너 등록
    page.on("request", handle_request)
    page.on("response", handle_response)
    
    try:
        # 날짜 입력
        date_input = page.query_selector('#trdDd')
        if date_input:
            date_input.click()
            date_input.fill('')
            date_input.fill(date_str)
            date_input.blur()
            time.sleep(0.5)
        
        # 지수명 입력
        index_input = page.query_selector('#tboxindIdx_finder_equidx0_0')
        if index_input:
            index_input.click()
            index_input.fill('')
            index_input.fill(index_input_name)
            time.sleep(0.8)
            
            # 자동완성 선택
            index_input.press('Space')
            time.sleep(0.1)
            index_input.press('Backspace')
            time.sleep(0.1)
            index_input.press('Enter')
            time.sleep(2)  # API 요청 대기
        
        # 감지된 요청 정보 반환
        if detected_requests:
            return detected_requests[0]
        
    except Exception as e:
        print(f"  API 감지 중 오류: {e}")
        if VERBOSE:
            import traceback
            traceback.print_exc()
    
    return None

def extract_stock_data_from_table(page, date_str: str, index_save_name: str) -> List[Dict]:
    """
    테이블에서 종목 데이터를 추출합니다.
    """
    stock_data = []
    seen_codes = set()
    
    try:
        # 테이블이 로드될 때까지 대기
        page.wait_for_selector('.CI-GRID-MAIN-WRAPPER tbody tr', timeout=15000)
        
        # 스크롤하여 모든 데이터 로드
        max_scrolls = 15
        last_row_count = 0
        stable_count = 0
        
        for scroll_idx in range(max_scrolls):
            # 페이지 끝까지 스크롤
            page.evaluate("""
                () => {
                    const wrap = document.querySelector('.CI-GRID-MAIN-WRAPPER');
                    if (wrap) {
                        const nodes = [wrap, ...Array.from(wrap.querySelectorAll('*'))];
                        for (const node of nodes) {
                            try {
                                const sh = node.scrollHeight || 0;
                                const ch = node.clientHeight || 0;
                                const cs = window.getComputedStyle(node);
                                if (sh > ch + 5 && (cs.overflowY === 'auto' || cs.overflowY === 'scroll')) {
                                    node.scrollTop = node.scrollHeight;
                                }
                            } catch (e) {}
                        }
                    }
                }
            """)
            time.sleep(0.4)
            
            # 현재 행 수 확인
            current_rows = page.evaluate("""
                () => {
                    const tb = document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
                    return tb ? tb.querySelectorAll('tr').length : 0;
                }
            """)
            
            if current_rows == last_row_count:
                stable_count += 1
                if stable_count >= 3:
                    break
            else:
                stable_count = 0
            
            last_row_count = current_rows
        
        if VERBOSE:
            print(f"  스크롤 완료: 총 {last_row_count}개 행 감지")
        
        # 테이블 데이터 추출
        stock_data_raw = page.evaluate("""
            () => {
                const tb = document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
                if (!tb) return [];
                
                const rows = tb.querySelectorAll('tr');
                const stocks = [];
                
                for (let i = 0; i < rows.length; i++) {
                    try {
                        const cells = rows[i].querySelectorAll('td');
                        if (cells.length >= 2) {
                            const code = (cells[0].innerText || cells[0].textContent || '').trim();
                            const name = (cells[1].innerText || cells[1].textContent || '').trim();
                            
                            if (code && name && code !== '' && name !== '') {
                                const low = code.toLowerCase();
                                if (low !== '종목코드' && low !== 'code' && low !== 'stock code') {
                                    stocks.push([code, name]);
                                }
                            }
                        }
                    } catch (e) {
                        continue;
                    }
                }
                
                return stocks;
            }
        """)
        
        # 데이터 포맷팅 및 중복 제거
        for code, name in stock_data_raw:
            if code not in seen_codes and code.isdigit():
                stock_data.append({
                    'date': date_str,
                    'index_name': index_save_name,
                    'stock_code': code,
                    'stock_name': name
                })
                seen_codes.add(code)
        
        return stock_data
        
    except PlaywrightTimeoutError:
        print(f"  경고: 테이블 로드 타임아웃")
        return []
    except Exception as e:
        print(f"  데이터 추출 오류: {e}")
        if VERBOSE:
            import traceback
            traceback.print_exc()
        return []

def scrape_krx_with_playwright(df: pd.DataFrame, index_input_name: str, index_save_name: str, 
                                  min_stocks: int, max_stocks: int, detect_api: bool = False) -> tuple[List[Dict], Optional[Dict]]:
    """
    Playwright를 사용하여 KRX 데이터를 수집합니다.
    
    Returns:
        (수집된 데이터 리스트, 감지된 API 정보)
    """
    all_results = []
    detected_api_info = None
    
    with sync_playwright() as p:
        # 브라우저 실행
        browser = p.chromium.launch(
            headless=False if detect_api else True,  # API 감지 모드에서는 브라우저 표시
            args=['--disable-blink-features=AutomationControlled']
        )
        
        context = browser.new_context(
            viewport={'width': 1366, 'height': 900},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        )
        
        page = context.new_page()
        
        try:
            # KRX 사이트 접속
            url = "https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201010106"
            page.goto(url, wait_until='networkidle', timeout=30000)
            
            # 페이지 로딩 대기
            page.wait_for_selector('#trdDd', timeout=15000)
            page.wait_for_selector('#tboxindIdx_finder_equidx0_0', timeout=15000)
            
            # 첫 번째 날짜로 API 감지 (선택 사항)
            if detect_api and len(df) > 0:
                first_row = df.iloc[0]
                first_date = first_row['rebalancing_date']
                if isinstance(first_date, datetime.date):
                    date_str = first_date.strftime('%Y%m%d')
                elif isinstance(first_date, pd.Timestamp):
                    date_str = first_date.strftime('%Y%m%d')
                else:
                    date_str = str(first_date).replace('-', '')[:8]
                
                print(f"\n[API 감지 모드] 첫 번째 날짜로 API 엔드포인트 감지 중...")
                detected_api_info = detect_api_endpoint(page, date_str, index_input_name)
                
                if detected_api_info:
                    print(f"\n  [감지 완료] API 정보:")
                    print(f"    URL: {detected_api_info.get('url', 'N/A')}")
                    print(f"    Method: {detected_api_info.get('method', 'N/A')}")
                    if detected_api_info.get('post_data'):
                        print(f"    Post Data: {detected_api_info.get('post_data')}")
                    print(f"\n  이 정보를 scrape_krx_constituents_api.py에 반영하세요.\n")
                
                # API 감지 모드에서는 여기서 종료
                if detect_api:
                    browser.close()
                    return [], detected_api_info
            
            total_count = len(df)
            
            for pos, row in df.reset_index(drop=True).iterrows():
                rebalancing_date = row['rebalancing_date']
                
                # 날짜 형식 변환
                if isinstance(rebalancing_date, datetime.date):
                    date_str = rebalancing_date.strftime('%Y%m%d')
                elif isinstance(rebalancing_date, pd.Timestamp):
                    date_str = rebalancing_date.strftime('%Y%m%d')
                else:
                    date_str = str(rebalancing_date).replace('-', '')[:8]
                
                print(f"\n[{pos+1}/{total_count}] 처리 중: {date_str}")
                
                # 재시도 로직
                max_retries = 3
                success = False
                stock_data_all = []
                
                for retry in range(max_retries + 1):
                    if retry > 0:
                        print(f"  재시도 {retry}/{max_retries}")
                        time.sleep(2)
                    
                    try:
                        # 조회일자 입력 필드 찾기 및 입력
                        date_input = page.query_selector('#trdDd')
                        if not date_input:
                            date_input = page.query_selector('input[name="trdDd"]')
                        
                        if date_input:
                            # 기존 값 확인
                            current_value = date_input.input_value()
                            current_digits = ''.join([c for c in current_value if c.isdigit()])
                            
                            if current_digits != date_str:
                                # 값 입력
                                date_input.click()
                                date_input.fill('')
                                date_input.fill(date_str)
                                date_input.blur()
                                time.sleep(0.5)
                                
                                # 값 검증
                                verify_value = date_input.input_value()
                                verify_digits = ''.join([c for c in verify_value if c.isdigit()])
                                if verify_digits != date_str:
                                    print(f"  경고: 날짜 입력 검증 실패")
                                    continue
                            else:
                                if VERBOSE:
                                    print(f"  날짜 입력 스킵: 이미 올바른 값")
                        else:
                            print(f"  경고: 날짜 입력 필드를 찾을 수 없습니다")
                            continue
                        
                        # 지수명 입력 필드 찾기 및 입력
                        index_input = page.query_selector('#tboxindIdx_finder_equidx0_0')
                        
                        if index_input:
                            # 기존 값 확인
                            current_index = index_input.input_value()
                            
                            if current_index != index_input_name:
                                index_input.click()
                                index_input.fill('')
                                index_input.fill(index_input_name)
                                time.sleep(0.8)  # 자동완성 대기
                                
                                # 스페이스 -> 백스페이스 -> 엔터 (자동완성 선택)
                                index_input.press('Space')
                                time.sleep(0.1)
                                index_input.press('Backspace')
                                time.sleep(0.1)
                                index_input.press('Enter')
                                time.sleep(2)  # 조회 대기
                            else:
                                if VERBOSE:
                                    print(f"  지수명 입력 스킵: 이미 올바른 값")
                        else:
                            print(f"  경고: 지수명 입력 필드를 찾을 수 없습니다")
                            continue
                        
                        # 테이블이 나타날 때까지 대기
                        try:
                            page.wait_for_selector('.CI-GRID-MAIN-WRAPPER tbody tr', timeout=15000)
                        except PlaywrightTimeoutError:
                            # 타임아웃이어도 데이터가 있을 수 있음
                            pass
                        
                        # 데이터 추출
                        stock_data = extract_stock_data_from_table(page, date_str, index_save_name)
                        
                        stock_count = len(stock_data)
                        if stock_count < min_stocks:
                            print(f"  경고: 종목 수 {stock_count}개(<{min_stocks})")
                            if retry < max_retries:
                                continue
                        else:
                            print(f"  종목 수 확인: {stock_count}개")
                            stock_data_all = stock_data
                            success = True
                            break
                        
                    except Exception as e:
                        print(f"  오류 발생: {e}")
                        if VERBOSE:
                            import traceback
                            traceback.print_exc()
                        if retry < max_retries:
                            continue
                    
                    # 재시도 전 짧은 대기
                    if retry < max_retries:
                        time.sleep(1)
                
                if success and stock_data_all:
                    all_results.extend(stock_data_all)
                    print(f"  수집 완료: {len(stock_data_all)}개 종목")
                else:
                    print(f"  경고: 데이터 수집 실패")
                
                # 다음 날짜 처리를 위한 대기
                time.sleep(0.5)
            
        finally:
            browser.close()
    
    return all_results, detected_api_info

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", dest="start_date", help="시작일(YYYY-MM-DD)")
    parser.add_argument("--end-date", dest="end_date", help="종료일(YYYY-MM-DD)")
    parser.add_argument("--index", dest="index", choices=["KRX300", "KOSDAQ150", "KOSPI200"], 
                        default="KOSPI200", help="지수명 선택 (KRX300, KOSDAQ150, KOSPI200)")
    parser.add_argument("--headless", action="store_true", default=True, help="Headless 모드 (기본값: True)")
    parser.add_argument("--detect-api", action="store_true", help="API 엔드포인트 감지 모드 (데이터 수집 안 함)")
    parser.add_argument("--verbose", action="store_true", help="상세 로그 출력")
    args = parser.parse_args()
    
    if args.verbose:
        VERBOSE = True
    
    # 엑셀 파일에서 rebalancing_date 읽기
    df = pd.read_excel('excel_data/expiration_rebalancing_dates_jun_dec.xlsx')
    df['rebalancing_date'] = pd.to_datetime(df['rebalancing_date'])
    
    # 날짜 필터링
    start_input = args.start_date
    end_input = args.end_date
    if not start_input:
        start_input = input("시작일을 입력하세요(YYYY-MM-DD, 기본값 2004-01-02): ").strip() or "2004-01-02"
    if end_input is None:
        end_input = input("종료일을 입력하세요(YYYY-MM-DD, 공백 입력 시 전체): ").strip()
        if end_input == "":
            end_input = None
    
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
    
    df = df_filtered
    
    # 선택된 지수 정보 가져오기
    selected_index = args.index
    index_info = INDEX_MAPPING[selected_index]
    index_input_name = index_info["input_name"]
    index_save_name = index_info["save_name"]
    min_stocks = index_info["min_stocks"]
    max_stocks = index_info["max_stocks"]
    
    print(f"선택된 지수: {selected_index} ({index_input_name})")
    
    if args.detect_api:
        print("\n[API 감지 모드] 실제 API 엔드포인트를 감지합니다...")
    
    # Playwright로 데이터 수집
    all_results, detected_api_info = scrape_krx_with_playwright(
        df, index_input_name, index_save_name, min_stocks, max_stocks, 
        detect_api=args.detect_api
    )
    
    # API 감지 모드에서는 여기서 종료
    if args.detect_api:
        print("\n[API 감지 완료]")
        if detected_api_info:
            print("\n감지된 API 정보를 scrape_krx_constituents_api.py에 반영하세요.")
        exit()
    
    # 결과 저장
    if all_results:
        result_df = pd.DataFrame(all_results)
        result_df = result_df[['date', 'index_name', 'stock_code', 'stock_name']]
        
        print(f"\n{'='*80}")
        print(f"전처리 완료 - 수집된 데이터:")
        print(f"{'='*80}")
        print(f"총 {len(result_df)}개의 종목 데이터")
        print(f"\n날짜별 데이터 수:")
        date_counts = result_df.groupby('date').size().reset_index(name='count')
        print(date_counts)
        
        # 엑셀 파일로 저장
        output_file = 'excel_data/krx_constituents_data.xlsx'
        
        try:
            existing_df = pd.read_excel(output_file)
            combined_df = pd.concat([existing_df, result_df], ignore_index=True)
            combined_df = combined_df.drop_duplicates(subset=['date', 'stock_code'], keep='last')
            combined_df = combined_df.sort_values(['date', 'stock_code']).reset_index(drop=True)
            
            print(f"\n기존 데이터: {len(existing_df)}개")
            print(f"새 데이터: {len(result_df)}개")
            print(f"병합 후 (중복 제거): {len(combined_df)}개")
            
            result_df = combined_df
        except FileNotFoundError:
            print(f"\n새 파일 생성")
        except Exception as e:
            print(f"\n기존 파일 읽기 오류: {e} - 새 파일로 저장합니다.")
        
        result_df.to_excel(output_file, index=False, engine='openpyxl')
        print(f"\n결과가 '{output_file}'에 저장되었습니다. (총 {len(result_df)}개 데이터)")
    else:
        print("\n수집된 데이터가 없습니다.")

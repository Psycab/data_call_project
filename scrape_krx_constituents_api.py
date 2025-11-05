import pandas as pd
import requests
import json
import time
import datetime
import argparse
from typing import List, Dict, Optional

# 출력 제어 플래그
VERBOSE = False

def set_verbose(value: bool):
    global VERBOSE
    VERBOSE = value

# 지수명 매핑 설정
INDEX_MAPPING = {
    "KRX300": {
        "input_name": "KRX 300",
        "save_name": "KRX300",
        "min_stocks": 290,
        "max_stocks": 300,
        "index_code": "KRX300"  # 실제 API에서 사용하는 코드
    },
    "KOSDAQ150": {
        "input_name": "코스닥150",
        "save_name": "KOSDAQ150",
        "min_stocks": 140,
        "max_stocks": 150,
        "index_code": "KOSDAQ150"
    },
    "KOSPI200": {
        "input_name": "코스피 200",
        "save_name": "KOSPI200",
        "min_stocks": 190,
        "max_stocks": 200,
        "index_code": "KOSPI200"
    }
}

def get_index_code_mapping():
    """지수명과 실제 API 코드 매핑"""
    # KRX 사이트에서 사용하는 실제 지수 코드
    # 필요시 실제 사이트에서 확인 후 수정 필요
    return {
        "코스피 200": "1001",
        "코스닥150": "2001", 
        "KRX 300": "3001"
    }

def fetch_krx_data_api(date_str: str, index_code: str, session: requests.Session) -> Optional[List[Dict]]:
    """
    KRX API를 직접 호출하여 지수 구성종목 데이터를 가져옵니다.
    
    Args:
        date_str: 조회일자 (YYYYMMDD)
        index_code: 지수 코드
        session: requests 세션 객체
        
    Returns:
        종목 데이터 리스트 또는 None
    """
    # KRX 데이터 API 엔드포인트
    # 실제 엔드포인트는 브라우저 개발자 도구에서 확인 필요
    base_url = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
    
    # 세션 쿠키 설정 (필요시)
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'Referer': 'https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201010106',
        'Origin': 'https://data.krx.co.kr',
        'X-Requested-With': 'XMLHttpRequest'
    }
    
    # 요청 파라미터 (실제 사이트 구조에 맞게 수정 필요)
    params = {
        'bld': 'dbms/MDC/STAT/standard/MDCSTAT01501',
        'trdDd': date_str,
        'idxIndMidclssCd': index_code,
        'share': '1',
        'money': '1'
    }
    
    try:
        response = session.post(base_url, headers=headers, data=params, timeout=30)
        response.raise_for_status()
        
        # JSON 응답 파싱
        data = response.json()
        
        if VERBOSE:
            print(f"  API 응답 받음: {len(data.get('OutBlock_1', []))}개 항목")
        
        # 데이터 추출 및 변환
        stock_data = []
        if 'OutBlock_1' in data:
            for item in data['OutBlock_1']:
                stock_code = str(item.get('ISU_SRT_CD', '')).strip()
                stock_name = str(item.get('ISU_ABBRV', '')).strip()
                
                if stock_code and stock_name and stock_code.isdigit():
                    stock_data.append({
                        'stock_code': stock_code,
                        'stock_name': stock_name
                    })
        
        return stock_data if stock_data else None
        
    except requests.exceptions.RequestException as e:
        print(f"  API 호출 오류: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"  JSON 파싱 오류: {e}")
        return None
    except Exception as e:
        print(f"  예상치 못한 오류: {e}")
        return None

def fetch_krx_data_with_otp(date_str: str, index_input_name: str, session: requests.Session) -> Optional[List[Dict]]:
    """
    KRX 2단계 프로세스: OTP 생성 → 데이터 다운로드
    """
    main_url = "https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201010106"
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7',
    }
    
    try:
        # 메인 페이지 접속하여 쿠키 받기
        session.get(main_url, headers=headers, timeout=30)
        time.sleep(1)
        
        # 지수 코드 매핑
        index_code_map = {
            "코스피 200": "1001",
            "코스닥150": "2001",
            "KRX 300": "3001"
        }
        index_code = index_code_map.get(index_input_name, "")
        
        # 1단계: OTP 생성 요청
        otp_generate_url = "https://data.krx.co.kr/comm/bldAttendant/generate.cmd"
        
        # OTP 생성 파라미터 (실제 사이트 구조에 맞게 수정 필요)
        otp_params = {
            'bld': 'dbms/MDC/STAT/standard/MDCSTAT01501',
            'trdDd': date_str,
            'idxIndMidclssCd': index_code if index_code else index_input_name,
            'name': 'form',
            'locale': 'ko_KR'
        }
        
        otp_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'Referer': main_url,
            'Origin': 'https://data.krx.co.kr',
            'X-Requested-With': 'XMLHttpRequest'
        }
        
        # 1단계: OTP 생성 요청
        if VERBOSE:
            print(f"  [1단계] OTP 생성 요청 중... (generate.cmd)")
        
        otp_response = session.post(otp_generate_url, headers=otp_headers, data=otp_params, timeout=30)
        otp_response.raise_for_status()
        
        # OTP 응답 확인 (JSON 또는 텍스트 형식)
        otp_result = None
        try:
            otp_result = otp_response.json()
        except:
            otp_result = otp_response.text
        
        # OTP 추출 (응답 형식에 따라 다를 수 있음)
        otp = None
        if isinstance(otp_result, dict):
            otp = otp_result.get('OTP') or otp_result.get('otp') or otp_result.get('code') or otp_result.get('OUT_COND_OPT_CD') or otp_result.get('result')
        elif isinstance(otp_result, str):
            otp = otp_result.strip()
        
        if not otp:
            if VERBOSE:
                print(f"  OTP 응답: {otp_result}")
                print(f"  OTP 추출 실패, 대안 방법 시도")
            # OTP가 없는 경우 직접 데이터 요청 시도
            return fetch_krx_data_alternative(date_str, index_input_name, session)
        
        if VERBOSE:
            print(f"  OTP 발급 완료: {otp[:20]}...")
        
        # 2단계: OTP를 사용하여 데이터 다운로드 요청
        if VERBOSE:
            print(f"  [2단계] 데이터 다운로드 요청 중...")
        
        download_url = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
        
        download_params = {
            'bld': 'dbms/MDC/STAT/standard/MDCSTAT01501',
            'trdDd': date_str,
            'idxIndMidclssCd': index_code if index_code else index_input_name,
            'name': 'form',
            'locale': 'ko_KR',
            'isuCd': '',  # 필요시 추가
            'isuCd2': '',  # 필요시 추가
            'codeNmis': '',  # 필요시 추가
            'strtDd': date_str,
            'endDd': date_str,
            'share': '1',
            'money': '1',
            'csvxls_isNo': 'false',
            'OTP': otp  # 발급받은 OTP
        }
        
        download_response = session.post(download_url, headers=otp_headers, data=download_params, timeout=30)
        download_response.raise_for_status()
        
        result = download_response.json()
        
        if VERBOSE:
            print(f"  데이터 응답 키: {list(result.keys()) if isinstance(result, dict) else '리스트'}")
        
        # 데이터 추출
        stock_data = []
        if isinstance(result, dict):
            if 'OutBlock_1' in result:
                for item in result['OutBlock_1']:
                    stock_code = str(item.get('ISU_SRT_CD', item.get('종목코드', item.get('CODE', '')))).strip()
                    stock_name = str(item.get('ISU_ABBRV', item.get('종목명', item.get('NAME', '')))).strip()
                    
                    if stock_code and stock_name and stock_code.isdigit():
                        stock_data.append({
                            'stock_code': stock_code,
                            'stock_name': stock_name
                        })
            elif 'data' in result or 'items' in result:
                items = result.get('data') or result.get('items', [])
                for item in items if isinstance(items, list) else []:
                    if isinstance(item, dict):
                        stock_code = str(item.get('ISU_SRT_CD', item.get('종목코드', item.get('code', '')))).strip()
                        stock_name = str(item.get('ISU_ABBRV', item.get('종목명', item.get('name', '')))).strip()
                        
                        if stock_code and stock_name and stock_code.isdigit():
                            stock_data.append({
                                'stock_code': stock_code,
                                'stock_name': stock_name
                            })
        
        if stock_data:
            print(f"  ✓ 성공: {len(stock_data)}개 종목 수집")
            return stock_data
        else:
            if VERBOSE:
                print(f"  데이터 없음, 응답: {str(result)[:200]}")
            return None
        
    except requests.exceptions.RequestException as e:
        print(f"  API 호출 오류: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"  JSON 파싱 오류: {e}")
        return None
    except Exception as e:
        print(f"  예상치 못한 오류: {e}")
        if VERBOSE:
            import traceback
            traceback.print_exc()
        return None

def fetch_krx_data_alternative(date_str: str, index_input_name: str, session: requests.Session) -> Optional[List[Dict]]:
    """
    대안 방법: 쿠키를 받은 후 API 호출
    여러 가능한 API 엔드포인트와 파라미터 조합을 시도
    """
    # 1단계: 메인 페이지에 접속하여 쿠키 받기
    main_url = "https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201010106"
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7',
    }
    
    try:
        # 메인 페이지 접속
        session.get(main_url, headers=headers, timeout=30)
        time.sleep(1)
        
        # 지수 코드 매핑 (실제 코드 확인 필요)
        index_code_map = {
            "코스피 200": "1001",
            "코스닥150": "2001",
            "KRX 300": "3001"
        }
        index_code = index_code_map.get(index_input_name, "")
        
        # 가능한 API 엔드포인트 목록
        api_endpoints = [
            "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd",
            "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd",
        ]
        
        # 가능한 파라미터 조합들
        param_combinations = [
            {
                'bld': 'dbms/MDC/STAT/standard/MDCSTAT01501',
                'trdDd': date_str,
                'idxIndMidclssCd': index_code if index_code else index_input_name,
            },
            {
                'bld': 'dbms/MDC/STAT/standard/MDCSTAT01501',
                'trdDd': date_str,
                'idxIndMidclssCd': index_input_name,
                'share': '1',
                'money': '1'
            },
            {
                'bld': 'dbms/MDC/STAT/standard/MDCSTAT01501',
                'trdDd': date_str,
                'isuCd': index_code if index_code else index_input_name,
            },
        ]
        
        api_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'Referer': main_url,
            'Origin': 'https://data.krx.co.kr',
            'X-Requested-With': 'XMLHttpRequest'
        }
        
        # 각 조합을 시도
        for api_url in api_endpoints:
            for params in param_combinations:
                try:
                    if VERBOSE:
                        print(f"  API 시도: {api_url}, 파라미터: {params}")
                    
                    response = session.post(api_url, headers=api_headers, data=params, timeout=30)
                    response.raise_for_status()
                    
                    result = response.json()
                    
                    if VERBOSE:
                        print(f"  응답 키: {list(result.keys()) if isinstance(result, dict) else '리스트'}")
                        print(f"  응답 샘플: {str(result)[:200]}")
                    
                    stock_data = []
                    
                    # 다양한 응답 형식 처리
                    if isinstance(result, dict):
                        # OutBlock_1 형식
                        if 'OutBlock_1' in result:
                            for item in result['OutBlock_1']:
                                stock_code = str(item.get('ISU_SRT_CD', item.get('종목코드', item.get('CODE', '')))).strip()
                                stock_name = str(item.get('ISU_ABBRV', item.get('종목명', item.get('NAME', '')))).strip()
                                
                                if stock_code and stock_name and stock_code.isdigit():
                                    stock_data.append({
                                        'stock_code': stock_code,
                                        'stock_name': stock_name
                                    })
                        # 다른 키 형태
                        elif any(key in result for key in ['data', 'items', 'list', 'result']):
                            items = result.get('data') or result.get('items') or result.get('list') or result.get('result', [])
                            for item in items if isinstance(items, list) else []:
                                if isinstance(item, dict):
                                    stock_code = str(item.get('ISU_SRT_CD', item.get('종목코드', item.get('code', '')))).strip()
                                    stock_name = str(item.get('ISU_ABBRV', item.get('종목명', item.get('name', '')))).strip()
                                    
                                    if stock_code and stock_name and stock_code.isdigit():
                                        stock_data.append({
                                            'stock_code': stock_code,
                                            'stock_name': stock_name
                                        })
                    
                    elif isinstance(result, list):
                        # 리스트 형태로 직접 반환되는 경우
                        for item in result:
                            if isinstance(item, dict):
                                stock_code = str(item.get('ISU_SRT_CD', item.get('종목코드', item.get('code', '')))).strip()
                                stock_name = str(item.get('ISU_ABBRV', item.get('종목명', item.get('name', '')))).strip()
                                
                                if stock_code and stock_name and stock_code.isdigit():
                                    stock_data.append({
                                        'stock_code': stock_code,
                                        'stock_name': stock_name
                                    })
                    
                    # 데이터가 있으면 반환
                    if stock_data:
                        print(f"  ✓ API 성공: {len(stock_data)}개 종목 수집")
                        return stock_data
                        
                except requests.exceptions.RequestException as e:
                    if VERBOSE:
                        print(f"  API 요청 실패: {e}")
                    continue
                except json.JSONDecodeError as e:
                    if VERBOSE:
                        print(f"  JSON 파싱 실패: {e}")
                    continue
                except Exception as e:
                    if VERBOSE:
                        print(f"  기타 오류: {e}")
                    continue
        
        return None
        
    except Exception as e:
        print(f"  대안 방법 오류: {e}")
        if VERBOSE:
            import traceback
            traceback.print_exc()
        return None

def analyze_krx_api():
    """
    KRX API 구조를 분석하는 헬퍼 함수
    실제 사용 시 브라우저 개발자 도구에서 확인한 정보를 바탕으로 수정 필요
    """
    print("\n=== KRX API 분석 가이드 ===")
    print("1. 브라우저에서 https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201010106 접속")
    print("2. F12 개발자 도구 열기")
    print("3. Network 탭 선택")
    print("4. 지수명과 날짜 입력 후 조회 버튼 클릭")
    print("5. Network 탭에서 'getJsonData.cmd' 또는 유사한 API 요청 찾기")
    print("6. 해당 요청의 Headers와 Payload 확인")
    print("7. 확인한 정보를 위 함수들에 반영\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", dest="start_date", help="시작일(YYYY-MM-DD)")
    parser.add_argument("--end-date", dest="end_date", help="종료일(YYYY-MM-DD)")
    parser.add_argument("--index", dest="index", choices=["KRX300", "KOSDAQ150", "KOSPI200"], 
                        default="KOSPI200", help="지수명 선택 (KRX300, KOSDAQ150, KOSPI200)")
    parser.add_argument("--analyze", action="store_true", help="API 분석 가이드 출력")
    parser.add_argument("--verbose", action="store_true", help="상세 로그 출력")
    args = parser.parse_args()
    
    if args.verbose:
        set_verbose(True)
    
    if args.analyze:
        analyze_krx_api()
        exit()
    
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
    print("\n[주의] 이 스크립트는 API 직접 호출 방식을 사용합니다.")
    print("실제 API 엔드포인트와 파라미터는 브라우저 개발자 도구에서 확인이 필요합니다.")
    print("현재 코드는 기본 구조만 제공하며, 실제 동작을 위해서는 수정이 필요할 수 있습니다.\n")
    
    # requests 세션 생성
    session = requests.Session()
    all_results = []
    
    total_count = len(df)
    for pos, row in df.reset_index(drop=True).iterrows():
        rebalancing_date = row['rebalancing_date']
        
        if isinstance(rebalancing_date, datetime.date):
            date_str = rebalancing_date.strftime('%Y%m%d')
        elif isinstance(rebalancing_date, pd.Timestamp):
            date_str = rebalancing_date.strftime('%Y%m%d')
        else:
            date_str = str(rebalancing_date).replace('-', '')[:8]
        
        print(f"\n[{pos+1}/{total_count}] 처리 중: {date_str}")
        
        # API 호출 시도 (OTP 방식 먼저 시도)
        stock_data_raw = fetch_krx_data_with_otp(date_str, index_input_name, session)
        
        # OTP 방식 실패 시 기존 방식 시도
        if not stock_data_raw:
            stock_data_raw = fetch_krx_data_alternative(date_str, index_input_name, session)
        
        if not stock_data_raw:
            print(f"  경고: 데이터를 가져오지 못했습니다.")
            continue
        
        # 결과 포맷팅
        stock_data_formatted = []
        for item in stock_data_raw:
            stock_data_formatted.append({
                'date': date_str,
                'index_name': index_save_name,
                'stock_code': item['stock_code'],
                'stock_name': item['stock_name']
            })
        
        stock_count = len(stock_data_formatted)
        if stock_count < min_stocks:
            print(f"  경고: 종목 수 {stock_count}개(<{min_stocks})")
        else:
            print(f"  종목 수 확인: {stock_count}개")
        
        all_results.extend(stock_data_formatted)
        
        # 요청 간 딜레이 (서버 부하 방지)
        time.sleep(0.5)
    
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
        print("\n실제 API 엔드포인트와 파라미터 확인이 필요합니다.")
        print("브라우저 개발자 도구(F12) > Network 탭에서 실제 요청을 확인하세요.")
        analyze_krx_api()


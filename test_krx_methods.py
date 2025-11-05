"""
KRX 지수 구성종목 데이터 수집 방법 비교 테스트 스크립트

두 가지 방법을 비교 테스트합니다:
1. Playwright 방식 (브라우저 자동화)
2. API 직접 호출 방식 (HTTP 요청)
"""

import pandas as pd
import time
import datetime
import argparse
from scrape_krx_constituents_playwright import scrape_krx_with_playwright, INDEX_MAPPING as PW_INDEX_MAPPING
from scrape_krx_constituents_api import fetch_krx_data_alternative, set_verbose as set_api_verbose
import requests

def test_both_methods(date_str: str, index: str, test_api: bool = True, test_playwright: bool = True):
    """
    두 방법을 모두 테스트합니다.
    """
    print(f"\n{'='*80}")
    print(f"테스트: 날짜={date_str}, 지수={index}")
    print(f"{'='*80}\n")
    
    index_info = PW_INDEX_MAPPING[index]
    index_input_name = index_info["input_name"]
    index_save_name = index_info["save_name"]
    
    results = {}
    
    # API 방식 테스트
    if test_api:
        print("\n[방법 1] API 직접 호출 방식 테스트")
        print("-" * 80)
        try:
            session = requests.Session()
            set_api_verbose(True)
            
            start_time = time.time()
            api_result = fetch_krx_data_alternative(date_str, index_input_name, session)
            api_time = time.time() - start_time
            
            if api_result:
                results['api'] = {
                    'success': True,
                    'count': len(api_result),
                    'time': api_time,
                    'data': api_result[:5]  # 샘플 데이터
                }
                print(f"  ✓ 성공: {len(api_result)}개 종목 수집 ({api_time:.2f}초)")
                print(f"  샘플: {api_result[:3]}")
            else:
                results['api'] = {
                    'success': False,
                    'count': 0,
                    'time': api_time,
                    'data': []
                }
                print(f"  ✗ 실패: 데이터를 가져오지 못했습니다 ({api_time:.2f}초)")
        except Exception as e:
            results['api'] = {
                'success': False,
                'count': 0,
                'time': 0,
                'error': str(e)
            }
            print(f"  ✗ 오류: {e}")
    
    # Playwright 방식 테스트
    if test_playwright:
        print("\n[방법 2] Playwright 방식 테스트")
        print("-" * 80)
        try:
            # 테스트용 데이터프레임 생성
            test_df = pd.DataFrame({
                'rebalancing_date': [pd.to_datetime(date_str, format='%Y%m%d')]
            })
            
            start_time = time.time()
            pw_result, _ = scrape_krx_with_playwright(
                test_df, index_input_name, index_save_name, 
                index_info["min_stocks"], index_info["max_stocks"],
                detect_api=False
            )
            pw_time = time.time() - start_time
            
            if pw_result:
                results['playwright'] = {
                    'success': True,
                    'count': len(pw_result),
                    'time': pw_time,
                    'data': pw_result[:5]  # 샘플 데이터
                }
                print(f"  ✓ 성공: {len(pw_result)}개 종목 수집 ({pw_time:.2f}초)")
                print(f"  샘플: {pw_result[:3]}")
            else:
                results['playwright'] = {
                    'success': False,
                    'count': 0,
                    'time': pw_time,
                    'data': []
                }
                print(f"  ✗ 실패: 데이터를 가져오지 못했습니다 ({pw_time:.2f}초)")
        except Exception as e:
            results['playwright'] = {
                'success': False,
                'count': 0,
                'time': 0,
                'error': str(e)
            }
            print(f"  ✗ 오류: {e}")
            import traceback
            traceback.print_exc()
    
    # 결과 비교
    print(f"\n{'='*80}")
    print("결과 비교")
    print(f"{'='*80}")
    
    if 'api' in results:
        api_r = results['api']
        print(f"\nAPI 방식:")
        print(f"  성공: {'✓' if api_r['success'] else '✗'}")
        print(f"  종목 수: {api_r['count']}개")
        print(f"  소요 시간: {api_r['time']:.2f}초")
        if not api_r['success'] and 'error' in api_r:
            print(f"  오류: {api_r['error']}")
    
    if 'playwright' in results:
        pw_r = results['playwright']
        print(f"\nPlaywright 방식:")
        print(f"  성공: {'✓' if pw_r['success'] else '✗'}")
        print(f"  종목 수: {pw_r['count']}개")
        print(f"  소요 시간: {pw_r['time']:.2f}초")
        if not pw_r['success'] and 'error' in pw_r:
            print(f"  오류: {pw_r['error']}")
    
    # 추천 방식
    print(f"\n{'='*80}")
    print("추천")
    print(f"{'='*80}")
    
    api_success = results.get('api', {}).get('success', False)
    pw_success = results.get('playwright', {}).get('success', False)
    
    if api_success and pw_success:
        api_time = results['api']['time']
        pw_time = results['playwright']['time']
        if api_time < pw_time:
            print("  → API 방식이 더 빠릅니다. API 방식을 권장합니다.")
        else:
            print("  → Playwright 방식이 더 안정적입니다. Playwright 방식을 권장합니다.")
    elif api_success:
        print("  → API 방식이 성공했습니다. API 방식을 사용하세요.")
    elif pw_success:
        print("  → Playwright 방식이 성공했습니다. Playwright 방식을 사용하세요.")
    else:
        print("  → 두 방법 모두 실패했습니다. API 엔드포인트 확인이 필요합니다.")
        print("    Playwright의 --detect-api 옵션으로 API 엔드포인트를 감지해보세요.")
    
    return results

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="KRX 데이터 수집 방법 비교 테스트")
    parser.add_argument("--date", dest="test_date", help="테스트 날짜 (YYYYMMDD, 예: 20241201)")
    parser.add_argument("--index", dest="index", choices=["KRX300", "KOSDAQ150", "KOSPI200"], 
                        default="KOSPI200", help="지수명 선택")
    parser.add_argument("--api-only", action="store_true", help="API 방식만 테스트")
    parser.add_argument("--playwright-only", action="store_true", help="Playwright 방식만 테스트")
    args = parser.parse_args()
    
    # 테스트 날짜 설정
    if args.test_date:
        date_str = args.test_date.replace('-', '')[:8]
    else:
        # 최근 날짜 사용
        from datetime import datetime, timedelta
        yesterday = datetime.now() - timedelta(days=1)
        date_str = yesterday.strftime('%Y%m%d')
        print(f"테스트 날짜를 지정하지 않아 어제 날짜를 사용합니다: {date_str}")
    
    test_api = not args.playwright_only
    test_playwright = not args.api_only
    
    results = test_both_methods(date_str, args.index, test_api, test_playwright)



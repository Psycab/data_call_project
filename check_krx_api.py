"""KRX API 실제 요청 확인 스크립트"""
import requests
from bs4 import BeautifulSoup

def check_krx_api_structure():
    """
    KRX 사이트의 실제 API 구조를 확인합니다.
    """
    session = requests.Session()
    
    # 메인 페이지 접속
    main_url = "https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201010106"
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7',
    }
    
    try:
        response = session.get(main_url, headers=headers, timeout=30)
        response.raise_for_status()
        
        print("=" * 80)
        print("KRX 사이트 분석")
        print("=" * 80)
        print("\n[메인 페이지 접속 성공]")
        print(f"상태 코드: {response.status_code}")
        print(f"쿠키: {dict(session.cookies)}")
        
        # 페이지에서 form이나 API 엔드포인트 찾기
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # form 태그 찾기
        forms = soup.find_all('form')
        print(f"\n[찾은 Form 개수: {len(forms)}]")
        for i, form in enumerate(forms):
            print(f"\nForm {i+1}:")
            print(f"  action: {form.get('action', 'N/A')}")
            print(f"  method: {form.get('method', 'N/A')}")
            inputs = form.find_all(['input', 'select'])
            for inp in inputs[:5]:  # 처음 5개만
                print(f"    {inp.get('name', 'N/A')}: {inp.get('value', 'N/A')}")
        
        # 스크립트에서 API 엔드포인트 찾기
        scripts = soup.find_all('script')
        print(f"\n[찾은 Script 개수: {len(scripts)}]")
        for script in scripts:
            text = script.string or ""
            if 'generate' in text.lower() or 'getJsonData' in text.lower() or 'otp' in text.lower():
                print(f"\n  관련 스크립트 발견:")
                print(f"    {text[:200]}...")
        
        print("\n" + "=" * 80)
        print("권장 사항:")
        print("1. 브라우저 개발자 도구(F12) > Network 탭에서 실제 요청 확인")
        print("2. generate.cmd와 getJsonData.cmd 요청의 파라미터 확인")
        print("3. 확인된 파라미터를 scrape_krx_constituents_api.py에 반영")
        print("=" * 80)
        
    except Exception as e:
        print(f"오류: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    check_krx_api_structure()



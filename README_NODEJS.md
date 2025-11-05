# KRX 지수 구성종목 데이터 수집 도구 (Node.js)

Python으로 수집이 어려운 경우를 위해 Node.js + Puppeteer로 작성된 버전입니다.

## 설치 방법

```bash
# Node.js가 설치되어 있어야 합니다 (v14 이상 권장)
# https://nodejs.org/

# 패키지 설치
npm install
```

## 사용 방법

```bash
# 기본 실행 (KOSPI200, 날짜 입력받음)
npm start

# 또는 직접 실행
node scrape_krx_constituents.js

# 명령행 인자 사용
node scrape_krx_constituents.js --index KRX300 --start-date 2024-12-01 --end-date 2024-12-31
```

## 명령행 옵션

- `--index`: 지수명 선택 (KRX300, KOSDAQ150, KOSPI200) - 기본값: KOSPI200
- `--start-date`: 시작일 (YYYY-MM-DD 형식)
- `--end-date`: 종료일 (YYYY-MM-DD 형식, 생략 시 전체)

## 예시

```bash
# KRX300 데이터 수집 (2024-12-01부터 2024-12-31까지)
node scrape_krx_constituents.js --index KRX300 --start-date 2024-12-01 --end-date 2024-12-31

# 코스닥150 데이터 수집 (전체 기간)
node scrape_krx_constituents.js --index KOSDAQ150 --start-date 2004-01-02
```

## 출력 파일

- `excel_data/krx_constituents_data.xlsx`: 수집된 데이터가 저장됩니다.
- 기존 파일이 있으면 병합하고 중복을 제거합니다.

## 주요 개선 사항 (Python 대비)

1. **더 빠른 실행 속도**: Puppeteer의 네이티브 브라우저 제어로 Python보다 빠름
2. **더 안정적인 스크롤 처리**: JavaScript 네이티브 실행으로 가상 스크롤 처리 개선
3. **더 적은 대기 시간**: 스크롤 대기 시간 0.5초 → 0.2초로 단축
4. **더 적은 스크롤 시도**: 최대 50번 → 30번으로 감소

## 필요한 파일

- `excel_data/expiration_rebalancing_dates_jun_dec.xlsx`: 날짜 데이터가 포함된 Excel 파일



import pandas as pd

# 엑셀 파일 읽기
df = pd.read_excel('excel_data/kospi200_timeseries.xlsx')

# 날짜 컬럼을 datetime 형식으로 변환
df['date'] = pd.to_datetime(df['date'])

# 날짜를 인덱스로 설정
df = df.set_index('date')

# 엑셀에 존재하는 모든 날짜를 set으로 저장
available_dates = set(df.index.date)

# 각 월별로 두 번째 목요일 찾기
results = []

# 년도와 월별로 그룹화
for year in df.index.year.unique():
    for month in range(1, 13):
        # 해당 년도/월에 원본 데이터가 실제로 있는지 확인
        month_data = df[(df.index.year == year) & (df.index.month == month)]
        if len(month_data) == 0:
            # 원본 데이터에 해당 월 데이터가 없으면 스킵
            continue
        
        # 해당 월의 첫 번째 날
        first_day = pd.Timestamp(year, month, 1)
        
        # 해당 월의 모든 목요일 찾기 (달력 기준)
        thursdays = []
        
        # 해당 월의 마지막 날
        if month == 12:
            last_day = pd.Timestamp(year + 1, 1, 1) - pd.Timedelta(days=1)
        else:
            last_day = pd.Timestamp(year, month + 1, 1) - pd.Timedelta(days=1)
        
        # 해당 월의 모든 날짜를 확인하면서 목요일 찾기
        current = first_day
        while current <= last_day:
            if current.weekday() == 3:  # 3 = 목요일
                thursdays.append(current)
            current += pd.Timedelta(days=1)
        
        # 두 번째 목요일 선택 (달력 기준)
        if len(thursdays) >= 2:
            calendar_second_thursday = thursdays[1]
            
            # 만기일이 공휴일인 경우 처리: 순차적으로 앞당김 (전 영업일로 변경)
            expiration_date_dt = calendar_second_thursday
            
            # 만기일이 엑셀에 없으면 (공휴일이면) 앞당김
            if expiration_date_dt.date() not in available_dates:
                # 순차적으로 앞당김 (전 영업일로 변경, 최대 10일까지)
                found_available = False
                for i in range(1, 10):
                    check_date = expiration_date_dt - pd.Timedelta(days=i)
                    if check_date.weekday() < 5 and check_date.date() in available_dates:  # 월~금 (0~4)
                        expiration_date_dt = check_date
                        found_available = True
                        break
                
                # 앞당김 후에도 원본에 없으면 (원본 데이터 범위 밖) 스킵
                if not found_available:
                    continue
            
            expiration_date = expiration_date_dt.date()
            
            # expiration_date가 원본에 있는 경우에만 처리
            if expiration_date not in available_dates:
                continue
            
            # 다음 영업일 찾기 (rebalancing_date)
            rebalancing_date = None
            max_search_days = 10  # 최대 10일까지 검색
            
            for i in range(1, max_search_days):
                check_date = expiration_date_dt + pd.Timedelta(days=i)
                if check_date.weekday() < 5 and check_date.date() in available_dates:  # 월~금 (0~4)
                    rebalancing_date = check_date.date()
                    break
            
            results.append({
                'expiration_date': expiration_date,
                'rebalancing_date': rebalancing_date
            })

# 결과 데이터프레임 생성
result_df = pd.DataFrame(results)

# 결과 저장
result_df.to_excel('excel_data/expiration_rebalancing_dates.xlsx', 
                   index=False, 
                   engine='openpyxl')

print("결과가 생성되었습니다:")
print(result_df.head(20))
print(f"\n총 {len(result_df)}개의 기간이 추출되었습니다.")
print("\n파일이 'excel_data/expiration_rebalancing_dates.xlsx'에 저장되었습니다.")

# 6월, 12월 날짜만 추출
# expiration_date를 datetime으로 변환하여 월 추출
result_df_with_month = result_df.copy()
result_df_with_month['month'] = pd.to_datetime(result_df_with_month['expiration_date']).dt.month

june_december_df = result_df_with_month[result_df_with_month['month'].isin([6, 12])]
june_december_df = june_december_df[['expiration_date', 'rebalancing_date']]  # month 컬럼 제거

# 6월, 12월 결과 저장
june_december_df.to_excel('excel_data/expiration_rebalancing_dates_jun_dec.xlsx',
                          index=False,
                          engine='openpyxl')

print("\n" + "=" * 80)
print("6월, 12월 데이터 추출 완료:")
print(june_december_df)
print(f"\n총 {len(june_december_df)}개의 6월/12월 기간이 추출되었습니다.")
print("\n파일이 'excel_data/expiration_rebalancing_dates_jun_dec.xlsx'에 저장되었습니다.")

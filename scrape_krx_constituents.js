const puppeteer = require('puppeteer');
const ExcelJS = require('exceljs');
const fs = require('fs');
const path = require('path');

// 헬퍼 함수: 대기 시간
function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

// 헬퍼 함수: 랜덤 대기 시간 (사람처럼 보이게)
function randomSleep(min, max) {
    const delay = Math.floor(Math.random() * (max - min + 1)) + min;
    return sleep(delay);
}

// 헬퍼 함수: 실제 마우스 움직임 시뮬레이션
async function humanMoveMouse(page, fromX, fromY, toX, toY, steps = 10) {
    const stepX = (toX - fromX) / steps;
    const stepY = (toY - fromY) / steps;
    
    for (let i = 0; i <= steps; i++) {
        const x = fromX + stepX * i;
        const y = fromY + stepY * i;
        await page.mouse.move(x, y);
        await sleep(Math.random() * 5 + 2); // 랜덤 지연
    }
}

// 지수명 매핑 설정
const INDEX_MAPPING = {
    "KRX300": { inputName: "KRX 300", saveName: "KRX300", minStocks: 290, maxStocks: 300 },
    "KOSDAQ150": { inputName: "코스닥 150", saveName: "KOSDAQ150", minStocks: 140, maxStocks: 150 },
    "KOSPI200": { inputName: "코스피 200", saveName: "KOSPI200", minStocks: 190, maxStocks: 200 }
};

// 날짜 형식 변환 (YYYY-MM-DD -> YYYYMMDD)
function formatDate(date) {
    const d = new Date(date);
    const year = d.getFullYear();
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${year}${month}${day}`;
}


// 가상 스크롤로 모든 데이터 로드 - CI-FREEZE-SCROLLER의 scrollTop 직접 조작
async function scrollToLoadAllData(page, minStocks, maxStocks) {
    console.log('  가상 스크롤 처리 시작 (CI-FREEZE-SCROLLER 버퍼식 스크롤)...');
    
    // CI-FREEZE-SCROLLER 요소 찾기
    const scrollerExists = await page.evaluate(() => {
        return !!document.querySelector('.CI-FREEZE-SCROLLER');
    });
    
    if (!scrollerExists) {
        console.log('  경고: CI-FREEZE-SCROLLER 요소를 찾을 수 없습니다.');
        return 0;
    }
    
    const maxScrollAttempts = 200; // 충분한 스크롤 시도
    let lastScrollTop = 0;
    let stableCount = 0;
    
    // 스크롤을 먼저 끝까지 완료
    console.log('  스크롤 시작...');
    for (let scrollAttempt = 0; scrollAttempt < maxScrollAttempts; scrollAttempt++) {
        // CI-FREEZE-SCROLLER 정보 가져오기
        const scrollerInfo = await page.evaluate(() => {
            const scroller = document.querySelector('.CI-FREEZE-SCROLLER');
            if (!scroller) {
                return { success: false, currentScrollTop: 0, maxScrollTop: 0 };
            }
            
            const currentScrollTop = scroller.scrollTop || 0;
            const scrollHeight = scroller.scrollHeight || 0;
            const clientHeight = scroller.clientHeight || 0;
            const maxScrollTop = Math.max(0, scrollHeight - clientHeight);
            
            return {
                success: true,
                currentScrollTop: currentScrollTop,
                maxScrollTop: maxScrollTop
            };
        });
        
        if (!scrollerInfo.success) {
            console.log('  경고: CI-FREEZE-SCROLLER를 찾을 수 없습니다.');
            break;
        }
        
        // 스크롤 위치 확인
        if (Math.abs(scrollerInfo.currentScrollTop - lastScrollTop) < 5 && 
            scrollerInfo.currentScrollTop >= scrollerInfo.maxScrollTop - 10) {
            // 끝에 도달했고 위치가 변하지 않음
            stableCount++;
            if (stableCount >= 5) {
                console.log(`  스크롤 완료: 끝에 도달 (${scrollAttempt + 1}번 시도)`);
                break;
            }
        } else {
            stableCount = 0;
        }
        
        // 목표 스크롤 위치 결정
        let targetScrollTop;
        if (scrollerInfo.currentScrollTop + 1500 >= scrollerInfo.maxScrollTop - 5) {
            targetScrollTop = scrollerInfo.maxScrollTop;
        } else {
            targetScrollTop = scrollerInfo.currentScrollTop + 1500;
        }
        
        // 부드러운 스크롤: 작은 단위로 여러 번 스크롤 (사람처럼)
        const scrollStep = 50; // 50px씩 스크롤
        const totalSteps = Math.ceil(Math.abs(targetScrollTop - scrollerInfo.currentScrollTop) / scrollStep);
        
        for (let step = 0; step < totalSteps; step++) {
            const stepProgress = (step + 1) / totalSteps;
            const newScrollTop = scrollerInfo.currentScrollTop + (targetScrollTop - scrollerInfo.currentScrollTop) * stepProgress;
            
            // 스크롤 실행
            await page.evaluate((scrollTop) => {
                const scroller = document.querySelector('.CI-FREEZE-SCROLLER');
                if (!scroller) return;
                
                scroller.scrollTop = scrollTop;
                
                // scroll 이벤트 발생
                const scrollEvent = new Event('scroll', {
                    bubbles: true,
                    cancelable: true
                });
                scroller.dispatchEvent(scrollEvent);
            }, newScrollTop);
            
            // 각 단계 사이 짧은 대기 (부드러운 효과)
            if (step < totalSteps - 1) {
                await sleep(5); // 5ms 대기
            }
        }
        
        // 스크롤 진행 상황 출력 (10번마다)
        if (scrollAttempt % 10 === 0) {
            const scrollInfo = `scrollTop: ${Math.round(scrollerInfo.currentScrollTop)}/${Math.round(scrollerInfo.maxScrollTop)}`;
            console.log(`    스크롤 진행 중... ${scrollAttempt + 1}/${maxScrollAttempts} (${scrollInfo})`);
        }
        
        // 버퍼 로딩을 위한 대기 시간
        await randomSleep(200, 300);
        
        lastScrollTop = scrollerInfo.currentScrollTop;
        
        // 끝에 도달했는지 확인
        if (scrollerInfo.currentScrollTop >= scrollerInfo.maxScrollTop - 10) {
            // 끝에 도달했지만 scrollHeight가 증가할 수 있으므로 계속 시도
            await randomSleep(500, 800); // 끝에 도달했을 때 더 긴 대기
        }
    }
    
    // 스크롤 완료 후 추가 스크롤 반복 (모든 버퍼를 확실히 로드)
    console.log('  스크롤 완료. 모든 버퍼 로드 확인 중...');
    
    // 끝까지 여러 번 스크롤하여 모든 버퍼를 확실히 로드
    for (let finalScrollAttempt = 0; finalScrollAttempt < 10; finalScrollAttempt++) {
        const scrollerInfo = await page.evaluate(() => {
            const scroller = document.querySelector('.CI-FREEZE-SCROLLER');
            if (!scroller) {
                return { success: false, currentScrollTop: 0, maxScrollTop: 0 };
            }
            
            const currentScrollTop = scroller.scrollTop || 0;
            const scrollHeight = scroller.scrollHeight || 0;
            const clientHeight = scroller.clientHeight || 0;
            const maxScrollTop = Math.max(0, scrollHeight - clientHeight);
            
            // 끝까지 스크롤
            scroller.scrollTop = maxScrollTop;
            
            // scroll 이벤트 발생
            const scrollEvent = new Event('scroll', {
                bubbles: true,
                cancelable: true
            });
            scroller.dispatchEvent(scrollEvent);
            
            return {
                success: true,
                currentScrollTop: scroller.scrollTop,
                maxScrollTop: maxScrollTop,
                scrollHeight: scrollHeight
            };
        });
        
        if (scrollerInfo.success) {
            // 행 수 확인
            const rowCount = await page.evaluate(() => {
                const tb = document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
                return tb ? tb.querySelectorAll('tr').length : 0;
            });
            
            console.log(`    버퍼 확인 ${finalScrollAttempt + 1}/10: ${rowCount}개 행, scrollHeight: ${Math.round(scrollerInfo.scrollHeight)}`);
            
            // 대기 시간
            await sleep(300);
        }
    }
    
    // 최종 대기 (모든 버퍼가 로드될 시간)
    await sleep(1000); // 1초 대기
    
    // 이제 데이터 수 확인
    let lastRowCount = 0;
    let stableCountAfterScroll = 0;
    const maxDataCheckAttempts = 30; // 데이터 안정화 확인 시도 (더 많이 시도)
    
    for (let checkAttempt = 0; checkAttempt < maxDataCheckAttempts; checkAttempt++) {
        const currentRowCount = await page.evaluate(() => {
            const tb = document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
            return tb ? tb.querySelectorAll('tr').length : 0;
        });
        
        if (currentRowCount === 0) {
            console.log('  경고: 행이 없습니다.');
            break;
        }
        
        // 행 수가 증가하지 않으면 안정화 카운트 증가
        if (currentRowCount <= lastRowCount) {
            stableCountAfterScroll++;
            if (stableCountAfterScroll >= 10) {
                console.log(`  데이터 안정화 완료: ${currentRowCount}개 행`);
                break;
            }
        } else {
            stableCountAfterScroll = 0;
            console.log(`  데이터 확인 중... ${lastRowCount}개 → ${currentRowCount}개 행`);
        }
        
        lastRowCount = currentRowCount;
        
        // 행 수가 증가하면 추가 스크롤 시도
        if (currentRowCount > lastRowCount && checkAttempt < maxDataCheckAttempts - 1) {
            // 다시 끝까지 스크롤하여 더 많은 데이터 로드 시도
            await page.evaluate(() => {
                const scroller = document.querySelector('.CI-FREEZE-SCROLLER');
                if (scroller) {
                    scroller.scrollTop = scroller.scrollHeight;
                    const scrollEvent = new Event('scroll', {
                        bubbles: true,
                        cancelable: true
                    });
                    scroller.dispatchEvent(scrollEvent);
                }
            });
            await sleep(500);
        }
        
        // 대기 시간
        await randomSleep(300, 500);
    }
    
    // 최종 행 수 확인
    const finalRowCount = await page.evaluate(() => {
        const tb = document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
        return tb ? tb.querySelectorAll('tr').length : 0;
    });
    
    console.log(`  최종 행 수: ${finalRowCount}개`);
    return finalRowCount;
}

// 테이블에서 종목 데이터 추출 - 스크롤 없이 현재 DOM의 데이터만 추출
async function extractStockData(page, dateStr, indexSaveName) {
    const stockData = [];
    const seenCodes = new Set();
    
    console.log('  데이터 추출 시작 (스크롤 없이)...');
    
    // 테이블 구조 확인
    const tableInfo = await page.evaluate(() => {
        const gridArea = document.querySelector('.CI-GRID-AREA.CI-GRID-ON-WINDOWS');
        const tb = gridArea ? gridArea.querySelector('tbody') : document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
        
        if (!tb) return { success: false, rowCount: 0 };
        
        const rows = tb.querySelectorAll('tr');
        return {
            success: true,
            rowCount: rows.length,
            containerHeight: tb.offsetHeight,
            containerScrollHeight: tb.scrollHeight
        };
    });
    
    console.log(`  테이블 정보: ${tableInfo.rowCount}개 행, 컨테이너 높이: ${tableInfo.containerHeight}px`);
    
    // 모든 행 데이터 추출 (스크롤 없이)
    const pageStocks = await page.evaluate(() => {
        // CI-GRID-AREA CI-GRID-ON-WINDOWS 안의 tbody 확인
        const gridArea = document.querySelector('.CI-GRID-AREA.CI-GRID-ON-WINDOWS');
        const tb = gridArea ? gridArea.querySelector('tbody') : document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
        
        if (!tb) return { stocks: [], debugInfo: [] };
        
        const rows = tb.querySelectorAll('tr');
        const stocks = [];
        const debugInfo = [];
        
        console.log(`[브라우저] 추출 시작: ${rows.length}개 행 (스크롤 없이)`);
        
        for (let i = 0; i < rows.length; i++) {
            try {
                const cells = rows[i].querySelectorAll('td');
                if (cells.length >= 2) {
                    const code = (cells[0].innerText || cells[0].textContent || '').trim();
                    const name = (cells[1].innerText || cells[1].textContent || '').trim();
                    
                    // 디버깅 정보 저장
                    debugInfo.push({
                        index: i,
                        code: code,
                        name: name,
                        cellCount: cells.length,
                        allCells: Array.from(cells).map(c => c.innerText || c.textContent || '').slice(0, 5)
                    });
                    
                    if (code && name && code !== '' && name !== '') {
                        const low = code.toLowerCase();
                        if (low !== '종목코드' && low !== 'code' && low !== 'stock code') {
                            stocks.push([code, name]);
                        }
                    }
                }
            } catch (e) {
                debugInfo.push({
                    index: i,
                    error: e.message
                });
                continue;
            }
        }
        
        console.log(`[브라우저] 추출 완료: ${stocks.length}개 종목`);
        return {
            stocks: stocks,
            debugInfo: debugInfo
        };
    });
    
    console.log(`  추출된 종목 수: ${pageStocks.stocks.length}개`);
    
    // 디버깅 정보 출력
    console.log('\n  === 인식된 행 상세 정보 ===');
    console.log(`  총 ${pageStocks.debugInfo.length}개 행 처리됨`);
    
    // 처음 10개와 마지막 10개 출력
    const first10 = pageStocks.debugInfo.slice(0, 10);
    const last10 = pageStocks.debugInfo.slice(-10);
    
    console.log('\n  처음 10개 행:');
    first10.forEach((info, idx) => {
        if (info.error) {
            console.log(`    ${info.index}: 오류 - ${info.error}`);
        } else {
            console.log(`    ${info.index}: ${info.code} | ${info.name} (셀 ${info.cellCount}개)`);
        }
    });
    
    console.log('\n  마지막 10개 행:');
    last10.forEach((info, idx) => {
        if (info.error) {
            console.log(`    ${info.index}: 오류 - ${info.error}`);
        } else {
            console.log(`    ${info.index}: ${info.code} | ${info.name} (셀 ${info.cellCount}개)`);
        }
    });
    
    // 모든 행의 코드 목록 출력
    console.log('\n  === 인식된 모든 종목코드 ===');
    const allCodes = pageStocks.debugInfo
        .filter(info => info.code && !info.error)
        .map(info => info.code);
    
    console.log(`  총 ${allCodes.length}개 종목코드:`);
    allCodes.forEach((code, idx) => {
        if (idx < 20 || idx >= allCodes.length - 20) {
            console.log(`    ${idx + 1}. ${code}`);
        } else if (idx === 20) {
            console.log(`    ... (중간 생략) ...`);
        }
    });
    
    // 중복 제거하면서 데이터 추가
    for (const [codeJs, nameJs] of pageStocks.stocks) {
        if (!seenCodes.has(codeJs)) {
            stockData.push({
                date: dateStr,
                index_name: indexSaveName,
                stock_code: codeJs,
                stock_name: nameJs
            });
            seenCodes.add(codeJs);
        }
    }
    
    console.log(`  최종 데이터 수: ${stockData.length}개 (중복 제거 후)`);
    return stockData;
}

// 날짜별 데이터 수집
async function scrapeDateData(page, dateStr, indexInfo, maxRetries = 3) {
    const { inputName, saveName, minStocks, maxStocks } = indexInfo;
    
    for (let retryCount = 0; retryCount <= maxRetries; retryCount++) {
        if (retryCount > 0) {
            console.log(`  재시도 ${retryCount}/${maxRetries}: 종목 수가 부족하여 다시 조회합니다.`);
            await sleep(2000);
        }
        
        try {
            // 조회일자 입력 필드 찾기
            const dateInput = await page.$('#trdDd');
            if (!dateInput) {
                console.log('  경고: 조회일자 입력 필드를 찾을 수 없습니다.');
                retryCount++;
                continue;
            }
            
            // 조회일자 입력 (사람처럼)
            const dateBox = await dateInput.boundingBox();
            if (dateBox) {
                await humanMoveMouse(page, 100, 100, dateBox.x + dateBox.width / 2, dateBox.y + dateBox.height / 2);
                await randomSleep(50, 150);
            }
            
            await dateInput.click({ clickCount: 3 });
            await randomSleep(50, 100);
            await dateInput.type(dateStr, { delay: Math.random() * 30 + 30 }); // 랜덤 타이핑 속도
            await randomSleep(100, 200);
            
            // 지수명 입력 필드 찾기
            const indexInput = await page.$('#tboxindIdx_finder_equidx0_0');
            if (!indexInput) {
                console.log('  경고: 지수명 입력 필드를 찾을 수 없습니다.');
                retryCount++;
                continue;
            }
            
            // 지수명 입력칸 비우기 (여러 방법 시도) - 사람처럼
            try {
                const indexBox = await indexInput.boundingBox();
                if (indexBox) {
                    await humanMoveMouse(page, 200, 200, indexBox.x + indexBox.width / 2, indexBox.y + indexBox.height / 2);
                    await randomSleep(50, 150);
                }
                
                await indexInput.click();
                await randomSleep(100, 200);
                
                // 전체 선택 후 삭제
                await page.keyboard.down('Control');
                await randomSleep(20, 50);
                await page.keyboard.press('a');
                await randomSleep(20, 50);
                await page.keyboard.up('Control');
                await randomSleep(50, 100);
                await page.keyboard.press('Delete');
                await randomSleep(50, 100);
                
                // clear() 호출
                await indexInput.evaluate(el => el.value = '');
                await randomSleep(50, 100);
                
                // JavaScript로도 값 초기화
                await page.evaluate((selector) => {
                    const el = document.querySelector(selector);
                    if (el) el.value = '';
                }, '#tboxindIdx_finder_equidx0_0');
                await randomSleep(50, 100);
            } catch (e) {
                // 클릭 실패 시 clear()만 시도
                try {
                    await indexInput.evaluate(el => el.value = '');
                } catch (e2) {}
            }
            
            // 지수명 입력 (사람처럼 천천히 타이핑)
            await indexInput.type(inputName, { delay: Math.random() * 40 + 40 });
            await randomSleep(500, 800); // 자동완성 대기 시간 (랜덤)
            
            // 입력값 검증
            const currentValue = await indexInput.evaluate(el => el.value);
            console.log(`  입력된 지수명 확인: "${currentValue}"`);
            
            // 조회 버튼 찾기 및 클릭
            let searchButton = null;
            const buttonSelectors = [
                'button:has-text("조회")',
                'input[type="button"][value="조회"]',
                'input[type="submit"][value="조회"]',
                'button.btn-search',
                'button[onclick*="search"]',
                'button[onclick*="조회"]',
                '#btnSearch',
                '.btn-search',
                'button.search',
                'input[class*="search"]',
                'button[class*="search"]'
            ];
            
            for (const selector of buttonSelectors) {
                try {
                    if (selector.includes(':has-text')) {
                        // Puppeteer는 :has-text를 직접 지원하지 않으므로 evaluate 사용
                        searchButton = await page.evaluateHandle((text) => {
                            const buttons = Array.from(document.querySelectorAll('button, input[type="button"], input[type="submit"]'));
                            return buttons.find(btn => btn.textContent.includes(text) || btn.value === text);
                        }, '조회');
                        if (searchButton && searchButton.asElement()) {
                            break;
                        }
                    } else {
                        searchButton = await page.$(selector);
                        if (searchButton) {
                            break;
                        }
                    }
                } catch (e) {
                    continue;
                }
            }
            
            if (!searchButton || (searchButton.asElement && !searchButton.asElement())) {
                // 조회 버튼을 찾지 못한 경우, 텍스트로 찾기 시도
                searchButton = await page.evaluateHandle(() => {
                    const buttons = Array.from(document.querySelectorAll('button, input[type="button"], input[type="submit"]'));
                    return buttons.find(btn => {
                        const text = btn.textContent || btn.value || '';
                        return text.includes('조회') || text.includes('검색');
                    });
                });
            }
            
            if (searchButton && (searchButton.asElement ? searchButton.asElement() : searchButton)) {
                const buttonElement = searchButton.asElement ? searchButton.asElement() : searchButton;
                const buttonBox = await buttonElement.boundingBox();
                if (buttonBox) {
                    // 마우스 위치 가져오기 (현재 위치 또는 기본값)
                    const currentMousePos = await page.evaluate(() => {
                        return { x: window.innerWidth / 2, y: window.innerHeight / 2 };
                    });
                    await humanMoveMouse(page, currentMousePos.x, currentMousePos.y, 
                        buttonBox.x + buttonBox.width / 2, buttonBox.y + buttonBox.height / 2);
                    await randomSleep(100, 200);
                }
                await buttonElement.click();
                console.log(`  지수명 입력 및 조회 버튼 클릭: ${inputName}`);
            } else {
                // 조회 버튼을 찾지 못한 경우 엔터로 대체
                console.log('  경고: 조회 버튼을 찾을 수 없어 엔터 키로 대체합니다.');
                await indexInput.press('Enter');
            }
            
            // 조회 버튼 클릭 후 대기 시간 추가 (사람처럼)
            await randomSleep(500, 800);
            
            // 테이블 로딩 대기
            try {
                await page.waitForSelector('.CI-GRID-MAIN-WRAPPER tbody tr', { timeout: 10000 });
                await sleep(200);
            } catch (e) {
                // 타임아웃이어도 실제로는 로드가 끝난 경우가 있음
                await sleep(2000);
                const rowsPresent = await page.evaluate(() => {
                    const tb = document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
                    return tb ? tb.querySelectorAll('tr').length : 0;
                });
                if (!rowsPresent || rowsPresent === 0) {
                    console.log('  경고: 테이블 로드 지연 - 재시도');
                    retryCount++;
                    continue;
                }
            }
            
            // CI-GRID-MAIN-WRAPPER 확인
            const gridWrapper = await page.$('.CI-GRID-MAIN-WRAPPER');
            if (!gridWrapper) {
                console.log('  경고: CI-GRID-MAIN-WRAPPER를 찾을 수 없습니다.');
                retryCount++;
                continue;
            }
            
            // 데이터 조회 후 스크롤하면서 데이터 수집
            console.log('  데이터 조회 직후 확인 중...');
            await sleep(1000); // 테이블 로딩 대기
            
            const allStockData = [];
            const seenCodes = new Set();
            let scrollAttempt = 0;
            const maxScrollAttempts = 20; // 최대 20번 스크롤
            
            while (scrollAttempt < maxScrollAttempts) {
                // 현재 DOM의 데이터 추출
                const currentData = await page.evaluate(() => {
                    const gridArea = document.querySelector('.CI-GRID-AREA.CI-GRID-ON-WINDOWS');
                    const tb = gridArea ? gridArea.querySelector('tbody') : document.querySelector('.CI-GRID-MAIN-WRAPPER tbody');
                    
                    if (!tb) return { stocks: [], rowCount: 0 };
                    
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
                    
                    return {
                        stocks: stocks,
                        rowCount: rows.length
                    };
                });
                
                console.log(`  [${scrollAttempt + 1}/${maxScrollAttempts}] 인식된 행 수: ${currentData.rowCount}개, 종목 수: ${currentData.stocks.length}개`);
                
                // 중복 제거하면서 데이터 추가
                let addedCount = 0;
                for (const [code, name] of currentData.stocks) {
                    if (!seenCodes.has(code)) {
                        allStockData.push({
                            date: dateStr,
                            index_name: saveName,
                            stock_code: code,
                            stock_name: name
                        });
                        seenCodes.add(code);
                        addedCount++;
                    }
                }
                
                console.log(`    새로 추가된 종목: ${addedCount}개, 총 종목 수: ${allStockData.length}개`);
                
                // 처음 10개와 마지막 10개 출력 (첫 번째 시도일 때만)
                if (scrollAttempt === 0 && currentData.stocks.length > 0) {
                    console.log('  처음 10개 종목:');
                    currentData.stocks.slice(0, 10).forEach(([code, name], idx) => {
                        console.log(`    ${idx + 1}. ${code} | ${name}`);
                    });
                }
                
                // 더 이상 새로운 데이터가 없으면 종료
                if (addedCount === 0 && scrollAttempt > 0) {
                    console.log('  더 이상 새로운 데이터가 없어 종료합니다.');
                    break;
                }
                
                // 스크롤 (마지막 시도가 아니면)
                if (scrollAttempt < maxScrollAttempts - 1) {
                    const scrollerInfo = await page.evaluate(() => {
                        const scroller = document.querySelector('.CI-FREEZE-SCROLLER');
                        if (!scroller) return { success: false };
                        
                        const currentScrollTop = scroller.scrollTop || 0;
                        const scrollHeight = scroller.scrollHeight || 0;
                        const clientHeight = scroller.clientHeight || 0;
                        const maxScrollTop = Math.max(0, scrollHeight - clientHeight);
                        
                        // 일정 길이만큼 스크롤 (1500px)
                        const scrollIncrement = 1500;
                        let newScrollTop = currentScrollTop + scrollIncrement;
                        
                        if (newScrollTop > maxScrollTop) {
                            newScrollTop = maxScrollTop;
                        }
                        
                        scroller.scrollTop = newScrollTop;
                        
                        // scroll 이벤트 발생
                        const scrollEvent = new Event('scroll', {
                            bubbles: true,
                            cancelable: true
                        });
                        scroller.dispatchEvent(scrollEvent);
                        
                        return {
                            success: true,
                            currentScrollTop: newScrollTop,
                            maxScrollTop: maxScrollTop,
                            isAtEnd: newScrollTop >= maxScrollTop - 10
                        };
                    });
                    
                    if (!scrollerInfo.success) {
                        console.log('  스크롤러를 찾을 수 없어 종료합니다.');
                        break;
                    }
                    
                    // 스크롤 후 대기 (버퍼 로딩 시간)
                    await sleep(500);
                    
                    // 끝에 도달했으면 종료
                    if (scrollerInfo.isAtEnd) {
                        console.log('  스크롤 끝에 도달했습니다.');
                        // 끝에 도달했어도 한 번 더 확인
                        await sleep(1000);
                    }
                }
                
                scrollAttempt++;
            }
            
            console.log(`\n  === 최종 결과 ===`);
            console.log(`  총 스크롤 시도: ${scrollAttempt}번`);
            console.log(`  최종 종목 수: ${allStockData.length}개 (중복 제거 후)`);
            
            // 최종 데이터의 처음 20개와 마지막 20개 출력
            if (allStockData.length > 0) {
                console.log('\n  처음 20개 종목:');
                allStockData.slice(0, 20).forEach((item, idx) => {
                    console.log(`    ${idx + 1}. ${item.stock_code} | ${item.stock_name}`);
                });
                
                if (allStockData.length > 40) {
                    console.log('\n  마지막 20개 종목:');
                    allStockData.slice(-20).forEach((item, idx) => {
                        console.log(`    ${allStockData.length - 19 + idx}. ${item.stock_code} | ${item.stock_name}`);
                    });
                }
            }
            
            const stockData = allStockData;
            
            if (stockData.length < minStocks) {
                console.log(`  경고: 종목 수 ${stockData.length}개(<${minStocks}). 재시도합니다.`);
                retryCount++;
                continue;
            }
            
            console.log(`  종목 수 확인: ${stockData.length}개`);
            return stockData;
            
        } catch (error) {
            console.log(`  오류 발생: ${error.message}`);
            retryCount++;
            if (retryCount > maxRetries) {
                return [];
            }
        }
    }
    
    return [];
}

// 메인 함수
async function main() {
    // 명령행 인자 파싱
    const args = process.argv.slice(2);
    let startDate = null;
    let endDate = null;
    let indexName = 'KOSPI200';
    
    for (let i = 0; i < args.length; i++) {
        if (args[i] === '--start-date' && args[i + 1]) {
            startDate = args[i + 1];
            i++;
        } else if (args[i] === '--end-date' && args[i + 1]) {
            endDate = args[i + 1];
            i++;
        } else if (args[i] === '--index' && args[i + 1]) {
            indexName = args[i + 1].toUpperCase();
            i++;
        }
    }
    
    // 날짜 입력 받기 (인자 없으면)
    if (!startDate) {
        const readline = require('readline').createInterface({
            input: process.stdin,
            output: process.stdout
        });
        
        startDate = await new Promise(resolve => {
            readline.question('시작일을 입력하세요(YYYY-MM-DD, 기본값 2004-01-02): ', answer => {
                resolve(answer.trim() || '2004-01-02');
            });
        });
        
        if (!endDate) {
            endDate = await new Promise(resolve => {
                readline.question('종료일을 입력하세요(YYYY-MM-DD, 공백 입력 시 전체): ', answer => {
                    resolve(answer.trim() || null);
                    readline.close();
                });
            });
        } else {
            readline.close();
        }
    }
    
    // Excel 파일에서 날짜 읽기
    const excelPath = path.join(__dirname, 'excel_data', 'expiration_rebalancing_dates_jun_dec.xlsx');
    const workbook = new ExcelJS.Workbook();
    await workbook.xlsx.readFile(excelPath);
    const worksheet = workbook.getWorksheet(1);
    
    // 헤더 행에서 rebalancing_date 컬럼 찾기
    const headerRow = worksheet.getRow(1);
    let rebalancingDateColumnIndex = null;
    
    headerRow.eachCell((cell, colNumber) => {
        const cellValue = cell.value ? String(cell.value).toLowerCase().trim() : '';
        if (cellValue.includes('rebalancing_date') || cellValue.includes('rebalancing') || cellValue.includes('date')) {
            rebalancingDateColumnIndex = colNumber;
        }
    });
    
    // rebalancing_date 컬럼을 찾지 못하면 첫 번째 컬럼 사용
    if (!rebalancingDateColumnIndex) {
        rebalancingDateColumnIndex = 1;
        console.log('경고: rebalancing_date 컬럼을 찾을 수 없어 첫 번째 컬럼을 사용합니다.');
    } else {
        console.log(`rebalancing_date 컬럼 발견: ${rebalancingDateColumnIndex}번째 컬럼`);
    }
    
    const dates = [];
    worksheet.eachRow((row, rowNumber) => {
        if (rowNumber === 1) return; // 헤더 스킵
        const dateValue = row.getCell(rebalancingDateColumnIndex).value;
        if (dateValue) {
            const date = dateValue instanceof Date ? dateValue : new Date(dateValue);
            dates.push(date);
        }
    });
    
    // 날짜 필터링
    const start = new Date(startDate);
    const end = endDate ? new Date(endDate) : null;
    
    const filteredDates = dates.filter(d => {
        if (end) {
            return d >= start && d <= end;
        }
        return d >= start;
    });
    
    console.log(`전체 데이터: ${dates.length}개`);
    if (end) {
        console.log(`필터링: ${start.toISOString().split('T')[0]} ~ ${end.toISOString().split('T')[0]} → ${filteredDates.length}개`);
    } else {
        console.log(`필터링: ${start.toISOString().split('T')[0]} 이후 → ${filteredDates.length}개`);
    }
    
    if (filteredDates.length === 0) {
        console.log('처리할 데이터가 없습니다. 프로그램을 종료합니다.');
        return;
    }
    
    // 지수 정보 가져오기
    const indexInfo = INDEX_MAPPING[indexName];
    if (!indexInfo) {
        console.log(`지수명이 올바르지 않습니다: ${indexName}`);
        return;
    }
    
    console.log(`선택된 지수: ${indexName} (${indexInfo.inputName})`);
    
    // 브라우저 실행
    const browser = await puppeteer.launch({
        headless: false,
        args: [
            '--no-sandbox',
            '--disable-setuid-sandbox',
            '--disable-dev-shm-usage',
            '--disable-gpu'
            // 이미지 로딩 비활성화 제거 - 아이콘 정상 표시를 위해
        ]
    });
    
    const page = await browser.newPage();
    await page.setViewport({ width: 1366, height: 900 });
    
    // 실제 브라우저처럼 User-Agent 설정
    await page.setUserAgent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36');
    
    // 추가 헤더 설정 (사람처럼 보이게)
    await page.setExtraHTTPHeaders({
        'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1'
    });
    
    // 자동화 탐지 우회 (더 강화)
    await page.evaluateOnNewDocument(() => {
        // webdriver 제거
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        });
        
        // Chrome 객체 완전히 구성
        window.chrome = {
            runtime: {},
            loadTimes: function() {},
            csi: function() {},
            app: {}
        };
        
        // Permissions API 우회
        const originalQuery = window.navigator.permissions.query;
        window.navigator.permissions.query = (parameters) => (
            parameters.name === 'notifications' ?
                Promise.resolve({ state: Notification.permission }) :
                originalQuery(parameters)
        );
        
        // Plugins 구성
        Object.defineProperty(navigator, 'plugins', {
            get: () => [1, 2, 3, 4, 5]
        });
        
        // Languages 설정
        Object.defineProperty(navigator, 'languages', {
            get: () => ['ko-KR', 'ko', 'en-US', 'en']
        });
        
        // Hardware 정보
        Object.defineProperty(navigator, 'hardwareConcurrency', {
            get: () => 8
        });
        
        Object.defineProperty(navigator, 'deviceMemory', {
            get: () => 8
        });
        
        // WebDriver 트레이스 제거
        delete navigator.__proto__.webdriver;
        
        // $cdc_ 변수 제거
        Object.defineProperty(window, 'cdc_', {
            get: () => undefined,
            set: () => {}
        });
        
        // 다른 자동화 탐지 변수 제거
        const properties = ['__webdriver_script_fn', '__driver_evaluate', '__webdriver_evaluate', '__selenium_evaluate', '__fxdriver_evaluate', '__driver_unwrapped', '__webdriver_unwrapped', '__selenium_unwrapped', '__fxdriver_unwrapped', '_selenium', 'calledSelenium', '_Selenium_IDE_Recorder', '_selenium', 'calledSelenium', '$cdc_asdjflasutopfhvcZLmcfl_', '$chrome_asyncScriptInfo', '__$webdriverAsyncExecutor'];
        properties.forEach(prop => {
            try {
                delete window[prop];
            } catch (e) {}
        });
    });
    
    // KRX 메인 페이지 접속
    console.log('메인 페이지 접속 중...');
    const mainUrl = 'https://data.krx.co.kr/contents/MDC/MAIN/main/index.cmd';
    await page.goto(mainUrl, { waitUntil: 'networkidle2', timeout: 60000 });
    await randomSleep(2000, 3000); // 사람처럼 랜덤 대기
    
    // 마우스 움직임 시뮬레이션 (사람처럼 보이게)
    await page.mouse.move(100, 100);
    await randomSleep(100, 200);
    await page.mouse.move(200, 200);
    await randomSleep(100, 200);
    
    // 네비게이션 메뉴를 통해 [기본통계>지수>주가지수>지수구성종목] 페이지로 이동
    console.log('네비게이션 메뉴를 통해 페이지 이동 중...');
    
    try {
        // 방법 1: 직접 메뉴 ID로 접속 (더 안정적)
        const targetUrl = 'https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201010106';
        await page.goto(targetUrl, { waitUntil: 'networkidle2', timeout: 60000 });
        console.log('직접 URL로 접속 완료');
    } catch (e) {
        console.log('직접 URL 접속 실패, 메뉴 클릭 방식 시도...');
        
        // 방법 2: 메뉴 클릭 방식 (백업)
        try {
            // 기본통계 메뉴 클릭
            await page.waitForSelector('a[href*="menuId=MDC0201"], a[href*="기본통계"], .menu-item', { timeout: 5000 });
            
            // 메뉴 구조에 따라 선택자 조정 필요
            // 일반적인 메뉴 구조: 기본통계 > 지수 > 주가지수 > 지수구성종목
            const menuSelectors = [
                'a[href*="MDC0201"]', // 기본통계
                'a[href*="MDC020101"]', // 지수
                'a[href*="MDC02010101"]', // 주가지수
                'a[href*="MDC0201010106"]' // 지수구성종목
            ];
            
            for (const selector of menuSelectors) {
                try {
                    const menuItem = await page.$(selector);
                    if (menuItem) {
                        await menuItem.click();
                        await sleep(1000);
                    }
                } catch (e) {
                    // 메뉴 클릭 실패 시 다음 방법 시도
                }
            }
        } catch (e2) {
            console.log('메뉴 클릭 실패, 직접 URL 재시도...');
            const targetUrl = 'https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201010106';
            await page.goto(targetUrl, { waitUntil: 'networkidle2', timeout: 60000 });
        }
    }
    
    // 페이지 로딩 대기
    console.log('대상 페이지 로딩 대기 중...');
    try {
        await page.waitForSelector('#trdDd', { timeout: 15000 });
        await page.waitForSelector('#tboxindIdx_finder_equidx0_0', { timeout: 15000 });
        console.log('페이지 로딩 완료');
    } catch (e) {
        console.log('경고: 일부 요소를 찾을 수 없습니다. 계속 진행합니다...');
    }
    
    await sleep(1000); // 추가 안정화 대기
    
    // 결과 저장
    const allResults = [];
    
    // 각 날짜별로 데이터 수집
    const totalCount = filteredDates.length;
    for (let pos = 0; pos < totalCount; pos++) {
        const date = filteredDates[pos];
        const dateStr = formatDate(date);
        
        console.log(`\n[${pos + 1}/${totalCount}] 처리 중: ${dateStr}`);
        
        const stockData = await scrapeDateData(page, dateStr, indexInfo);
        
        if (stockData.length > 0) {
            console.log(`  최종 수집 완료: ${stockData.length}개 종목`);
            allResults.push(...stockData);
        } else {
            console.log(`  경고: 모든 재시도 실패 또는 데이터 없음`);
        }
        
        // 다음 날짜 처리를 위한 짧은 대기
        await sleep(500);
    }
    
    await browser.close();
    
    // 결과를 Excel 파일로 저장
    if (allResults.length > 0) {
        // 파일명에 지수명과 날짜 범위 포함
        const indexNameForFile = indexName.toLowerCase().replace(/\s+/g, '_');
        const startDateForFile = startDate.replace(/-/g, '');
        const endDateForFile = endDate ? endDate.replace(/-/g, '') : '전체';
        const fileName = `krx_constituents_${indexNameForFile}_${startDateForFile}_${endDateForFile}.xlsx`;
        const outputFile = path.join(__dirname, 'excel_data', fileName);
        const outputWorkbook = new ExcelJS.Workbook();
        
        // 모든 결과를 그대로 사용 (엑셀 저장 시 중복 제거 금지)
        const uniqueRows = allResults;
        
        console.log(`전체 수집 데이터: ${allResults.length}개`);
        
        // 정렬
        uniqueRows.sort((a, b) => {
            const dateA = a.date instanceof Date ? a.date : new Date(a.date);
            const dateB = b.date instanceof Date ? b.date : new Date(b.date);
            if (dateA.getTime() !== dateB.getTime()) {
                return dateA - dateB;
            }
            return (a.stock_code || '').localeCompare(b.stock_code || '');
        });
        
        // 새 워크시트 생성
        const newWorksheet = outputWorkbook.addWorksheet('Sheet1');
        
        // 메타데이터 추가 (상단에 정보 추가)
        newWorksheet.getCell('A1').value = '지수명';
        newWorksheet.getCell('B1').value = indexInfo.inputName || indexName;
        newWorksheet.getCell('A2').value = '수집 시작일';
        newWorksheet.getCell('B2').value = startDate;
        newWorksheet.getCell('A3').value = '수집 종료일';
        newWorksheet.getCell('B3').value = endDate || '전체';
        newWorksheet.getCell('A4').value = '총 데이터 수';
        newWorksheet.getCell('B4').value = uniqueRows.length;
        
        // 메타데이터 행 스타일 설정
        for (let i = 1; i <= 4; i++) {
            newWorksheet.getRow(i).getCell(1).font = { bold: true };
            newWorksheet.getRow(i).getCell(1).fill = {
                type: 'pattern',
                pattern: 'solid',
                fgColor: { argb: 'FFE0E0E0' }
            };
        }
        
        // 빈 행 추가
        newWorksheet.getRow(5).values = [];
        
        // 데이터 헤더 설정 (6번째 행부터)
        newWorksheet.getRow(6).values = ['날짜', '지수명', '종목코드', '종목명'];
        newWorksheet.columns = [
            { header: '날짜', key: 'date', width: 12 },
            { header: '지수명', key: 'index_name', width: 15 },
            { header: '종목코드', key: 'stock_code', width: 12 },
            { header: '종목명', key: 'stock_name', width: 20 }
        ];
        
        // 헤더 행 스타일 설정
        newWorksheet.getRow(6).font = { bold: true };
        newWorksheet.getRow(6).fill = {
            type: 'pattern',
            pattern: 'solid',
            fgColor: { argb: 'FFE0E0E0' }
        };
        
        // 데이터 추가 (7번째 행부터)
        uniqueRows.forEach((row, idx) => {
            // 날짜 형식 변환 (YYYYMMDD -> YYYY-MM-DD)
            let dateStr = row.date instanceof Date ? formatDate(row.date) : String(row.date);
            if (dateStr && dateStr.length === 8 && !dateStr.includes('-')) {
                dateStr = `${dateStr.substring(0, 4)}-${dateStr.substring(4, 6)}-${dateStr.substring(6, 8)}`;
            }
            
            newWorksheet.addRow({
                date: dateStr,
                index_name: row.index_name,
                stock_code: row.stock_code,
                stock_name: row.stock_name
            });
        });
        
        await outputWorkbook.xlsx.writeFile(outputFile);
        
        console.log(`\n${'='.repeat(80)}`);
        console.log(`전처리 완료 - 수집된 데이터:`);
        console.log(`${'='.repeat(80)}`);
        console.log(`수집된 데이터: ${allResults.length}개`);
        console.log(`최종 데이터: ${uniqueRows.length}개`);
        console.log(`\n결과가 '${outputFile}'에 저장되었습니다.`);
    } else {
        console.log('\n수집된 데이터가 없습니다.');
    }
}

// 실행
main().catch(console.error);


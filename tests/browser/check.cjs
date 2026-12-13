const { chromium } = require('playwright');
const assert = require('node:assert/strict');

async function run() {
    const port = Number(process.argv[2]);
    assert(Number.isInteger(port) && port > 0 && port < 65536);
    const origin = 'http://127.0.0.1:' + port;
    const browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_PATH});
    try {
        const page = await browser.newPage({viewport: {width: 1280, height: 900}});
        page.setDefaultTimeout(12000);
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        // Prove the page works with only the local server.
        await page.route('**/*', route => new URL(route.request().url()).origin === origin
            ? route.continue() : route.abort());
        await page.goto(origin + '/login');
        await page.fill('#username', 'librarytest');
        await page.fill('#password', process.env.FIXTURE_PASSWORD);
        await page.click('#loginForm [type=submit]');
        await page.waitForSelector('#lib-count:text-matches("^2 files")');
        await page.fill('#lib-query', 'fixture.pdf');
        await page.press('#lib-query', 'Enter');
        await page.waitForSelector('#lib-count:text-matches("^1 file")');
        assert.equal(await page.locator('.lib-doc').count(), 1);
        await page.fill('#lib-query', '');
        await page.waitForSelector('.lib-doc:nth-child(2)');
        await page.setViewportSize({width: 390, height: 844});
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
        await page.setViewportSize({width: 1280, height: 900});
        await page.click("a.nav-link[onclick*=\"'search'\"]");
        await page.waitForSelector('#search-query');
        assert.equal(await page.isChecked('#search-semantic'), false);
        let requests = 0;
        page.on('request', request => {
            if (request.url() === origin + '/api/search/') requests++;
        });
        await page.fill('#search-query', 'ARCHIVE');
        const [response] = await Promise.all([
            page.waitForResponse(r => r.url() === origin + '/api/search/'),
            page.press('#search-query', 'Enter'),
        ]);
        assert.equal(response.status(), 200);
        assert.equal((await response.json()).total_count, 2);
        await page.waitForSelector('#search-results:not(.d-none) #search-results-list > :not(#search-loading)');
        await page.fill('#search-query', '');
        await page.press('#search-query', 'Enter');
        await page.waitForSelector('#search-results.d-none', {state:'attached'});
        assert.equal(requests, 1);
        // Punctuation in real-world names, OCR and saved searches must stay literal.
        const rendered = await page.evaluate(() => {
            const sample = 'R&D <West> [2.4]';
            localStorage.setItem('savedSearches', JSON.stringify([{id: 20, query: sample, timestamp: 0}]));
            displaySavedSearches();
            const saved = document.querySelector('#saved-searches-list strong').textContent;
            const ocr = document.createElement('div');
            ocr.className = 'ocr-text-content';
            ocr.textContent = sample + '\n' + sample;
            document.getElementById('ocr-text-content').replaceChildren(ocr);
            document.getElementById('ocr-search').value = '[2.4]';
            searchInOCR();
            const count = ocr.querySelectorAll('mark').length;
            clearOCRSearch();
            const items = [{name: sample, id: 'item', document_count: 2}];
            let selected;
            renderFilterOptions('tag', items, [], id => selected = id, true);
            document.querySelector('#search-tags-dropdown label').click();
            updateReviewStep({ai_provider: 'openai', chat_model: sample});
            return [saved === sample, count, ocr.textContent === sample + '\n' + sample,
                selected, document.getElementById('review-ai-config').textContent.includes(sample)];
        });
        assert.deepEqual(rendered, [true, 2, true, 'item', true]);
        await page.evaluate(() => refreshFileStats());
        assert.match(await page.locator('#file-stats').innerText(), /^2 files/);
        assert.deepEqual(errors, []);
        console.log('PASS: offline login, mobile library, filename and OCR search, Enter and empty input');
    } finally {
        await browser.close();
    }
}

run().catch(error => { console.error(error); process.exitCode = 1; });

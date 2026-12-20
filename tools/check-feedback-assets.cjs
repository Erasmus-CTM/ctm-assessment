// Run from ctm-assessment with the assembled course extension and P13 assets.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve(process.argv[2]);
const libs = path.join(root, '_extensions/ctm-libs');
const bundle = path.join(root, '_ctm-assets');
const version = JSON.parse(fs.readFileSync(path.join(bundle, 'manifest.json'))).versions.katex;
(async () => {
  const browser = await chromium.launch();
  try {
    for (const mode of ['cdn','missing','cross-origin','local']) {
      const page = await browser.newPage();
      const requests = [];
      await page.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.href === 'https://lesson.invalid/') return route.fulfill({contentType:'text/html',body:'<!doctype html><main></main>'});
        requests.push(url.href);
        if (url.origin !== 'https://lesson.invalid' || !url.pathname.startsWith('/npm/katex@'+version+'/dist/')) return route.abort();
        return route.fulfill({path:path.join(bundle,url.pathname), ...(url.pathname.endsWith('.mjs') ? {contentType:'text/javascript'} : {})});
      });
      await page.goto('https://lesson.invalid/');
      for (const file of ['assets.js','feedback/feedback-core.js','feedback/feedback-dom.js'])
        await page.addScriptTag({path:path.join(libs,file)});
      const result = await page.evaluate(async ({mode,version}) => {
        localStorage.setItem('work','saved draft');
        const base = (mode === 'local' ? '/' : 'https://remote.invalid/') + 'npm/katex@'+version+'/';
        if (mode !== 'missing') window.CTM_ASSETS = {v:1, mode:mode === 'cdn' ? mode : 'local',bases:{katex:base}};
        const body = document.querySelector('main');
        body.innerHTML = AIFeedback.renderMarkdown('$x^2$\n\n$$a+b$$\n\n<img src=x>');
        let error = '';
        try { await AIFeedback.typesetFeedback(body); } catch (e) { error = e.message; }
        await document.fonts.ready;
        return {error, work:localStorage.getItem('work'), html:body.innerHTML, math:body.querySelectorAll('.katex').length,
          display:body.querySelectorAll('.katex-display').length, sheets:document.querySelectorAll('link[rel=stylesheet]').length};
      },{mode,version});
      assert.equal(result.work,'saved draft');
      assert.doesNotMatch(result.html,/<img|katex-error/);
      if (mode === 'local') {
        assert.equal(result.error,'');
        assert.equal(result.math,2);
        assert.equal(result.display,1);
        assert.equal(result.sheets,1);
        assert.ok(requests.every(url=>new URL(url).origin === 'https://lesson.invalid'));
        for (const name of ['katex.mjs','katex.min.css']) assert.ok(requests.some(url=>url.endsWith('/'+name)));
      } else {
        assert.match(result.error,/same-origin local assets/);
        assert.match(result.html,/\$x\^2\$/);
        assert.equal(result.sheets,0);
        assert.deepEqual(requests,[]);
      }
      console.log(mode, 'passed');
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(error => {console.error(error);process.exitCode=1;});

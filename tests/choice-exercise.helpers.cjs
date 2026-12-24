// Shared by the choice-exercise tests: the files under test, the markup of one question, a page in JSDOM, and a project
// to render.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {JSDOM} = require('jsdom');

const extension = path.join(__dirname, '../_extensions/choice-exercise');
const libs = path.resolve(process.env.CTM_LIBS_EXTENSION || path.join(__dirname, '../.feedback-workspace/site/_extensions/ctm-libs'));
const quarto = process.env.QUARTO_BIN || 'quarto';
// ctm-libs is absent in a plain checkout: skip. One that is there but too old is a wrong pin: fail, and say so.
const noLibs = fs.existsSync(libs) ? false : 'ctm-libs required; set CTM_LIBS_EXTENSION';
const noProgram = spawnSync(quarto, ['--version']).error ? 'Quarto required' : false;
const noQuarto = noLibs || noProgram;

function library(file) {
  if (!fs.existsSync(path.join(libs, 'locales/choice-exercise.js'))) throw new Error('choice-exercise needs ctm-libs with interface level 6 or newer: ' + libs);
  return fs.readFileSync(path.join(libs, file), 'utf8');
}
const component = file => fs.readFileSync(path.join(extension, file), 'utf8');

const escape = text => String(text).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/* The markup of one question, as choice-exercise.lua writes it (choice-render.test.cjs compares the two). Texts are one
 * plain paragraph each. options: [{id, text, correct, note}], and for an option with markup: html, how it looks on the
 * page; plain, how a student reads it in an export; formulas, how a screen reader says each of them. ai: false is a build without AI
 * feedback. */
function cellMarkup({number = 1, label = 'q1', source = '0123456789abcdef', save = true, lang = 'en', multiple = false, partial = false,
  shuffle = 'false', reason = true, ai = true, context = {mode: 'auto', refs: 'auto', text: ''}, contextText, policy = '',
  question = 'Which one?', explanation, options}) {
  const id = 'choice-exercise-' + number;
  const data = {lang, multiple, shuffle, partial: multiple && partial, reason, title: label,
    options: options.map(({id, text, plain, formulas, correct, note}) => ({id, correct: !!correct, text, ...(plain ? {plain} : {}), ...(formulas ? {formulas} : {}), ...(ai && note ? {note} : {})}))};
  if (ai) data.ai = {policySelection: {exercise: label, name: policy}, context, ...(contextText ? {contextText} : {}), task: question, ...(explanation ? {explanation} : {})};
  return `<div id="${id}" class="choice-exercise-cell" data-ctm-runtime-id="ctm-block-${number}" data-ctm-component="choice-exercise" data-ctm-id="${label}" data-ctm-save="${save}" data-ctm-source="${source}">
<div id="${id}-question" class="choice-exercise-question"><p>${escape(question)}</p></div>
<fieldset class="choice-exercise-options" aria-describedby="${id}-question"><legend>${multiple ? 'Choose all that apply' : 'Choose one answer'}</legend>
${options.map(option => `<div class="choice-exercise-option" data-option="${option.id}"><label><input type="${multiple ? 'checkbox' : 'radio'}" name="${id}" value="${option.id}" autocomplete="off"><span class="choice-exercise-text">${option.html ?? escape(option.text)}</span></label></div>`).join('\n')}
</fieldset>
${options.filter(option => option.note).map(option => `<template class="choice-exercise-note" data-option="${option.id}"><p>${escape(option.note)}</p></template>`).join('\n')}
${explanation ? `<template class="choice-exercise-explanation"><p>${escape(explanation)}</p></template>` : ''}
<noscript>Please enable JavaScript to check your answer.</noscript>
<script type="application/json" class="choice-exercise-data">${JSON.stringify(data).replace(/</g, '\\u003c')}</script>
</div>`;
}

/* A page in JSDOM, with the scripts of ctm-libs and choice-exercise in the order that a rendered page has them. The page's
 * own scripts do not run. storage: what an earlier visit left behind (leave()). feedback, store: load these scripts.
 * policies: the page's feedback policies, as ctm-libs writes them. reply(request body): the AI's answer, for a student
 * who has set up an AI service; without it, the student gets the request to copy. before(window): runs ahead of the scripts. */
const SCRIPTS = ['ui/ctm-layout.js', 'locales/ctm-locale.js', 'locales/common.js', 'locales/ui.js', 'locales/choice-exercise.js'];
const FEEDBACK = ['feedback/feedback-core.js', 'feedback/feedback-dom.js', 'feedback/ai-feedback.js'];
async function visit(html, {url = 'https://example.invalid/course/page.html', storage = {}, feedback = true, store = true, policies, reply, before} = {}) {
  const w = new JSDOM(html, {url, runScripts: 'outside-only', pretendToBeVisual: true}).window;
  Object.assign(w, {AbortController, TextEncoder});
  w.fetch = async (address, options) => {
    if (!reply) throw new Error('No network in this test: ' + address);
    const content = await reply(JSON.parse(options.body), options.signal);
    return {ok: true, json: async () => ({choices: [{message: {content}}]})};
  };
  for (const [kind, entries] of Object.entries(storage)) for (const [key, value] of Object.entries(entries)) w[kind].setItem(key, value);
  if (policies) w.__aiFeedbackPolicies = policies;
  if (before) before(w);
  for (const file of [...SCRIPTS, ...(feedback ? FEEDBACK : []), ...(store ? ['ui/ctm-store.js'] : [])]) w.eval(library(file));
  if (reply) w.AIFeedback.saveConfig({mode: 'api', baseUrl: 'https://ai.invalid/v1', model: 'some-model', apiKey: 'a-key', storage: 'session'});
  const results = [], errors = [];
  w.document.addEventListener('ctm:result', event => results.push(event.detail));
  w.addEventListener('error', event => { errors.push(event.message); event.preventDefault(); });
  w.eval(component('choice-exercise.js'));
  await new Promise(resolve => setTimeout(resolve, 0));
  return {w, results, errors};
}

// A project with ctm-libs and choice-exercise in _extensions, and the given files ({relative path: text}).
function project(files) {
  library('locales/choice-exercise.js');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'choice-exercise-'));
  fs.cpSync(libs, path.join(dir, '_extensions/ctm-libs'), {recursive: true});
  fs.cpSync(extension, path.join(dir, '_extensions/choice-exercise'), {recursive: true});
  for (const [name, text] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(dir, name)), {recursive: true});
    fs.writeFileSync(path.join(dir, name), text);
  }
  return dir;
}
const FILTERS = 'filters: [ctm-libs, choice-exercise, _extensions/ctm-libs/ctm-libs-end.lua]\n';

// {status, log}: the log without colours, because Quarto's own depend on the terminal.
function render(dir, ...args) {
  const {CTM_FEEDBACK, ...env} = process.env;
  const result = spawnSync(quarto, ['render', ...args], {cwd: dir, encoding: 'utf8', timeout: 240000, env: {...env, CTM_COMPONENT_DEV: '1'}});
  if (result.error) throw result.error;
  return {status: result.status, log: (result.stdout + result.stderr).replace(/\x1b\[\d*m/g, '')};
}
const remove = dir => fs.rmSync(dir, {recursive: true, force: true});

module.exports = {component, extension, library, libs, noLibs, noProgram, noQuarto, quarto, cellMarkup, visit, project, render, remove, FILTERS};

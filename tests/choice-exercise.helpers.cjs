// Shared by the choice-exercise tests: the files under test, the markup of one question, and a project to render.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawnSync} = require('node:child_process');

const extension = path.join(__dirname, '../_extensions/choice-exercise');
const libs = path.resolve(process.env.CTM_LIBS_EXTENSION || path.join(__dirname, '../.feedback-workspace/site/_extensions/ctm-libs'));
const quarto = process.env.QUARTO_BIN || 'quarto';
// ctm-libs is absent in a plain checkout: skip. One that is there but too old is a wrong pin: fail, and say so.
const noLibs = fs.existsSync(libs) ? false : 'ctm-libs required; set CTM_LIBS_EXTENSION';
const noQuarto = noLibs || (spawnSync(quarto, ['--version']).error ? 'Quarto required' : false);

function library(file) {
  if (!fs.existsSync(path.join(libs, 'locales/choice-exercise.js'))) throw new Error('choice-exercise needs ctm-libs with interface level 6 or newer: ' + libs);
  return fs.readFileSync(path.join(libs, file), 'utf8');
}
const component = file => fs.readFileSync(path.join(extension, file), 'utf8');

const escape = text => String(text).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/* The markup of one question, as choice-exercise.lua writes it (choice-render.test.cjs compares the two). Texts are one
 * plain paragraph each. options: [{id, text, correct, note}]. ai: false is a build without AI feedback. */
function cellMarkup({number = 1, label = 'q1', source = '0123456789abcdef', save = true, lang = 'en', multiple = false, partial = false,
  shuffle = 'false', reason = true, ai = true, context = {mode: 'auto', refs: 'auto', text: ''}, contextText, policy = '',
  question = 'Which one?', explanation, options}) {
  const id = 'choice-exercise-' + number;
  const data = {lang, multiple, shuffle, partial: multiple && partial, reason, title: label,
    options: options.map(({id, text, correct, note}) => ({id, correct: !!correct, text, ...(ai && note ? {note} : {})}))};
  if (ai) data.ai = {policySelection: {exercise: label, name: policy}, context, ...(contextText ? {contextText} : {}), task: question, ...(explanation ? {explanation} : {})};
  return `<div id="${id}" class="choice-exercise-cell" data-ctm-runtime-id="ctm-block-${number}" data-ctm-component="choice-exercise" data-ctm-id="${label}" data-ctm-save="${save}" data-ctm-source="${source}">
<div id="${id}-question" class="choice-exercise-question"><p>${escape(question)}</p></div>
<fieldset class="choice-exercise-options" aria-describedby="${id}-question"><legend>${multiple ? 'Choose all that apply' : 'Choose one answer'}</legend>
${options.map(option => `<div class="choice-exercise-option" data-option="${option.id}"><label><input type="${multiple ? 'checkbox' : 'radio'}" name="${id}" value="${option.id}" autocomplete="off"><span class="choice-exercise-text">${escape(option.text)}</span></label></div>`).join('\n')}
</fieldset>
${options.filter(option => option.note).map(option => `<template class="choice-exercise-note" data-option="${option.id}"><p>${escape(option.note)}</p></template>`).join('\n')}
${explanation ? `<template class="choice-exercise-explanation"><p>${escape(explanation)}</p></template>` : ''}
<noscript>Please enable JavaScript to check your answer.</noscript>
<script type="application/json" class="choice-exercise-data">${JSON.stringify(data).replace(/</g, '\\u003c')}</script>
</div>`;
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

module.exports = {component, library, libs, noLibs, noQuarto, quarto, cellMarkup, project, render, remove, FILTERS};

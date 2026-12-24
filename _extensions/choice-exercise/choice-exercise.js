/* choice-exercise: questions with options (CTM Assessment) — AGPL-3.0-or-later.
 *
 * The question and its options are on the page already (choice-exercise.lua). This script puts the options in the
 * student's own order, adds the reason field and the buttons, checks the answer, and connects the shared services of
 * ctm-libs: saved answers (CTMStore), AI feedback (AIFeedback) and texts (CTMLocales).
 *
 * What a check shows. Without a right answer: the verdict and, for options the student chose wrongly, their notes. It
 * never points at a right option. With a right answer: every note and the explanation. An answer is only ever checked
 * with the button, because arrow keys choose options while they move.
 */
(function (root) {
  'use strict';

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  }

  // The same numbers for the same text (cyrb53 as the seed of mulberry32), so an order survives a reload.
  function randomFrom(text) {
    let a = 0xdeadbeef, b = 0x41c6ce57;
    for (const char of text) {
      a = Math.imul(a ^ char.codePointAt(0), 2654435761);
      b = Math.imul(b ^ char.codePointAt(0), 1597334677);
    }
    let state = (a ^ (b >>> 13)) >>> 0;
    return function () {
      state = (state + 0x6d2b79f5) | 0;
      let t = Math.imul(state ^ (state >>> 15), 1 | state);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function shuffled(list, mode, seed) {
    const order = list.slice(), last = mode === 'keep-last' ? [order.pop()] : [];
    if (mode === 'false') return order;
    const random = randomFrom(seed);
    for (let i = order.length - 1; i > 0; i--) {
      const j = Math.floor(random() * (i + 1));
      [order[i], order[j]] = [order[j], order[i]];
    }
    return order.concat(last);
  }

  // Several right options: all of them and nothing else, or with partial credit the share of right options chosen
  // minus the share of wrong ones, so that choosing everything earns nothing.
  function grade(options, chosen, partial) {
    const share = right => {
      const group = options.filter(option => !!option.correct === right);
      return group.length ? group.filter(option => chosen.includes(option.id)).length / group.length : 0;
    };
    const hits = share(true), misses = share(false);
    if (hits === 1 && misses === 0) return {status: 'correct', score: 1};
    const score = partial ? Math.max(0, hits - misses) : 0;
    return score > 0 ? {status: 'partial', score} : {status: 'wrong', score: 0};
  }

  function typeset(element) {
    // Before the page's formulas are ready this fails, and the page's own pass then finds the element.
    try { root.Quarto?.typesetMath?.(element); } catch (error) { console.warn('choice-exercise: formulas follow with the page.', error); }
  }

  const listed = text => '- ' + text.replace(/\n/g, '\n  ');

  /* What the AI gets. It never learns which option is right, and gets no note the student has not seen, until the answer
   * is right or the policy's current step allows a full solution: in copy mode the student reads the whole request. */
  function feedbackRequest(F, cell, data, state, hintLevel) {
    const {order, chosen, reason, assessment} = state;
    const policy = F.resolvePolicy('choice-exercise', data.lang, undefined, undefined, data.ai.policySelection);
    const steps = policy.steps || [];
    const step = steps[Math.min(hintLevel, steps.length) - 1] || {};
    const open = {...policy, ...step}['allow-full-solution'] === true || assessment?.status === 'correct';
    const picked = order.filter(option => chosen.includes(option.id));
    const evidence = [];
    const verdicts = {correct: 'correct', partial: 'partly correct', wrong: 'not correct'};
    if (assessment) evidence.push({label: 'Verdict shown to the student', text: 'The page marked this answer as ' + verdicts[assessment.status] + '.'});
    if (open) {
      evidence.push({label: 'Correct answer', text: order.filter(option => option.correct).map(option => listed(option.text)).join('\n')});
      if (data.ai.explanation) evidence.push({label: "The author's explanation", text: data.ai.explanation});
    }
    for (const option of order) {
      if (!option.note || !(open || (assessment && !option.correct && picked.includes(option)))) continue;
      evidence.push({label: "The author's note on an option", text: listed(option.text) + '\n\n' + option.note});
    }
    const materials = F.contextMaterials(data.ai.context, cell);
    if (data.ai.contextText) materials.push({id: 'context-text', role: 'context', text: data.ai.contextText});
    const responses = [{id: 'choice', label: 'Chosen answer', format: 'text', value: picked.map(option => listed(option.text)).join('\n')}];
    if (reason) responses.push({id: 'reason', label: "The student's reason", format: 'text', value: reason});
    return {
      profile: 'review',
      task: data.ai.task + '\n\n' + (data.multiple ? 'Choose all that apply:' : 'Choose one answer:') + '\n\n' + order.map(option => listed(option.text)).join('\n'),
      materials, responses, evidence,
      // A course's own policy text can replace the shipped one; these rules stay.
      criteria: open ? [] : ['Do not say or imply which options are correct, and do not rank, compare or eliminate options.',
        'Do not comment on options that the student did not choose.'],
      feedback: {language: data.ai.language || data.lang}
    };
  }

  function setup(cell) {
    if (cell.dataset.choiceReady) return;
    cell.dataset.choiceReady = 'true';
    const data = JSON.parse(cell.querySelector('script.choice-exercise-data').textContent);
    const L = root.CTMLocales.table('choice-exercise', data.lang), UI = root.CTMLocales.table('ui', data.lang);
    const F = data.ai && root.AIFeedback;  // absent in a build without AI feedback
    const fieldset = cell.querySelector('.choice-exercise-options');
    const rows = new Map(Array.from(fieldset.querySelectorAll('.choice-exercise-option'), row => [row.dataset.option, row]));
    const boxOf = id => rows.get(id).querySelector('input');
    const template = (kind, id) => Array.from(cell.querySelectorAll('template.choice-exercise-' + kind)).find(t => !id || t.dataset.option === id);

    const seed = root.CTMStore ? root.CTMStore.seed() : '';
    const order = shuffled(data.options, data.shuffle, seed + '|' + (cell.dataset.ctmId || cell.id));
    order.forEach(option => fieldset.append(rows.get(option.id)));

    let reasonField = null;
    if (data.reason) {
      const wrapper = node('div', 'choice-exercise-reason');
      const label = node('label', '', L.reasonLabel), help = node('span', 'choice-exercise-help', L.reasonHelp);
      reasonField = node('textarea');
      reasonField.id = cell.id + '-reason'; reasonField.rows = 1; reasonField.maxLength = 2000; reasonField.autocomplete = 'off';
      label.htmlFor = reasonField.id; help.id = cell.id + '-reason-help';
      if (F) { reasonField.setAttribute('aria-describedby', help.id); wrapper.append(label, help, reasonField); }
      else wrapper.append(label, reasonField);
      cell.append(wrapper);
    }

    const controls = node('div', 'choice-exercise-controls');
    const check = node('button', 'btn btn-primary choice-exercise-check', L.check), clear = node('button', 'btn btn-light choice-exercise-clear', L.reset);
    check.type = clear.type = 'button';
    check.setAttribute('aria-keyshortcuts', 'Control+Enter Meta+Enter');
    controls.append(check, clear);
    const verdict = node('div', 'choice-exercise-verdict');
    verdict.setAttribute('role', 'status');
    const explanation = node('div', 'choice-exercise-explained'), saved = node('div', 'choice-exercise-saved');
    explanation.hidden = true;
    cell.append(controls, verdict, explanation, saved);

    let assessment = null, store = null, feedback = null;
    const chosen = () => data.options.filter(option => boxOf(option.id).checked).map(option => option.id);
    const reason = () => reasonField ? reasonField.value.trim() : '';
    const textOf = ids => order.filter(option => ids.includes(option.id)).map(option => option.text);

    function select(ids) { data.options.forEach(option => { boxOf(option.id).checked = ids.includes(option.id); }); }
    function clearResult() {
      assessment = null;
      verdict.replaceChildren();
      delete verdict.dataset.state;
      explanation.replaceChildren(); explanation.hidden = true;
      rows.forEach(row => {
        delete row.dataset.state;
        row.querySelectorAll('.choice-exercise-mark, .choice-exercise-shown-note').forEach(element => element.remove());
        row.querySelector('input').removeAttribute('aria-describedby');
      });
    }
    function show(text, state) { verdict.dataset.state = state; verdict.append(node('span', '', text)); }
    function mark(id, right) {
      const row = rows.get(id);
      row.dataset.state = right ? 'correct' : 'wrong';
      row.querySelector('label').append(node('span', 'choice-exercise-mark', right ? L.markCorrect : L.markWrong));
    }
    function showNote(id) {
      const source = template('note', id);
      if (!source) return false;
      const note = node('div', 'choice-exercise-shown-note');
      note.id = cell.id + '-note-' + id;
      note.append(source.content.cloneNode(true));
      rows.get(id).append(note);
      boxOf(id).setAttribute('aria-describedby', note.id);
      typeset(note);
      return true;
    }

    function runCheck() {
      if (feedback) feedback.reset('run');
      clearResult();
      saved.replaceChildren();
      const ids = chosen();
      if (!ids.length) { show(L.needChoice, 'empty'); return; }
      const result = grade(data.options, ids, data.partial), solved = result.status === 'correct';
      assessment = {...result, key: ids.join('|')};
      if (solved || !data.multiple) ids.forEach(id => mark(id, solved));
      const noted = data.options.filter(option => solved || (ids.includes(option.id) && !option.correct)).filter(option => showNote(option.id));
      show(solved ? L.correct : result.status === 'partial' ? L.partial(Math.round(result.score * 100)) : data.multiple ? L.wrongMany : L.wrong, result.status);
      // The note stands next to the option. A screen reader hears here that there is one.
      if (noted.some(option => ids.includes(option.id))) verdict.append(node('span', 'choice-exercise-sr', ' ' + L.noteBelow));
      const why = template('explanation');
      if (solved && why) { explanation.append(why.content.cloneNode(true)); explanation.hidden = false; typeset(explanation); }
      if (store) store.result(result);
    }
    function clearAll() {
      select([]);
      if (reasonField) reasonField.value = '';
      clearResult();
      saved.replaceChildren();
      if (feedback) feedback.reset();
    }

    check.addEventListener('click', runCheck);
    clear.addEventListener('click', () => { if (store) store.clear(); else clearAll(); });
    cell.addEventListener('keydown', event => {
      if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey) || event.isComposing) return;
      event.preventDefault();
      runCheck();
    });
    fieldset.addEventListener('change', () => {
      clearResult();
      saved.replaceChildren();
      if (feedback) feedback.cancel({clearOutput: true});
      if (store) store.changed();
    });

    if (F) {
      const ask = node('button', 'btn btn-light choice-exercise-feedback', (F.locales[data.lang] || F.locales.en).button);
      const output = node('div', 'ai-feedback-output');
      ask.type = 'button';
      output.setAttribute('aria-live', 'polite');
      controls.append(ask, F.settingsButton(data.lang));
      saved.after(output);
      feedback = F.attach({
        integration: 'choice-exercise', policySelection: data.ai.policySelection, id: 'choice-exercise-' + (cell.dataset.ctmId || cell.id),
        button: ask, output, uiLanguage: data.lang,
        getRequest({hintLevel}) {
          const ids = chosen();
          if (!ids.length) throw new Error(L.needChoice);
          return feedbackRequest(F, cell, data, {order, chosen: ids, reason: reason(),
            assessment: assessment && assessment.key === ids.join('|') ? assessment : null}, hintLevel);
        }
      });
    }

    if (!root.CTMStore) return;
    store = root.CTMStore.register({
      component: cell.dataset.ctmComponent, id: cell.dataset.ctmId, element: cell, source: cell.dataset.ctmSource,
      save: cell.dataset.ctmSave !== 'false', runtimeId: cell.dataset.ctmRuntimeId,
      read() {
        const ids = chosen(), why = reason();
        if (!ids.length && !why) return null;
        // The text is for a student who comes back after the question has changed.
        return {selected: ids, text: textOf(ids), ...(why ? {reason: why} : {})};
      },
      write(inputs) {
        select(Array.isArray(inputs.selected) ? inputs.selected : []);
        if (reasonField) reasonField.value = typeof inputs.reason === 'string' ? inputs.reason : '';
        clearResult();
      },
      hasAnswer: inputs => !!inputs && Array.isArray(inputs.selected) && inputs.selected.length > 0,
      forget() { saved.replaceChildren(); },
      clear: clearAll,
      exportItem() {
        const ids = chosen(), why = reason(), parts = [];
        if (ids.length) parts.push({kind: 'answer', label: L.answerLabel, text: textOf(ids).join('\n')});
        if (why) parts.push({kind: 'answer', label: L.reasonLabel, text: why});
        return {title: data.title, parts};
      }
    });
    // The reason is not part of the grade: saving it keeps the last result, which changed() would withdraw.
    if (reasonField) {
      let timer = null;
      const flush = () => { if (timer !== null) { clearTimeout(timer); timer = null; store.flush({notify: false}); } };
      reasonField.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(flush, 250); });
      reasonField.addEventListener('blur', flush);
      root.addEventListener('pagehide', flush);
    }
    const back = store.restore(), record = back.record;
    if (record?.result) {
      const status = {correct: UI.statusCorrect, partial: UI.statusPartial, wrong: UI.statusWrong}[record.result.status];
      saved.append(node('p', '', UI.lastChecked(new Date(record.result.at).toLocaleDateString(data.lang), status, Math.round(record.result.score * 100))
        + (back.outdated ? ' ' + UI.outdated : '')));
    }
    if (back.state === 'changed' || back.state === 'withdrawn') {
      const old = node('details');
      const text = [].concat(record.inputs.text || [], record.inputs.reason || []).join('\n');
      old.append(node('summary', '', UI.sourceChanged + ' ' + UI.showSaved), node('pre', '', text));
      saved.append(old);
    }
  }

  root.ChoiceExercise = {setup, grade, shuffled, feedbackRequest};
  root.CTMLayout.ready(() => document.querySelectorAll('.choice-exercise-cell').forEach(setup));
})(globalThis);

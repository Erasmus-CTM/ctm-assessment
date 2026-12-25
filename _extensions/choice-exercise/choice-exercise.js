/* choice-exercise: questions with options (CTM Assessment) — AGPL-3.0-or-later.
 *
 * The question and its options are on the page already (choice-exercise.lua). This script puts the options in the
 * student's own order, adds the reason field and the buttons, checks the answer, and connects the shared services of
 * ctm-libs: saved answers (CTMStore), AI feedback (AIFeedback) and texts (CTMLocales).
 *
 * What a check shows. Without a right answer: the verdict and, for options the student chose wrongly, their notes. It
 * never points at a right option. With a right answer: every note and the explanation. An answer is only ever checked
 * with the button, because arrow keys choose options while they move. After a reload, the last result shows again.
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
    try {
      // MathJax may have to load a part first, for which Quarto.typesetMath does not wait. Slides do not have that function.
      if (root.MathJax?.typesetPromise) root.MathJax.typesetPromise([element]).catch(error => console.warn('choice-exercise: a formula could not be shown.', error));
      else if (root.Quarto?.typesetMath) root.Quarto.typesetMath(element);
      else if (root.katex) element.querySelectorAll('span.math').forEach(formula => root.katex.render(formula.textContent, formula, {displayMode: formula.classList.contains('display'), throwOnError: false}));
      else root.MathJax?.Hub?.Queue(['Typeset', root.MathJax.Hub, element]);
    } catch (error) { console.warn('choice-exercise: formulas follow with the page.', error); }
  }

  /* What a screen reader says for an option with formulas: MathJax 3 and KaTeX leave them out of the box's name. The
   * words come from the page, so references and shortcodes have their final text; the formulas from choice-exercise.lua.
   * Null when a shortcode added a formula: the browser's own name is then the better one. */
  function nameOf(words, formulas) {
    const copy = words.cloneNode(true), found = copy.querySelectorAll('span.math');
    if (found.length !== formulas.length) return null;
    found.forEach((formula, i) => formula.replaceWith(formulas[i]));
    copy.querySelectorAll('img').forEach(image => image.replaceWith(image.alt));
    copy.querySelectorAll('br, p, div, pre, li, tr, th, td').forEach(element => element.after(' '));
    return copy.textContent.replace(/\s+/g, ' ').trim();
  }

  const listed = text => '- ' + text.replace(/\n/g, '\n  ');

  /* What the AI gets. It never learns which option is right, and gets no note the student has not seen, until the answer
   * is right or the policy's current step allows a full solution: in copy mode the student reads the whole request. */
  function feedbackRequest(F, cell, data, state, hintLevel) {
    const {order, chosen, reason, reasonIsOlder, assessment} = state;
    const policy = F.resolvePolicy('choice-exercise', data.lang, undefined, undefined, data.ai.policySelection);
    const steps = policy.steps || [];
    const step = steps[Math.min(hintLevel, steps.length) - 1] || {};
    const solved = assessment?.status === 'correct', open = {...policy, ...step}['allow-full-solution'] === true || solved;
    const picked = order.filter(option => chosen.includes(option.id));
    const verdicts = {correct: 'correct', partial: 'partly correct', wrong: 'not correct'};
    const evidence = [{label: 'Verdict', text: assessment ? 'The page marked this answer as ' + verdicts[assessment.status] + '. The student has seen this.'
      : 'The student has not checked this answer yet.'}];
    const shown = yes => yes ? ' (the student has seen it)' : ' (the student has not seen it)';
    if (open) {
      evidence.push({label: 'Correct answer', text: order.filter(option => option.correct).map(option => listed(option.text)).join('\n')});
      if (data.ai.explanation) evidence.push({label: "The author's explanation" + shown(solved), text: data.ai.explanation});
    }
    for (const option of order) {
      const seen = solved || !!(assessment && !option.correct && picked.includes(option));
      if (option.note && (open || seen)) evidence.push({label: "The author's note on an option" + shown(seen), text: listed(option.text) + '\n\n' + option.note});
    }
    const materials = F.contextMaterials(data.ai.context, cell);
    if (data.ai.contextText) materials.push({id: 'context-text', role: 'context', text: data.ai.contextText});
    const responses = [{id: 'choice', label: 'Chosen answer', format: 'text', value: picked.map(option => listed(option.text)).join('\n')}];
    if (reason) responses.push({id: 'reason', label: "The student's reason" + (reasonIsOlder ? ', written for an earlier choice' : ''), format: 'text', value: reason});
    // A course's own policy text can replace the shipped one; these rules stay.
    const criteria = [];
    if (solved) criteria.push('The page marked the answer as correct. Do not suggest that the choice is wrong.');
    if (!open) {
      if (!assessment) criteria.push('The student has not checked this answer yet. Do not say or imply whether it is right or wrong.');
      criteria.push('Do not say or imply which options are correct, and do not rank, compare or eliminate options.',
        'Do not single out an option that the student did not choose.');
    }
    return {
      profile: 'review',
      task: data.ai.task + '\n\n' + (data.multiple ? 'Choose all that apply:' : 'Choose one answer:') + '\n\n' + order.map(option => listed(option.text)).join('\n'),
      materials, responses, evidence, criteria,
      feedback: {language: data.ai.language || data.lang}
    };
  }

  // The last step before a full solution, or Infinity when the policy has none.
  function lastHint(F, data) {
    const policy = F.resolvePolicy('choice-exercise', data.lang, undefined, undefined, data.ai.policySelection);
    const solution = (policy.steps || []).findIndex(step => ({...policy, ...step}['allow-full-solution'] === true));
    return solution < 0 ? Infinity : solution;
  }

  function setup(cell) {
    if (cell.dataset.choiceReady) return;
    cell.dataset.choiceReady = 'true';
    const data = JSON.parse(cell.querySelector('script.choice-exercise-data').textContent);
    const L = root.CTMLocales.table('choice-exercise', data.lang), UI = root.CTMLocales.table('ui', data.lang);
    const F = data.ai && root.AIFeedback;  // absent in a build without AI feedback
    const fieldset = cell.querySelector('.choice-exercise-options');
    const rows = new Map(Array.from(fieldset.querySelectorAll('.choice-exercise-option'), row => [row.dataset.option, row]));
    // The words on a copy button would become part of the option's name.
    fieldset.querySelectorAll('.code-copy-button').forEach(button => button.remove());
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
      reasonField.placeholder = ' ';  // lets the print style leave out an empty field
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

    let assessment = null, store = null, feedback = null, output = null;
    let asked = null;        // the choice that the last feedback was about
    let reasonFor = null;    // the choice that the reason was written for
    let graded = null;       // the result on the page, with its time
    let older = false;       // the saved answer is to an earlier version of the question
    const chosen = () => data.options.filter(option => boxOf(option.id).checked).map(option => option.id);
    const reason = () => reasonField ? reasonField.value.trim() : '';
    const textOf = ids => order.filter(option => ids.includes(option.id)).map(option => option.plain ?? option.text);
    const reply = () => output?.querySelector('.ai-feedback-body');
    const waiting = () => output?.getAttribute('aria-busy') === 'true' && !reply();

    // Such a name hides the mark of a checked option from a screen reader, so mark() adds it.
    const names = new Map();
    for (const option of data.options) {
      const name = option.formulas && nameOf(rows.get(option.id).querySelector('.choice-exercise-text'), option.formulas);
      if (name) { names.set(boxOf(option.id), name); boxOf(option.id).setAttribute('aria-label', name); }
    }

    function select(ids) { data.options.forEach(option => { boxOf(option.id).checked = ids.includes(option.id); }); }
    function clearResult() {
      // Without this, MathJax keeps the formulas of every note that was ever shown.
      root.MathJax?.typesetClear?.([explanation, ...cell.querySelectorAll('.choice-exercise-shown-note')]);
      assessment = graded = null;
      verdict.replaceChildren();
      delete verdict.dataset.state;
      explanation.replaceChildren(); explanation.hidden = true;
      rows.forEach(row => {
        delete row.dataset.state;
        row.querySelectorAll('.choice-exercise-mark, .choice-exercise-shown-note').forEach(element => element.remove());
        const box = row.querySelector('input');
        box.removeAttribute('aria-describedby');
        if (names.has(box)) box.setAttribute('aria-label', names.get(box));
      });
    }
    function show(text, state) { verdict.dataset.state = state; verdict.append(node('span', '', text)); }
    function mark(id, right) {
      const row = rows.get(id), box = boxOf(id), text = right ? L.markCorrect : L.markWrong;
      row.dataset.state = right ? 'correct' : 'wrong';
      row.querySelector('label').append(node('span', 'choice-exercise-mark', text));
      if (names.has(box)) box.setAttribute('aria-label', names.get(box) + ' ' + text);
    }
    // A copy of a template, with the links and references that Quarto finished on the page.
    function copyOf(source) {
      const content = source.content.cloneNode(true);
      const references = Array.from(document.querySelectorAll('.choice-exercise-references')).find(element => element.dataset.choiceOwner === cell.id);
      for (const place of content.querySelectorAll('[data-choice-reference]')) {
        const finished = references?.querySelector('[data-choice-reference="' + place.dataset.choiceReference + '"]');
        const link = place.querySelector('a'), target = finished?.querySelector('a');
        if (!target) continue;
        if (target.textContent) place.replaceChildren(...finished.cloneNode(true).childNodes);
        else link.setAttribute('href', target.getAttribute('href'));
      }
      // Quarto leaves these unfinished here too: the style of a table with a link in it, and a picture that opens larger.
      content.querySelectorAll('table').forEach(table => table.classList.add('table'));
      content.querySelectorAll('a.lightbox').forEach(link => link.replaceWith(...link.childNodes));
      return content;
    }
    function showNote(id) {
      const source = template('note', id);
      if (!source) return false;
      const note = node('div', 'choice-exercise-shown-note');
      note.id = cell.id + '-note-' + id;
      note.append(copyOf(source));
      rows.get(id).append(note);
      boxOf(id).setAttribute('aria-describedby', note.id);
      typeset(note);
      return true;
    }

    // Marks, notes and explanation of a checked answer. Returns whether a chosen option has a note.
    function present(result, ids) {
      const solved = result.status === 'correct', why = template('explanation');
      assessment = {...result, key: ids.join('|')};
      if (solved || !data.multiple) ids.forEach(id => mark(id, solved));
      const noted = data.options.filter(option => solved || (ids.includes(option.id) && !option.correct)).filter(option => showNote(option.id));
      if (solved && why) { explanation.append(copyOf(why)); explanation.hidden = false; typeset(explanation); }
      return noted.some(option => ids.includes(option.id));
    }
    function runCheck() {
      const ids = chosen(), key = ids.join('|');
      if (!ids.length) { clearResult(); show(L.needChoice, 'empty'); return; }
      if (reason()) reasonFor ||= key;  // a reason written before the first choice
      if (feedback && waiting()) {
        // A request about an answer that was checked before still fits. Any other one says something else now.
        if (assessment?.key !== key) { feedback.cancel(); feedback.reset('run', {keepOutput: true}); }
      } else if (feedback) feedback.reset('run', {keepOutput: !!reply() && asked === key});
      clearResult();
      saved.replaceChildren();
      const result = grade(data.options, ids, data.partial), noted = present(result, ids);
      show(result.status === 'correct' ? L.correct : result.status === 'partial' ? L.partial(Math.round(result.score * 100)) : data.multiple ? L.wrongMany : L.wrong, result.status);
      // The note stands next to the option. A screen reader hears here that there is one.
      if (noted) verdict.append(node('span', 'choice-exercise-sr', ' ' + L.noteBelow));
      graded = {...result, at: new Date().toISOString()};
      if (store) store.result(result);
    }
    function clearAll() {
      select([]);
      if (reasonField) reasonField.value = '';
      asked = reasonFor = null;
      older = false;
      clearResult();
      saved.replaceChildren();
      if (feedback) feedback.reset();
    }

    check.addEventListener('click', runCheck);
    clear.addEventListener('click', () => { if (store) store.clear(); else clearAll(); });
    cell.addEventListener('keydown', event => {
      // On slides, Space would also go to the next slide.
      if (event.key === ' ' && event.target.closest('button, summary')) event.stopPropagation();
      // On a link the browser opens a new tab.
      if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey) || event.isComposing || event.target.closest('a[href]')) return;
      event.preventDefault();
      if (!event.repeat) runCheck();
    });
    fieldset.addEventListener('change', () => {
      clearResult();
      saved.replaceChildren();
      if (feedback) {
        // A hint can ask to try something on the other options, so a reply stays. A request to copy is out of date.
        const kept = reply();
        feedback.cancel({clearOutput: !kept && !waiting(), keepOutput: true});
        output.querySelector('.choice-exercise-earlier')?.remove();
        if (kept && asked !== chosen().join('|')) output.prepend(node('p', 'choice-exercise-earlier', L.earlierFeedback));
      }
      older = false;
      if (store) store.changed();
    });

    if (F) {
      const ask = node('button', 'btn btn-light choice-exercise-feedback', (F.locales[data.lang] || F.locales.en).button);
      output = node('div', 'ai-feedback-output');
      ask.type = 'button';
      output.setAttribute('aria-live', 'polite');
      controls.append(ask, F.settingsButton(data.lang));
      saved.after(output);
      feedback = F.attach({
        integration: 'choice-exercise', policySelection: data.ai.policySelection, id: 'choice-exercise-' + (cell.dataset.ctmId || cell.id),
        button: ask, output, uiLanguage: data.lang,
        contextRefs: () => data.ai.context.mode === 'none' ? '' : data.ai.context.refs,
        // The step with the solution is only for an answer that has had a hint. Without this, a student who picks
        // another option after three hints would get the solution at once.
        maxHintLevel: () => assessment?.status === 'correct' || asked === chosen().join('|') ? Infinity : lastHint(F, data),
        afterFeedback() {
          asked = chosen().join('|');
          if (reason()) reasonFor ||= asked;
        },
        getRequest({hintLevel}) {
          const ids = chosen();
          if (!ids.length) throw new Error(L.needChoice);
          return feedbackRequest(F, cell, data, {order, chosen: ids, reason: reason(), reasonIsOlder: !!reasonFor && reasonFor !== ids.join('|'),
            assessment: assessment && assessment.key === ids.join('|') ? assessment : null}, hintLevel);
        }
      });
    }

    if (reasonField) reasonField.addEventListener('input', () => {
      reasonFor = chosen().join('|');
      // A request to copy holds the reason as it was.
      if (feedback && !reply() && !waiting()) feedback.cancel({clearOutput: true});
    });
    if (!root.CTMStore) return;
    store = root.CTMStore.register({
      component: cell.dataset.ctmComponent, id: cell.dataset.ctmId, element: cell, source: cell.dataset.ctmSource,
      save: cell.dataset.ctmSave !== 'false', runtimeId: cell.dataset.ctmRuntimeId,
      read() {
        const ids = chosen(), why = reason(), older = why && reasonFor && reasonFor !== ids.join('|');
        if (!ids.length && !why) return null;
        // The text is for a student who comes back after the question has changed.
        return {selected: ids, text: textOf(ids), ...(why ? {reason: why} : {}), ...(older ? {reasonFor} : {})};
      },
      write(inputs) {
        select(Array.isArray(inputs.selected) ? inputs.selected : []);
        if (reasonField) reasonField.value = typeof inputs.reason === 'string' ? inputs.reason : '';
        reasonFor = typeof inputs.reasonFor === 'string' ? inputs.reasonFor : chosen().join('|');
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
    // The reason is not part of the grade: saving it keeps the result on the page, which changed() would withdraw. A
    // reason alone does not replace an answer to an earlier version of the question.
    if (reasonField) {
      let timer = null;
      const flush = () => { if (timer !== null) { clearTimeout(timer); timer = null; if (!older || chosen().length) store.flush({notify: false, result: graded}); } };
      reasonField.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(flush, 250); });
      reasonField.addEventListener('blur', flush);
      root.addEventListener('pagehide', flush);
    }
    const back = store.restore(), record = back.record;
    if (record?.result) {
      const status = {correct: UI.statusCorrect, partial: UI.statusPartial, wrong: UI.statusWrong}[record.result.status];
      saved.append(node('p', '', UI.lastChecked(new Date(record.result.at).toLocaleDateString(data.lang === 'nn' ? ['nn', 'nb'] : data.lang), status, Math.round(record.result.score * 100))
        + (back.outdated ? ' ' + UI.outdated : '')));
      // The result belongs to this very answer, so its notes and explanation come back with it.
      const ids = chosen(), again = grade(data.options, ids, data.partial);
      if (!back.outdated && ids.length && again.status === record.result.status) { present(again, ids); graded = record.result; }
    }
    if (back.state === 'changed' || back.state === 'withdrawn') {
      older = true;
      const old = node('details');
      const text = [].concat(record.inputs.text || [], record.inputs.reason || []).join('\n');
      old.append(node('summary', '', UI.sourceChanged + ' ' + UI.showSaved), node('pre', '', text));
      saved.append(old);
    }
  }

  root.ChoiceExercise = {setup, grade, shuffled, feedbackRequest, lastHint};
  root.CTMLayout.ready(() => document.querySelectorAll('.choice-exercise-cell').forEach(setup));
})(globalThis);

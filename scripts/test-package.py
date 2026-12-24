#!/usr/bin/env python3
"""Install the built archive into a fresh course and exercise its meta-filter.

CTM_LEGACY_AI_FEEDBACK: the extension folder of the last standalone
ai-feedback (0.8.1, ctm-libs 79103a6), prepared by
setup-feedback-integration.py --test or --test-package. Every text file is read
and written as UTF-8, as on Windows its code page would be used otherwise.
"""
from pathlib import Path
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

# The bootstrap (ctm-libs' file, copied by every component and by pyodide-interaktiv) prints the .tar.gz; the components' own messages print the .zip.
INSTALL = 'quarto add https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.tar.gz'
INSTALL_ZIP = INSTALL.replace('ctm-assessment.tar.gz', 'ctm-assessment.zip')
archive = Path(sys.argv[1]).resolve()
# Optional second argument: the ZIP build of the same package, which `quarto add <URL>` needs on Windows.
archive_zip = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
legacy = Path(os.environ.get('CTM_LEGACY_AI_FEEDBACK', ''))
assert (legacy / 'feedback-quarto.lua').is_file(), 'Set CTM_LEGACY_AI_FEEDBACK to the ai-feedback 0.8.1 extension folder'



# The same question with the package's default CAS (Maxima since 1.0).
MAXIMA_CARD = '''
```{#installed-maxima .stack-question}
#| label: installed-maxima
#| file: question.xml
#| question: Expand a product (form-sensitive)
#| feedback: false
```
'''

def version(folder):
    return re.search(r'(?m)^version:\s*(\S+)', (folder / '_extension.yml').read_text(encoding='utf-8')).group(1)


def render(course, expect_ok=True):
    env = os.environ.copy()
    # This temporary installation checks the archive before its generated
    # proposals have been reviewed. Normal course publishing still requires
    # approval; only this isolated fixture selects the explicit review mode.
    if (course / '_extensions/ctm-stack/question-variants.py').is_file():
        env['CTM_VARIANTS'] = 'review'
    # Quarto writes UTF-8; name it so the log also reads on Windows, whose default code page differs.
    result = subprocess.run(['quarto', 'render'], cwd=course, env=env, capture_output=True,
                            encoding='utf-8', errors='replace')
    if expect_ok:
        assert result.returncode == 0, result.stderr
    return result


def once(html, scripts, why=''):
    """Each (HTML dependency, file) is loaded by exactly one script tag."""
    for dependency, file in scripts:
        found = re.findall(r'<script[^>]*src="[^"]*/quarto-contrib/' + re.escape(dependency) + r'-\d[^/"]*/' + re.escape(file) + '"', html)
        assert len(found) == 1, f'{dependency}/{file} did not load exactly once ({len(found)}){why}'


def check_jsxgraph(extensions, html):
    """The CDN, Quarto and sandboxed STACK boards must use the same npm files."""
    metadata = json.loads((Path(__file__).resolve().parents[1] / 'integration/assets-board-metadata.json').read_bytes())
    release, = [item for item in metadata['archives'] if item['id'] == 'jsxgraph']
    stack = extensions / 'ctm-stack/stack-board'
    provenance = json.loads((stack / 'PROVENANCE.json').read_bytes())
    upstream = json.loads((extensions / 'jsxgraph/upstream-runtime.json').read_bytes())
    assert upstream['runtimeVersion'] == upstream['npm']['version'] == provenance['jsxgraph'] == release['version']
    assert upstream['npm']['tarball'] == provenance['npm']['tarball'] == release['url']
    assert upstream['npm']['integrity'] == provenance['npm']['integrity'] == release['integrity']
    frame, = re.findall(r'<iframe\b[^>]*\bsrc="data:text/html;base64,([^"]+)"', html)
    board = base64.b64decode(frame).decode('utf-8')
    base = 'https://cdn.jsdelivr.net/npm/jsxgraph@' + release['version'] + '/distrib/'
    for resource, local in [('js/jsxgraphcore.js', 'jsxgraphcore.min.js'), ('css/jsxgraph.css', 'jsxgraph.min.css')]:
        name = Path(resource).name
        url = base + name
        tag = f'src="{url}"' if name.endswith('.js') else f'@import url("{url}");'
        assert board.count(tag) == 1, 'Expected the pinned board resource ' + url
        bundled = (extensions / 'jsxgraph/resources' / resource).read_bytes()
        expected = provenance['npm']['files'][local]
        assert expected['from'] == 'package/distrib/' + name
        assert hashlib.sha256(bundled).hexdigest() == upstream['files']['resources/' + resource] == expected['sha256'], resource
        assert (stack / local).read_bytes() == bundled, local


# Cacheable files (D1): ctm-libs' runtime, catalogues and feedback, the components' own scripts.
SCRIPTS = [('ai-feedback', 'feedback-core.js'), ('ai-feedback', 'feedback-dom.js'), ('ai-feedback', 'ai-feedback.js'),
           ('ctm-runtime', 'pyodide-runtime.js'), ('ctm-locale', 'ctm-locale.js'), ('ctm-locale-math-exercise', 'math-exercise.js'),
           ('ctm-locale-py-exercise', 'py-exercise.js'), ('math-exercise', 'math-exercise.js'), ('py-exercise', 'py-exercise.js'),
           ('ctm-locale-choice-exercise', 'choice-exercise.js'), ('choice-exercise', 'choice-exercise.js')]

with tempfile.TemporaryDirectory(prefix='ctm-install-', dir=archive.parent) as temp:
    course = Path(temp)
    extensions = course / '_extensions'
    subprocess.run(['quarto', 'add', str(archive), '--no-prompt'], cwd=course, check=True)
    record = json.loads((extensions / 'ctm-assessment' / 'resolved-repos.json').read_text(encoding='utf-8'))
    assert set(record['repositories']) >= {'ctm-libs', 'math-exercise', 'ctm-stack', 'py-exercise', 'pyodide-interaktiv', 'jsxgraph'}, 'installed record incomplete'
    assert record['version'] == version(extensions / 'ctm-assessment'), 'the record names another package version'
    # ctm-libs: its library only. The ai-feedback alias (CTM Assessment 0.9
    # and 0.10) is no longer packaged (step 3, U3b; M5), and nothing else
    # installs an ai-feedback folder: not pyodide-interaktiv's forwarder (N1).
    assert record['repositories']['ctm-libs']['extensions'] == ['ctm-libs']
    # choice-exercise has no repository of its own: it comes from ctm-assessment, next to the package's own folder.
    assert record['repositories']['ctm-assessment']['extensions'] == ['ctm-assessment', 'choice-exercise']
    assert (extensions / 'choice-exercise/ctm-bootstrap.lua').read_bytes() == (extensions / 'math-exercise/ctm-bootstrap.lua').read_bytes()
    assert not (extensions / 'ai-feedback').exists(), 'the package must not install an ai-feedback folder'
    libs_version = version(extensions / 'ctm-libs')
    assert not (extensions / 'math-exercise' / 'feedback-loader.lua').exists()
    # pyodide-interaktiv 1.9 or later (consolidation step 3) loads ctm-libs
    # through the shared bootstrap (the build compares the copy) instead of its
    # own loader, and its scripts are cacheable files.
    pyodide = extensions / 'pyodide-interaktiv'
    pyodide_version = version(pyodide).strip('\'"')
    assert tuple(int(part) for part in re.findall(r'\d+', pyodide_version)[:2]) >= (1, 9), \
        f'pyodide-interaktiv {pyodide_version} does not run on ctm-libs; the package ships 1.9 or later'
    assert (pyodide / 'ctm-bootstrap.lua').is_file(), 'pyodide-interaktiv without its ctm-bootstrap.lua'
    assert not (pyodide / 'feedback-loader.lua').exists(), 'pyodide-interaktiv still has feedback-loader.lua'
    assert not any((pyodide / name).exists() for name in ('ctm-libs', 'ai-feedback', '_extensions')), 'the package must not install pyodide-interaktiv\'s shipped copies'
    SCRIPTS.extend([('ctm-worker', 'pyodide-worker.js'), ('ctm-locale-pyodide-interaktiv', 'pyodide-interaktiv.js'),
                    ('pyodide-interaktiv', 'qpyodide-locale.js'), ('pyodide-interaktiv', 'qpyodide-document-engine-initialization.js'),
                    ('pyodide-interaktiv', 'qpyodide-cell-classes.js'), ('pyodide-interaktiv-feedback', 'qpyodide-feedback.js')])
    # ctm-checkers, the Python checker library that math-exercise 0.11 and
    # later grade with: its folder with the manifest, the wheel it names and the
    # page script that carries that wheel.
    checkers = extensions / 'ctm-checkers'
    assert record['repositories']['ctm-checkers']['extensions'] == ['ctm-checkers']
    manifest = json.loads((checkers / 'checkers.json').read_text(encoding='utf-8'))
    wheel = (checkers / manifest['wheel']).read_bytes()
    assert hashlib.sha256(wheel).hexdigest() == manifest['sha256'], 'ctm-checkers: the wheel is not the one checkers.json names'
    payload = (checkers / manifest['script']).read_text(encoding='utf-8')
    carried = re.search(r"\bdata: '([A-Za-z0-9+/=]+)'", payload)
    assert 'sha256: ' + json.dumps(manifest['sha256']) in payload and carried and base64.b64decode(carried.group(1)) == wheel, \
        'ctm-checkers: the page script does not carry the wheel of checkers.json'
    # The package ships a math-exercise that grades with ctm-checkers (0.11
    # and later, by the version in its manifest): its page script loads on
    # every page with an exercise, once.
    math_version = version(extensions / 'math-exercise').strip('\'"')
    assert tuple(int(part) for part in re.findall(r'\d+', math_version)[:2]) >= (0, 11), \
        f'math-exercise {math_version} does not grade with ctm-checkers; the package ships 0.11 or later'
    SCRIPTS.append(('ctm-checkers', manifest['script']))
    stack = extensions / 'ctm-stack'
    # The online default CAS is Maxima since 1.0 (D4): with a staged runtime
    # (the builder's --test stages one), the same question renders as a
    # native card with the package's default.
    native = bool(os.environ.get('CTM_STACK_NATIVE_PACKAGE')) and (stack / 'stage-native.py').is_file()
    assert (stack / 'ctm-bootstrap.lua').read_bytes() == (extensions / 'math-exercise/ctm-bootstrap.lua').read_bytes()
    assert not (stack / 'worker.js').exists() and not (stack / 'vendor/matrix-input.js').exists()
    source = Path(os.environ['CTM_CHECKERS_SOURCE']) / 'examples/stack/polynomial-expansion.xml'
    shutil.copy2(source, course / 'question.xml')
    SCRIPTS.extend([('ctm-stack','ctm-stack.js'),('ctm-matrix-input','ctm-matrix-input.js')])
    (course / '_quarto.yml').write_text('project:\n  type: default\n  render: [example.qmd]\nfilters: [ctm-assessment]\npy-exercise:\n  feedback: true\npyodide:\n  feedback: true\n', encoding='utf-8')
    (course / 'example.qmd').write_text('''---
format: html
---

# A shared course

Use exact values.

```{#installed-stack .stack-question}
#| label: installed-stack
#| cas: sympy
#| file: question.xml
#| question: Expand a product (form-sensitive)
#| feedback: false
```
''' + (MAXIMA_CARD if native else '') + '''
::: {.ai-feedback}
Explain a half.
:::

```{.math-exercise}
#| context: none
Compute 2+2: _[4]
```

```{.py-exercise}
#| task: Return two.
def answer():
    return 0
## TESTS ##
assert answer() == 2
```

```{pyodide-python}
#| task: Print two.
print(0)
```

```{.jsxgraph width="400" height="250"}
var board = JXG.JSXGraph.initBoard(BOARDID, {boundingbox: [-2,2,2,-2]});
board.create('circle', [[0,0],1]);
```

```{.choice-exercise}
#| label: installed-choice
#| context: none
Which number is even?

1. [x] $4$
2. [ ] $5$
   > Divide it by two.

Four is two times two.
```
''', encoding='utf-8')
    render(course)
    html = (course / 'example.html').read_text(encoding='utf-8')
    for marker in ['ai-feedback-activity', 'math-exercise-cell', 'ctm-stack-data', 'py-exercise-cell', 'qpyodide-insertion-location-', '<iframe', 'choice-exercise-cell']:
        assert marker in html, marker + ' missing after archive installation'
    check_jsxgraph(extensions, html)
    if native:
        assert 'installed-maxima' in html, 'the default (Maxima) STACK card is missing'
        assert 'ctm-stack-native' in html, 'a Maxima card loads the native runtime'
        once(html, [('ctm-stack-runtime', 'runtime-files.js')])
    # Scripts are cacheable files, each once per page, none inlined (D1).
    once(html, SCRIPTS)
    assert 'var ME_CFG =' not in html, 'math-exercise must not inline its bundle'
    assert 'ai-feedback-' + libs_version + '/' in html
    # Author tests run against the checker wheel installed from this archive.
    # Built-in declarative grading requires the shared question-test API.
    config = (course / '_quarto.yml').read_text(encoding='utf-8')
    (course / '_quarto.yml').write_text(
        'project:\n  type: default\n  render: [author-tests.qmd]\nfilters: [ctm-assessment]\n', encoding='utf-8')
    author_tests = '''---
format: html
---

```{math-exercise}
#| label: packaged-numeric-author-test
#| mode: numeric
#| tolerance: 0.01
#| tests:
#|   - name: PACKAGED_NUMERIC_ASSERTION
#|     answers: ['raw("0.501")']
#|     expect: correct
Answer: _[1/2].
```

```{math-exercise}
#| label: packaged-legacy-author-test
#| mode: custom
#| checker: |
#|   def check(response, symbols):
#|       return {"correct": True}
#| tests: |
#|   def test(check, symbols):
#|       assert check({"expressions": []}, symbols)["correct"], "PACKAGED_LEGACY_ASSERTION"
Answer: _[].
```
'''
    author_page = course / 'author-tests.qmd'
    author_page.write_text(author_tests, encoding='utf-8')
    render(course)
    author_html = (course / 'author-tests.html').read_text(encoding='utf-8')
    for label in ('packaged-numeric-author-test', 'packaged-legacy-author-test'):
        assert label in author_html, label + ' missing from the installed-package fixture'
    assert 'PACKAGED_NUMERIC_ASSERTION' not in author_html and 'PACKAGED_LEGACY_ASSERTION' not in author_html
    for original, mutation, label, assertion in (
        ('raw("0.501")', 'raw("9")', 'packaged-numeric-author-test', 'PACKAGED_NUMERIC_ASSERTION'),
        ('assert check(', 'assert not check(', 'packaged-legacy-author-test', 'PACKAGED_LEGACY_ASSERTION'),
    ):
        changed = author_tests.replace(original, mutation)
        assert changed != author_tests, 'the authored-test mutation must alter the real fixture'
        author_page.write_text(changed, encoding='utf-8')
        failed = render(course, expect_ok=False)
        diagnostic = failed.stdout + failed.stderr
        assert failed.returncode != 0 and label in diagnostic and assertion in diagnostic, diagnostic
    author_page.write_text(author_tests, encoding='utf-8')
    (course / '_quarto.yml').write_text(config, encoding='utf-8')
    # The pre-ast filter that keeps tab-heading ids is installed with the
    # package, at the path a course's _quarto.yml names (step 4).
    config = (course / '_quarto.yml').read_text(encoding='utf-8')
    (course / '_quarto.yml').write_text('project:\n  type: default\n  render: [tabs.qmd]\nfilters:\n'
                                        '  - path: _extensions/ctm-assessment/tab-ids.lua\n    at: pre-ast\n  - ctm-assessment\n', encoding='utf-8')
    (course / 'tabs.qmd').write_text('---\nformat: html\n---\n\n::: {.panel-tabset}\n\n## One\n\nFirst.\n\n'
                                     '## 3.5 Polynomer {#uke3-del5}\n\nSecond.\n\n:::\n', encoding='utf-8')
    render(course)
    tabs = (course / 'tabs.html').read_text(encoding='utf-8')
    assert '<div id="uke3-del5" class="ctm-tab-target">' in tabs and 'ctm-nav.js' in tabs, 'tab-ids.lua: the tab-heading id is not kept'
    (course / '_quarto.yml').write_text(config, encoding='utf-8')
    # A course may also hold separately added copies (`quarto add Erasmus-CTM/...`
    # installs under an owner folder): the components, a standalone
    # pyodide-interaktiv with its forwarder, and an old ai-feedback alias. The
    # package keeps using its own set.
    for name in ['ctm-libs', 'math-exercise', 'py-exercise', 'pyodide-interaktiv', 'choice-exercise']:
        shutil.copytree(extensions / name, extensions / 'Erasmus-CTM' / name)
    shutil.copytree(legacy, extensions / 'Erasmus-CTM' / 'ai-feedback')
    render(course)
    html = (course / 'example.html').read_text(encoding='utf-8')
    once(html, SCRIPTS, ' next to standalone copies')
    frames = ' '.join(base64.b64decode(m).decode('utf8', 'replace') for m in re.findall(r'data:text/html;base64,([A-Za-z0-9+/=]+)', html))
    pins = (extensions / 'ctm-assessment' / 'jsxgraph-pins.yml').read_text(encoding='utf-8')
    board_script, = re.findall(r'(?m)^\s*src_jxg:\s*(\S+)\s*$', pins)
    assert board_script in frames, 'JSXGraph boards do not load the exact installed package library URL'
    # Every folder of every repository has its licence: its own file, or its repository's under licenses/.
    for folder in (folder for spec in record['repositories'].values() for folder in spec['extensions']):
        shipped = (extensions / 'ctm-assessment' / 'licenses' / (folder + '.txt')).is_file()
        assert shipped or any(p.name.upper().startswith(('LICENSE', 'COPYING')) for p in (extensions / folder).iterdir() if p.is_file()), folder + ' licence not installed'
    # `quarto add` installs only _extensions/: the package's own NOTICE, the NOTICE of each component, and the licence
    # text of coi-serviceworker.js (MIT, Guido Zuidhof) are inside it, and the record names what was copied.
    licences = extensions / 'ctm-assessment' / 'licenses'
    own_notice = licences / 'ctm-assessment-NOTICE.txt'
    assert own_notice.is_file() and 'notices of derived and vendored material' in own_notice.read_text(encoding='utf-8'), 'the package NOTICE is not installed'
    assert record['extension_sha256']['ctm-assessment']['licenses/ctm-assessment-NOTICE.txt'] == hashlib.sha256(own_notice.read_bytes()).hexdigest()
    for name, spec in record['repositories'].items():
        without = [folder for folder in spec['extensions'] if not any(p.name.upper().startswith('NOTICE') for p in (extensions / folder).iterdir())]
        if without and (licences / (name + '-NOTICE.txt')).is_file():
            assert record['extension_sha256']['ctm-assessment']['licenses/' + name + '-NOTICE.txt'] == hashlib.sha256((licences / (name + '-NOTICE.txt')).read_bytes()).hexdigest(), name
    def licence_texts():
        """Only licence files count: LICENSE*, COPYING*, *.LICENSE and anything in a LICENSES/ (or licenses/) folder, except the `*-NOTICE.txt` copies of component NOTICEs."""
        for p in sorted(extensions.rglob('*')):
            if p.is_file() and p.stat().st_size < 100000 and not p.name.upper().endswith('-NOTICE.TXT') and (p.name.upper().startswith(('LICENSE', 'COPYING')) or p.name.upper().endswith('.LICENSE')
                                                              or any(part.upper() == 'LICENSES' for part in p.relative_to(extensions).parts[:-1])):
                yield p.read_text(encoding='utf-8', errors='replace')
    needs_texts = [(('Copyright (c) 2021 Guido Zuidhof', 'Permission is hereby granted'), 'runtime/coi-serviceworker.js', 'coi-serviceworker.js (MIT, Guido Zuidhof)')]
    needs_texts += [(words, 'feedback/anthropic-sdk.js', 'anthropic-sdk.js: ' + words[0]) for words in (
        # The SDK bundle holds the SDK's own copy of qs (BSD-3-Clause), the SDK's LICENSE-MIT, the vendored partial-json-parser and the code modified from host-environment.
        ('Copyright (c) 2014, Nathan LaFreniere and other', 'Redistributions in binary form must reproduce'),
        ('MIT License below still applies', 'Permission is hereby granted'),
        ('Copyright (c) 2017 indgov', 'Permission is hereby granted'),
        ('Copyright (c) 2015 James Messinger', 'Permission is hereby granted'))]
    for words, needs, what in needs_texts:
        if (extensions / 'ctm-libs' / needs).is_file():
            assert any(all(word in text for word in words) for text in licence_texts()), what + ' is installed without its licence text'
    # Standalone copies may be older or newer than the package: an old
    # standalone ai-feedback 0.8.1 and a newer ctm-libs under Erasmus-CTM/ are
    # ignored; the page uses the package's ctm-libs.
    assert version(extensions / 'Erasmus-CTM' / 'ai-feedback') == '0.8.1'
    standalone = extensions / 'Erasmus-CTM' / 'ctm-libs' / '_extension.yml'
    standalone.write_text(re.sub(r'(?m)^version:.*$', 'version: 9.9.9', standalone.read_text(encoding='utf-8')), encoding='utf-8')
    # A JSXGraph added with `quarto add` lands inside the package's copy: warned about, harmless.
    nested = extensions / 'jsxgraph' / 'jsxgraph'
    shutil.copytree(extensions / 'jsxgraph', nested, ignore=shutil.ignore_patterns('jsxgraph'))
    result = render(course)
    assert 'separately added JSXGraph extension was installed inside' in result.stderr, result.stderr
    html = (course / 'example.html').read_text(encoding='utf-8')
    assert 'ai-feedback-0.8.1' not in html and 'ai-feedback-9.9.9' not in html and 'ai-feedback-' + libs_version + '/' in html, \
        'the package must keep its own ctm-libs'
    once(html, SCRIPTS, ' next to an old ai-feedback and a newer ctm-libs')
    shutil.rmtree(nested)
    # One page combining the old standalone ai-feedback 0.8.1 with the
    # package's components stops clearly: a page uses one version.
    (course / '_quarto.yml').write_text('project:\n  type: default\n  render: [mixed.qmd]\nfilters: [Erasmus-CTM/ai-feedback, math-exercise, py-exercise]\npy-exercise:\n  feedback: true\n', encoding='utf-8')
    (course / 'mixed.qmd').write_text('''---
format: html
---

```{math-exercise}
#| context: none
Compute 2+2: _[4]
```

```{py-exercise}
#| task: Return two.
def answer():
    return 0
## TESTS ##
assert answer() == 2
```
''', encoding='utf-8')
    result = render(course, expect_ok=False)
    assert result.returncode != 0 and 'combines filters that use different ai-feedback versions' in result.stderr, result.stderr
    assert 'remove ai-feedback from filters: and delete the old folder.' in result.stderr, result.stderr
    # Without ctm-checkers, a page with a math exercise stops with the install
    # command; a page without one renders.
    away = course / 'ctm-checkers-away'
    shutil.move(extensions / 'ctm-checkers', away)
    (course / 'python.qmd').write_text('---\nformat: html\n---\n\n```{py-exercise}\n#| task: Return two.\n'
                                       'def answer():\n    return 2\n## TESTS ##\nassert answer() == 2\n```\n', encoding='utf-8')
    for page in ('mixed.qmd', 'python.qmd'):
        (course / '_quarto.yml').write_text(f'project:\n  type: default\n  render: [{page}]\nfilters: [ctm-assessment]\n', encoding='utf-8')
        result = render(course, expect_ok=page == 'python.qmd')
        if page == 'mixed.qmd':
            # ctm-libs prints the .zip install command (the bootstrap hint below keeps the .tar.gz for now).
            assert result.returncode != 0 and 'needs ctm-checkers' in result.stderr and INSTALL_ZIP in result.stderr, result.stderr
    shutil.move(away, extensions / 'ctm-checkers')
    # The migration command ships with the package. It moves the separately
    # added copies (still in Erasmus-CTM/ here) aside, repairs the filters entries
    # that would stop the build (ai-feedback), and `--undo` brings everything back.
    migrate = extensions / 'ctm-assessment' / 'migrate-project.py'
    assert migrate.is_file(), 'the package must install migrate-project.py'
    assert record['extension_sha256']['ctm-assessment']['migrate-project.py'] == hashlib.sha256(migrate.read_bytes()).hexdigest(), \
        'resolved-repos.json must record the installed migrate-project.py'
    # The rules for AI agents ship with the package, so an agent in a course reads those of the installed version.
    agents = extensions / 'ctm-assessment' / 'AGENTS.md'
    assert agents.is_file(), 'the package must install AGENTS.md'
    assert record['extension_sha256']['ctm-assessment']['AGENTS.md'] == hashlib.sha256(agents.read_bytes()).hexdigest(), \
        'resolved-repos.json must record the installed AGENTS.md'
    def migrate_project(*flags):
        return subprocess.run([sys.executable, str(migrate), '--project', str(course), *flags], capture_output=True, text=True)
    old_filters = 'project:\n  type: default\n  render: [mixed.qmd]\nfilters: [Erasmus-CTM/math-exercise, Erasmus-CTM/ai-feedback, Erasmus-CTM/py-exercise]\n'
    (course / '_quarto.yml').write_text(old_filters, encoding='utf-8')
    folders = lambda: sorted(p.relative_to(extensions).as_posix() for p in extensions.rglob('_extension.yml'))  # noqa: E731
    installed_before = folders()
    checked = migrate_project('--check')
    assert checked.returncode == 1 and 'Erasmus-CTM/math-exercise' in checked.stdout, checked.stdout + checked.stderr
    assert migrate_project('--dry-run', '--filters').returncode == 0 and folders() == installed_before, 'a dry run must change nothing'
    assert (course / '_quarto.yml').read_text(encoding='utf-8') == old_filters
    # The default run: only what stops the build or relies on Quarto finding an extension by its name.
    moved = migrate_project()
    assert moved.returncode == 0, moved.stdout + moved.stderr
    assert not (extensions / 'Erasmus-CTM').exists(), 'the old copies must be moved away'
    assert (course / '_quarto.yml').read_text(encoding='utf-8').endswith('filters: [math-exercise, ctm-libs, py-exercise]\n'), (course / '_quarto.yml').read_text(encoding='utf-8')
    backup, = (course / '.ctm-migration-backup').iterdir()
    assert (backup / 'files/_extensions/Erasmus-CTM/ai-feedback/_extension.yml').is_file()
    assert (backup / 'files/_quarto.yml').read_text(encoding='utf-8') == old_filters and (backup / 'README.txt').is_file()
    assert set(folders()) == {name for name in installed_before if not name.startswith('Erasmus-CTM/')}, 'only the old copies may disappear'
    assert migrate_project('--check').returncode == 0
    render(course)  # builds with the package alone
    assert 'math-exercise-cell' in (course / 'mixed.html').read_text(encoding='utf-8')
    assert 'Nothing to do' in migrate_project().stdout, 'a second run does nothing'
    undone = migrate_project('--undo')
    assert undone.returncode == 0, undone.stdout + undone.stderr
    assert folders() == installed_before and (course / '_quarto.yml').read_text(encoding='utf-8') == old_filters, '--undo must bring everything back'
    # `--filters` collapses the CTM entries to the package.
    moved = migrate_project('--filters')
    assert moved.returncode == 0, moved.stdout + moved.stderr
    assert (course / '_quarto.yml').read_text(encoding='utf-8').endswith('filters: [ctm-assessment]\n'), (course / '_quarto.yml').read_text(encoding='utf-8')
    assert migrate_project('--check', '--filters').returncode == 0
    render(course)
    assert 'math-exercise-cell' in (course / 'mixed.html').read_text(encoding='utf-8')
    assert migrate_project('--undo').returncode == 0 and folders() == installed_before  # the next checks need the copies back
    shutil.rmtree(course / '.ctm-migration-backup')
    # Without ctm-libs, a component stops with the install command (decision 3).
    shutil.rmtree(extensions / 'Erasmus-CTM')
    shutil.rmtree(extensions / 'ctm-libs')
    for filters in ('math-exercise', 'py-exercise', 'pyodide-interaktiv', 'choice-exercise'):
        (course / '_quarto.yml').write_text(f'project:\n  type: default\n  render: [mixed.qmd]\nfilters: [{filters}]\n', encoding='utf-8')
        result = render(course, expect_ok=False)
        assert result.returncode != 0 and 'needs its library ctm-libs' in result.stderr and INSTALL in result.stderr, result.stderr
    (course / '_quarto.yml').write_text('project:\n  type: default\n  render: [mixed.qmd]\nfilters: [ctm-assessment]\n', encoding='utf-8')
    assert render(course, expect_ok=False).returncode != 0, 'the package must not render without ctm-libs'
# The ZIP build is the archive `quarto add <URL>` can unpack on Windows: it must install
# the same folders and the same files as the .tar.gz.
if archive_zip is not None:
    def installed(root):
        return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted((root / '_extensions').rglob('*')) if path.is_file()}
    with tempfile.TemporaryDirectory(prefix='ctm-install-tar-', dir=archive.parent) as tar_dir:
        with tempfile.TemporaryDirectory(prefix='ctm-install-zip-', dir=archive.parent) as zip_dir:
            for target, source in ((Path(tar_dir), archive), (Path(zip_dir), archive_zip)):
                (target / '_quarto.yml').write_text('project:\n  type: default\n', encoding='utf-8')
                subprocess.run(['quarto', 'add', str(source), '--no-prompt'], cwd=target, check=True)
            assert installed(Path(tar_dir)) == installed(Path(zip_dir)), 'the ZIP installs other files than the .tar.gz'
print('Installable archive passed: migrate-project.py moves separately added copies aside, repairs their filters and undoes itself; all six components render from a fresh course with one copy of each script, no ai-feedback folder, '
      'also next to standalone copies (an old ai-feedback 0.8.1, a newer ctm-libs, a standalone pyodide-interaktiv); '
      'an old ai-feedback listed with the package stops; '
      'without ctm-libs a component stops with the install command; JSXGraph release line and licence notices; '
      'tab-ids.lua keeps tab-heading ids at pre-ast.')

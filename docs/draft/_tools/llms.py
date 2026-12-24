#!/usr/bin/env python3
"""Write llms.txt, llms-full.txt and plain Markdown copies of the pages into the built site.

    python docs/draft/_tools/llms.py [--project docs/draft] [--site docs/draft/_site] [--base-url URL]

build.py runs this after Quarto has rendered the site. It reads the page sources (.qmd) and writes:

* `md/<section>/<page>.md`  one plain Markdown file per page: the header becomes a title, every `{{< include >}}`
  is written out, an example file shows as a code block with its source, and links to other pages point at the other Markdown files;
* `llms.txt`       an index of those files for an AI agent (the llms.txt convention: a title, a summary, and linked lists);
* `llms-full.txt`  the agent guide, the quick starts and the reference pages in one file.

An include that cannot be found, or a page without a title, stops the script: nothing half-written is published.
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
BASE_URL = 'https://erasmus-ctm.github.io/ctm-assessment/docs/'
SKIP = {'_site', '_extensions', '.private-extensions', '_generated', '.quarto', '_freeze', '_ctm-stack-native', '_tools', '_styles', '_includes', '_filters', '_examples', '_variants'}

HEADER = re.compile(r'\A---\n(.*?)\n---\n', re.S)
INCLUDE = re.compile(r'^\{\{<\s*include\s+(\S+?)\s*>\}\}[ \t]*$', re.M)
PANEL = re.compile(r'^::: \{\.example-file src="([^"]+)"(?: lang="([^"]+)")?\}(?:\n(.*?))?\n:::[ \t]*$', re.S | re.M)
LINK = re.compile(r'(\]\()([^)\s]+)(\))')
TRY_IT = re.compile(r'^Try it above\. ', re.M)
COMMENT = re.compile(r'<!--.*?-->\n*', re.S)

INTRO = ('CTM Assessment adds exercises, multiple choice, STACK questions, Python editors and AI feedback to Quarto pages. '
         'This is the documentation for teachers, and for AI agents that write pages for them.')
AGENT_NOTE = ('In a course repository, read `_extensions/ctm-assessment/AGENTS.md` first: it holds the rules for the version '
              'the course uses. This site may describe a newer version.')


class LlmsError(Exception):
    pass


def split(path):
    """(header as a dict, body) of a page."""
    text = Path(path).read_text(encoding='utf-8')
    found = HEADER.match(text)
    if not found:
        return {}, text
    return (yaml.safe_load(found.group(1)) or {}), text[found.end():]


def fence(text, language='markdown'):
    """The text as a code block with a fence that cannot end inside it."""
    longest = max([len(m) for m in re.findall(r'`+', text)] + [2])
    ticks = '`' * (longest + 1)
    return '%s%s\n%s\n%s' % (ticks, language, text.rstrip('\n'), ticks)


def read_include(name, source, project, seen):
    target = (source.parent / name).resolve()
    if not target.is_file():
        raise LlmsError('%s: the include %s does not exist' % (source.relative_to(project), name))
    if target in seen:
        raise LlmsError('%s: the include %s includes itself' % (source.relative_to(project), name))
    return target


def expand(body, source, project, seen=()):
    """The body with every include written out. Example files become code blocks."""
    seen = tuple(seen) + (source.resolve(),)

    def example(path, language):
        """An example file as a code block. Its own includes and panels are written out first."""
        text = path.read_text(encoding='utf-8')
        if path.suffix == '.qmd':
            text = expand(text, path, project, seen)
        return fence(text, language or 'markdown') if path.suffix in ('.qmd', '.yml', '.yaml', '.py') else text

    def panel(found):
        src, language = found.group(1), found.group(2)
        target = (project / src).resolve()
        if not target.is_file():
            raise LlmsError('%s: the example file %s does not exist' % (source.relative_to(project), src))
        return 'Example file `%s`:\n\n%s' % (src, example(target, language))

    body = PANEL.sub(panel, body)

    def include(found):
        target = read_include(found.group(1), source, project, seen)
        text = split(target)[1] if target.suffix == '.qmd' and HEADER.match(target.read_text(encoding='utf-8')) else target.read_text(encoding='utf-8')
        relative = target.relative_to(project).parts
        if relative[0] == '_examples':
            return example(target, 'markdown').rstrip('\n')
        if relative[0] == '_generated':
            return COMMENT.sub('', text).strip('\n')
        if target.suffix in ('.yml', '.yaml'):
            return text.rstrip('\n')
        return expand(text, target, project, seen).strip('\n')

    return INCLUDE.sub(include, body)


def pages(project):
    """Every page of the site: (path relative to the project, header, source path), in reading order."""
    config = yaml.safe_load((project / '_quarto.yml').read_text(encoding='utf-8'))
    sections = [item['href'].split('/')[0] for item in config['website']['navbar']['left']]
    sections += [entry['href'].split('/')[0] for item in config['website']['navbar'].get('right', []) for entry in item.get('menu', [])]
    sections = list(dict.fromkeys(sections))
    found = {}
    for path in sorted(project.rglob('*.qmd')):
        parts = path.relative_to(project).parts
        if parts[0] in SKIP or parts[0].startswith(('.', '_')):
            continue
        found[path.relative_to(project).as_posix()] = path
    ordered = []
    for section in sections:
        index = found.get(section + '/index.qmd')
        mentioned = []
        if index is not None:
            mentioned = [m for m in dict.fromkeys(re.findall(r'\]\(([A-Za-z0-9_-]+)\.qmd', index.read_text(encoding='utf-8')))]
        names = [section + '/index.qmd'] + [section + '/%s.qmd' % m for m in mentioned if section + '/%s.qmd' % m in found]
        names += sorted(n for n in found if n.startswith(section + '/') and n not in names)
        ordered += [n for n in names if n in found and n not in ordered]
    ordered += sorted(n for n in found if n not in ordered and '/' not in n)  # the home page
    return [(n, split(found[n])[0], found[n]) for n in ordered]


def md_name(relative):
    return 'md/' + relative[:-len('.qmd')] + '.md'


def rewrite_links(text, source, project, known, base):
    """Links to other pages point at their Markdown copy; other links to files of the site become full addresses."""
    def one(found):
        target = found.group(2)
        if re.match(r'^([a-z][a-z0-9+.-]*:|#|/)', target):
            return found.group(0)
        path, _, fragment = target.partition('#')
        if not path:
            return found.group(0)
        resolved = (source.parent / path).resolve()
        try:
            relative = resolved.relative_to(project.resolve()).as_posix()
        except ValueError:
            return found.group(0)
        if relative in known:
            return found.group(1) + base + md_name(relative) + ('#' + fragment if fragment else '') + found.group(3)
        if resolved.exists() and not relative.endswith('.qmd'):
            return found.group(1) + base + relative + ('#' + fragment if fragment else '') + found.group(3)
        return found.group(0)
    out, open_fence = [], None
    for line in text.split('\n'):
        opening = re.match(r'^[ \t]*(`{3,}|~{3,})', line)
        if open_fence:
            if opening and opening.group(1)[0] == open_fence[0] and len(opening.group(1)) >= len(open_fence) and not line.strip()[len(opening.group(1)):].strip():
                open_fence = None
            out.append(line)
        elif opening:
            open_fence = opening.group(1)
            out.append(line)
        else:
            out.append(LINK.sub(one, line))
    return '\n'.join(out)


def render_page(relative, header, source, project, known, base):
    title = header.get('title')
    if not title:
        raise LlmsError('%s has no title' % relative)
    body = expand(split(source)[1], source, project)
    body = rewrite_links(body, source, project, known, base)
    body = body.replace('{{{<', '{{<').replace('>}}}', '>}}')  # Quarto's escaped shortcode, as the page shows it
    body = TRY_IT.sub('On the site: ', body)  # the examples run on the site, not in a text file
    lines = ['# %s' % title, '']
    if header.get('description'):
        lines += ['> %s' % header['description'], '']
    lines.append(body.strip('\n'))
    return '\n'.join(lines).rstrip('\n') + '\n'


def group(relative):
    section = relative.split('/')[0]
    if relative.startswith('agents/'):
        return 'For AI agents'
    if section == 'start':
        return 'Quick starts'
    if relative.endswith('/reference.qmd'):
        return 'Reference'
    if section in ('help', 'contributing') or '/' not in relative:
        return 'Optional'
    return 'Guides'


FULL = ('agents/', 'start/')
FULL_REFERENCE = ('math/reference.qmd', 'python/reference.qmd', 'choice/reference.qmd', 'stack/reference.qmd', 'explore/reference.qmd', 'feedback/reference.qmd', 'jsxgraph/reference.qmd')


def index_text(entries, base):
    lines = ['# CTM Assessment documentation', '', '> ' + INTRO, '', AGENT_NOTE, '',
             'Every page is plain Markdown, with includes written out. [llms-full.txt](%sllms-full.txt) joins the agent guide, '
             'the quick starts and the reference pages in one file.' % base, '']
    for name in ('For AI agents', 'Quick starts', 'Guides', 'Reference', 'Optional'):
        rows = [(rel, header) for rel, header in entries if group(rel) == name]
        if not rows:
            continue
        lines += ['## ' + name, '']
        for rel, header in rows:
            description = str(header.get('description') or '').strip()
            lines.append('- [%s](%s%s)%s' % (header['title'], base, md_name(rel), ': ' + description if description else ''))
        lines.append('')
    return '\n'.join(lines).rstrip('\n') + '\n'


def full_text(entries, texts, base):
    chosen = [(rel, header) for rel, header in entries if rel.startswith(FULL) or rel in FULL_REFERENCE]
    lines = ['# CTM Assessment documentation, full text', '', '> ' + INTRO, '', AGENT_NOTE, '',
             'This file joins the agent guide, the quick starts and the reference pages. The other pages are listed in [llms.txt](%sllms.txt).' % base, '']
    for rel, header in chosen:
        lines += ['', '---', '', 'Source: %s%s' % (base, md_name(rel)), '', texts[rel].rstrip('\n'), '']
    return '\n'.join(lines).rstrip('\n') + '\n'


def write(project, site, base=BASE_URL):
    """Write the files into the built site. Returns the names of the Markdown copies."""
    project, site = Path(project).resolve(), Path(site).resolve()
    if not base.endswith('/'):
        base += '/'
    listed = pages(project)
    known = {rel for rel, _, _ in listed}
    texts = {rel: render_page(rel, header, source, project, known, base) for rel, header, source in listed}
    for rel, text in texts.items():
        out = site / md_name(rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding='utf-8')
    entries = [(rel, header) for rel, header, _ in listed]
    (site / 'llms.txt').write_text(index_text(entries, base), encoding='utf-8')
    (site / 'llms-full.txt').write_text(full_text(entries, texts, base), encoding='utf-8')
    return sorted(texts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project', type=Path, default=PROJECT)
    parser.add_argument('--site', type=Path, help='the built site (default: PROJECT/_site)')
    parser.add_argument('--base-url', default=BASE_URL, help='where the site is served (default: %(default)s)')
    args = parser.parse_args(argv)
    try:
        names = write(args.project, args.site or args.project / '_site', args.base_url)
    except LlmsError as error:
        print('llms.py: %s' % error, file=sys.stderr)
        return 1
    print('Wrote llms.txt, llms-full.txt and %d Markdown pages into %s' % (len(names), args.site or args.project / '_site'))
    return 0


if __name__ == '__main__':
    sys.exit(main())

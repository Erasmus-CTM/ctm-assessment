"""GitHub operations for the course's variant review. Run with python -I.

The write job runs only this script from the main commit. It consumes data
from this run's read-only build and never imports a course or a pull request.
"""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys


PREVIEW = '.github/ctm/review.md'
TITLE = '# Check the proposed questions\n'
BOT = 'github-actions[bot]'
SHA = re.compile('[0-9a-f]{40}')
HISTORY = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\.yml')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rest(method, path, data=None):
    connection = http.client.HTTPSConnection('api.github.com', timeout=60)
    try:
        connection.request(method, '/repos/' + os.environ['GITHUB_REPOSITORY'] + path,
                           body=json.dumps(data) if data is not None else None, headers={
                               'User-Agent': 'ctm-course-review',
                               'Accept': 'application/vnd.github+json',
                               'Content-Type': 'application/json',
                               'Authorization': 'Bearer ' + os.environ['GITHUB_TOKEN'],
                               'X-GitHub-Api-Version': '2022-11-28'})
        response = connection.getresponse()
        if response.status == 404 and method == 'GET' and path.startswith('/contents/_variants/'):
            return None
        if not 200 <= response.status < 300:
            raise ValueError(f'GitHub returned {response.status} for {method} {path}')
        return json.load(response)
    finally:
        connection.close()


def main_commit(api, base):
    require(SHA.fullmatch(base) and api('GET', '/git/ref/heads/main')['object']['sha'] == base,
            'The course has changed. Use the review for the latest push to main.')


def preview_text(content):
    text = content.decode('utf-8')
    require(text.startswith(TITLE), 'Expected the generated review page.')
    return text


def branch(base):
    return 'ctm-variants/' + base


def make_commit(api, parent, changes, message):
    tree = api('GET', '/git/commits/' + parent)['tree']['sha']
    new_tree = api('POST', '/git/trees', {'base_tree': tree, 'tree': changes})
    return api('POST', '/git/commits', {
        'parents': [parent], 'tree': new_tree['sha'], 'message': message})['sha']


def file_change(path, text):
    return {'path': path, 'type': 'blob', 'mode': '100644', 'content': text}


def propose(api, event, directory):
    require(event['ref'] == 'refs/heads/main' and not event['deleted'], 'Expected a push to main.')
    base = event['after']
    main_commit(api, base)
    path = directory / 'review.md'
    require(list(directory.iterdir()) == [path] and path.is_file() and not path.is_symlink(),
            'Expected just review.md from the course build.')
    text = preview_text(path.read_bytes())
    repo = event['repository']['full_name']
    name = branch(base)
    owner = repo.split('/')[0]
    existing = api('GET', f'/pulls?state=open&base=main&head={owner}:{name}')
    if existing:
        require(len(existing) == 1 and existing[0]['user']['login'] == BOT,
                'A pull request already uses this review branch.')
        return existing[0]['html_url']
    head = make_commit(api, base, [file_change(PREVIEW, text)], 'Show the proposed questions')
    main_commit(api, base)
    api('POST', '/git/refs', {'ref': 'refs/heads/' + name, 'sha': head})
    body = (f'[Read the proposed questions and answers](https://github.com/{repo}/blob/{head}/{PREVIEW}).\n\n'
            'If every proposal is suitable, open **Files changed**, choose **Review changes**, '
            'select **Approve** and submit the review. This approves all listed proposals. '
            'If one needs a correction, change the lesson on main and review the new proposals.\n\n'
            'Wait for the saved approvals to replace the preview here. Then merge this pull request '
            'to publish the course. The current site stays online until then.')
    pull = api('POST', '/pulls', {'head': name, 'base': 'main', 'body': body,
                                  'title': 'Check the proposed question variants'})
    return pull['html_url']


def verify(api, event):
    """Bind one submitted review to the current bot pull, course and reviewer."""
    pull = event['pull_request']
    base, head = pull['base']['sha'], pull['head']['sha']
    review = event['review']
    user = review['user']
    login = user['login']
    require(event['action'] == 'submitted' and review['state'].lower() == 'approved'
            and review['commit_id'] == head and SHA.fullmatch(head)
            and user['type'] == 'User' and event['sender']['id'] == user['id']
            and re.fullmatch('[A-Za-z0-9_-]{1,100}', login),
            'Only a submitted approval by a person on the displayed commit counts.')
    main_commit(api, base)
    path = '/pulls/' + str(int(pull['number']))
    current = api('GET', path)
    repo = event['repository']['id']
    require(current['state'] == 'open' and not current['draft']
            and current['user']['login'] == BOT and current['user']['type'] == 'Bot'
            and current['base']['repo']['id'] == current['head']['repo']['id'] == repo
            and current['base']['ref'] == 'main' and current['base']['sha'] == base
            and current['head']['ref'] == branch(base) and current['head']['sha'] == head
            and current['commits'] == current['changed_files'] == 1,
            'This pull request no longer contains only the proposed questions for this course.')
    saved = api('GET', path + '/reviews/' + str(int(review['id'])))
    require(saved['state'] == 'APPROVED' and saved['commit_id'] == head
            and saved['user']['id'] == user['id'] and saved['user']['login'] == login
            and saved['user']['type'] == 'User', 'The original approval is no longer valid.')
    access = api('GET', '/collaborators/' + login + '/permission')
    require(access['user']['id'] == user['id'] and access['permission'] in ('write', 'maintain', 'admin'),
            'The reviewer must still have write access to this course.')
    return base, head, login


def blob(api, blob_id):
    require(SHA.fullmatch(blob_id), 'Invalid file reference.')
    data = api('GET', '/git/blobs/' + blob_id)
    raw = base64.b64decode(data['content'])
    require(hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest() == blob_id,
            'A file differs from the approved commit.')
    return raw


def approved_page(api, base, head):
    commit = api('GET', '/commits/' + head)
    files = commit['files']
    require([p['sha'] for p in commit['parents']] == [base]
            and len(files) == 1 and files[0]['filename'] == PREVIEW and files[0]['status'] == 'added',
            'The approved commit must add only the review page directly to the current course.')
    raw = blob(api, files[0]['sha'])
    preview_text(raw)
    return raw


def proposals(page):
    # The scanner indents all authored text. Only its own headings and
    # record lines start at column one. Different draws may have equal hashes.
    groups = {}
    for section in page.decode('utf-8').split('\n## ')[1:]:
        label, _, body = section.partition('\n')
        leases = re.findall(r'^History: (new|[0-9a-f]{64})$', body, re.M)
        rows = re.findall(r'^Tests passed[.] Record `([0-9a-f]{16})` · `[0-9a-f]{64}` · `([0-9a-f]{64})`$', body, re.M)
        require(label not in groups and rows and len(leases) == 1, 'Malformed review page.')
        moves = re.findall(r'^Unchanged question ([0-9]+) moves to `([0-9a-f]{64})`$', body, re.M)
        groups[label] = (leases[0], rows, {int(n): identity for n, identity in moves})
    require(groups, 'No proposals on the review page.')
    return groups


def digest(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def original(api, base, label, lease):
    source = api('GET', f'/contents/_variants/{label}.yml?ref={base}')
    if source is None:
        require(lease == 'new', 'An existing history is missing from the course.')
        return dict(question=label, version=1, proposals=[], events=[], decisions=[])
    require(source['type'] == 'file', 'Expected a regular question history.')
    value = json.loads(blob(api, source['sha']))
    require(digest(value) == lease, 'The course history differs from the review.')
    return value


def check_history(old, new, login, rows, moves):
    """Reconcile every append with main, including earlier rejections."""
    start = len(old['events'])
    events = new['events'][start:]
    require(new['proposals'][:len(old['proposals'])] == old['proposals']
            and new['events'][:start] == old['events'] and len(events) == len(rows)
            and dict(new, proposals=old['proposals'], decisions=old['decisions'], events=old['events']) == old,
            'Earlier history changed or the number of decisions differs.')
    retained = {}
    for proposal in new['proposals']:
        record = proposal['record']
        key = record['id'], record['hash']
        require(key not in retained, 'Duplicate proposal.')
        retained[key] = record
    decisions = old['decisions']
    for event, (content, identity) in zip(events, rows):
        require(event['before'] == decisions, 'Broken decision history.')
        before = {row['n']: row for row in decisions}
        after = {row['n']: row for row in event['after']}
        changed = []
        for n, row in after.items():
            if before.get(n) == row:
                continue
            if n in before and dict(before[n], id=row['id']) == row:
                # STACK carries prior decisions to unambiguous identical
                # content. Only the reviewed destination may change.
                proof = retained.get((row['id'], row['hash']))
                require(moves.get(n) == hashlib.sha256(row['id'].encode()).hexdigest()
                        and row['snapshot']['grading'].get('component') == 'ctm-stack'
                        and proof and all(proof['snapshot'][k] == row['snapshot'][k]
                                          for k in ('math', 'teacher', 'grading')),
                        'Unreviewed change of seed.')
                continue
            changed.append(row)
        # A STACK seed can now carry a different variant whose old number
        # moves with it. Keep the missing variant's number and decision too.
        stack = all(r['snapshot']['grading'].get('component') == 'ctm-stack' for r in after.values())
        identities = {(r['id'], r['hash'] if stack else None) for r in after.values()}
        require(len(identities) == len(after) and len(changed) == 1
                and before.keys() <= after.keys() and len(after) == len(event['after']),
                'Expected exactly one approval per reviewed question.')
        row = changed[0]
        previous = before.get(row['n'])
        require((previous is None and row['n'] == max(before, default=0) + 1
                 and all(r['id'] != row['id'] or after[r['n']]['id'] != row['id'] for r in decisions))
                or (previous is not None and previous['status'] == 'approved'
                    and ((previous['id'] == row['id'] and previous['hash'] != content)
                         or (previous['hash'] == content and 'agent' in previous))),
                'An earlier decision would be lost.')
        record = retained.get((row['id'], content))
        require(row['hash'] == content and hashlib.sha256(row['id'].encode()).hexdigest() == identity
                and row['status'] == 'approved' and row.get('by') == login and 'agent' not in row
                and record and record['tests']['passed'] is True,
                'The saved approval differs from the tested proposal or reviewer.')
        keys = ('math', 'teacher', 'grading')
        approved = {key: row['snapshot'][key] for key in keys}
        require(digest(approved)[:16] == content and all(record['snapshot'][k] == approved[k] for k in keys),
                'The approved question, answer or grading changed.')
        decisions = event['after']
    require(new['decisions'] == decisions, 'The saved decisions differ from the approval history.')


def changes(api, base, directory, login, page):
    expected = proposals(page)
    folder = directory / '_variants'
    require(list(directory.iterdir()) == [folder] and folder.is_dir() and not folder.is_symlink(),
            'Expected only the saved approvals.')
    entries = []
    for path in sorted(folder.iterdir()):
        require(path.is_file() and not path.is_symlink() and HISTORY.fullmatch(path.name)
                and '..' not in path.name, 'Unexpected file in the saved approvals.')
        text = path.read_bytes().decode('utf-8')
        history = json.loads(text)
        require(path.stem in expected and history['question'] == path.stem and history['version'] == 1,
                'Saved approvals do not match the question and reviewer.')
        lease, rows, moves = expected.pop(path.stem)
        check_history(original(api, base, path.stem, lease), history, login, rows, moves)
        entries.append(file_change('_variants/' + path.name, text))
    require(not expected, 'Some approvals were not saved.')
    return entries + [{'path': PREVIEW, 'mode': '100644', 'type': 'blob', 'sha': None}]


def record(api, event, directory):
    base, head, login = verify(api, event)
    page = approved_page(api, base, head)
    files = changes(api, base, directory, login, page)
    result = make_commit(api, head, files, 'Save the variants approved by ' + login)
    # A dismissal, another push or a second approval can arrive while the
    # course is building. Recheck just before the non-forced update.
    verify(api, event)
    api('PATCH', '/git/refs/heads/' + branch(base), {'sha': result, 'force': False})
    return event['pull_request']['html_url']


def main():
    command, destination = sys.argv[1:]
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes())
    require(event['repository']['full_name'] == os.environ['GITHUB_REPOSITORY'], 'Unexpected course.')
    target = Path(destination)
    if os.environ['GITHUB_EVENT_NAME'] == 'pull_request_review' and command == 'fetch':
        base, head, _ = verify(rest, event)
        target.write_bytes(approved_page(rest, base, head))
        return
    require(command == 'write', 'Expected a write operation.')
    operation = {'push': propose, 'pull_request_review': record}[os.environ['GITHUB_EVENT_NAME']]
    print(operation(rest, event, target))


if __name__ == '__main__':
    main()

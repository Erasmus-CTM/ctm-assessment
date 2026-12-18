"""Review generated questions together, using the course's installed CTM extension."""
import argparse
import datetime
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

# Intercept the two native JSON interfaces only in a disposable copy. Let Quarto
# resolve includes, language, settings, profiles and the STACK backend as usual.
# Preview warnings are retained for the teacher. The real build is untouched.
PROBE = r'''
import json, os, subprocess, sys, tempfile
from pathlib import Path
data = sys.stdin.buffer.read()
command = [sys.executable] + (["-I"] if sys.flags.isolated else [])
command += [str(Path(__file__).with_name("original-variants.py")), *sys.argv[1:]]
result = subprocess.run(command, input=data, stdout=subprocess.PIPE)
if result.returncode:
    sys.stdout.buffer.write(result.stdout)
    sys.exit(result.returncode)
request, answer = json.loads(data), json.loads(result.stdout)
if request["action"] != "resolve" or request["renderMode"] != "review":
    sys.exit("Expected a read-only review request")
with tempfile.NamedTemporaryFile(mode="w", dir=os.environ["CTM_REPORT_DIR"], delete=False) as report:
    json.dump([request["approval"], answer], report)
answer["warnings"] = []
print(json.dumps(answer))
'''


def collect():
    with tempfile.TemporaryDirectory() as temp:
        course = Path(temp) / "course"
        reports = Path(temp) / "reports"
        reports.mkdir()
        shutil.copytree(".", course, ignore=shutil.ignore_patterns(
            ".git", ".quarto", "_site", ".venv", "__pycache__", ".private-extensions"))
        for component in ("math-exercise", "ctm-stack"):
            script = course / "_extensions" / component / "question-variants.py"
            script.rename(script.with_name("original-variants.py"))
            script.write_text(PROBE, encoding="utf-8")
        env = dict(os.environ, CTM_VARIANTS="review", CTM_VARIANTS_REVIEW_CATALOG="1",
                   CTM_REPORT_DIR=str(reports))
        subprocess.run(["quarto", "render"], cwd=course, env=env, check=True)
        return [json.loads(path.read_bytes()) for path in reports.iterdir()]


def pending(reports):
    from ctm_variants import agent
    result = {}
    for level, response in reports:
        level = os.getenv("CTM_VARIANTS") or level
        if level == "optional":
            continue
        if level not in ("required", "agent"):
            raise ValueError("Unknown approval level")
        export = agent.export_proposals(response)
        label = export["question"]
        if ".." in label or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", label):
            raise ValueError("Use a simple question label for course review")
        # STACK can carry unchanged content to a different seed when
        # another decision is recorded. Bind each such move to the review.
        moves = {item["number"]: item["id"] for item in export["proposals"]
                 if item["state"] == "moved" and item.get("grading", {}).get("component") == "ctm-stack"}
        response = dict(response, moves=moves)
        records = {row["id"]: row for row in response["records"]}
        items = []
        for item in export["proposals"]:
            previous = item["decision"] or {}
            if previous.get("status") == "rejected":
                continue
            if not item["needsDecision"] and not (level == "required" and previous.get("by") == "agent"):
                continue
            if not item["canApprove"]:
                raise ValueError(f"{label} needs passing question tests before approval")
            # A normalised value (e.g. 35/2) need not be a valid answer to
            # a question about written form (e.g. two places, 17.50).
            row = records[item["id"]]
            data = row["data"]
            inputs = row.get("teacherInputs") or data.get("teacherInputs") or data.get("teacher_inputs")
            if not isinstance(inputs, dict) or not inputs:
                raise ValueError(f"{label} needs tested student input examples")
            items.append(dict(item, testedInputs=inputs))
        if not items:
            continue
        if label in result and result[label][1] != items:
            raise ValueError(f"{label} has inconsistent versions on different pages")
        result[label] = response, items
    return dict(sorted(result.items()))


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden = True
        if tag in ("p", "br", "li", "tr", "div"):
            self.parts.append("\n")
        if tag in ("input", "textarea", "select"):
            self.parts.append("[answer]")
        if tag == "img":
            self.parts.append(dict(attrs).get("alt") or "[image]")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    @classmethod
    def read(cls, markup):
        parser = cls()
        parser.feed(markup)
        parser.close()
        return "".join(parser.parts).strip()


def math_rules(grading):
    """Describe the recorded grading rules without exposing checker internals."""
    mode = grading.get("mode")
    if not mode or grading.get("component") == "ctm-stack":
        return ""
    lines = [f"Mode = {mode}"]
    if mode in ("equivalent", "exact", "set"):
        lines.append("Domain check on" if grading.get("check-domain") in (True, "true")
                     else "Domain check off (default)")
        lines.append("Decimals must match exactly" if grading.get("decimals") == "exact"
                     else "Close decimal values accepted (default)")
    if grading.get("vars"):
        lines.append(f"vars = {grading['vars']}")
    if mode in ("equivalent", "exact"):
        if grading.get("form"):
            lines.append(f"form = {grading['form']}")
        if grading.get("partial-credit") in (True, "true") and (mode == "exact" or grading.get("form")):
            lines.append(f"form-credit = {grading.get('form-credit', '0.5')}")
        if grading.get("reject"):
            lines.append(f"reject = {grading['reject']}")
    if mode == "numeric":
        for key in ("decplaces", "sigfigs", "tolerance"):
            if grading.get(key) not in (None, ""):
                lines.append(f"{key} = {grading[key]}")
                break
    if "partial-credit" in grading:
        lines.append("Partial credit on" if grading["partial-credit"] in (True, "true")
                     else "Partial credit off (default)")
    return "\n".join(lines)


def details(item, previous=None):
    stack = item.get("stack", {})
    yield "Question", item.get("studentView") or PlainText.read(stack.get("questionHtml", ""))
    yield "Model answer", "\n".join(f"{key} = {answer}" for key, answer in item["testedInputs"].items())
    rules = math_rules(item.get("grading", {}))
    yield "Grading rules", rules
    if rules and previous and previous != rules:
        yield "Previous grading rules", previous
    yield "Solution", item.get("workedSolution") or PlainText.read(stack.get("generalFeedbackHtml", ""))
    yield "Feedback", item.get("feedback") or PlainText.read(stack.get("specificFeedbackHtml", ""))
    for key, title in (("note", "Teacher note"), ("contextText", "Context"), ("changes", "Changes"),
                       ("decision", "Previous decision"), ("authoredTests", "Examples checked")):
        yield title, item.get(key)


def preview(groups):
    if not groups:
        return b""
    lines = ["# Check the proposed questions", "",
             "Approve only if every question below has the intended difficulty, answer and feedback.",
             "To change one, edit the course and wait for a fresh review.", ""]
    for label, (response, items) in groups.items():
        lines.extend([f"## {label}", "", f"History: {response['baseHash'] or 'new'}", ""])
        for number, locator in sorted(response.get("moves", {}).items()):
            lines.extend([f"Unchanged question {number} moves to `{hashlib.sha256(locator.encode()).hexdigest()}`", ""])
        prior = {row["n"]: math_rules(row["snapshot"]["grading"])
                 for row in response.get("manifest", {}).get("decisions", [])}
        for i, item in enumerate(items, 1):
            heading = f"Variant {item['number']}" if item.get("number") else f"Proposal {i}"
            lines.extend([f"### {heading} ({item['state']})", ""])
            for key, value in details(item, prior.get(item.get("number"))):
                if value:
                    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
                    lines.extend([f"**{key}**", "", *["    " + line for line in text.splitlines()], ""])
            fingerprint = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()
            lines.extend([f"Tests passed. Record `{item['hash']}` · `{fingerprint}` · `{hashlib.sha256(item['id'].encode()).hexdigest()}`", ""])
    return "\n".join(lines).encode()


def record(groups, reviewed, teacher, output):
    from ctm_variants import agent, history, review
    agent.refuse_person_request({"action": "decide-many"}, os.environ)
    if not teacher.strip() or not groups or reviewed != preview(groups):
        raise ValueError("Review no longer matches. Check the fresh questions.")
    changes = []
    for label, (response, items) in groups.items():
        path = Path("_variants") / (label + ".yml")
        if path.resolve() != Path.cwd() / path:
            raise ValueError("Use ordinary history files in the course")
        selections = [dict(id=item["id"], hash=item["hash"], status="approved", by=teacher,
                           date=datetime.date.today().isoformat()) for item in items]
        value = review.apply_decisions(response["manifest"], response["records"], selections)
        if history.load(path, label)[1] != response["baseHash"]:
            raise ValueError(f"{label} changed during review")
        changes.append((path, value, response["baseHash"]))
    for path, value, lease in changes:
        history.write(path, value, base_hash=lease)
    subprocess.run(["quarto", "render"], check=True)
    if output:
        for path, _, _ in changes:
            (output / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, output / path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("scan").add_argument("output", type=Path)
    save = commands.add_parser("record")
    save.add_argument("review", type=Path)
    save.add_argument("teacher")
    save.add_argument("output", type=Path)
    commands.add_parser("local").add_argument("teacher")
    args = parser.parse_args()
    if any(os.getenv(key) for key in ("CTM_VARIANTS_REVIEW_CANDIDATE", "CTM_VARIANTS_REVIEW_LANGUAGE",
                                      "CTM_VARIANTS_REVIEW_CATALOG")) or os.getenv("CTM_VARIANTS") == "review":
        parser.error("Clear preview settings before building the course")
    sys.path.insert(0, str(Path("_extensions/ctm-checkers/native-authoring").resolve()))
    groups = {} if os.getenv("CTM_VARIANTS") == "optional" else pending(collect())
    if args.command == "scan":
        args.output.mkdir(parents=True, exist_ok=True)
        if any(args.output.iterdir()):
            parser.error("Use an empty review directory")
        if groups:
            (args.output / "review.md").write_bytes(preview(groups))
    elif args.command == "record":
        record(groups, args.review.read_bytes(), args.teacher, args.output)
    elif groups:
        shown = preview(groups)
        print(shown.decode())
        if input("Type APPROVE to approve all the questions shown above and render: ") != "APPROVE":
            parser.exit(1, "No changes saved.\n")
        groups = pending(collect())
        if preview(groups) != shown:
            parser.error("The questions changed. Review again.")
        record(groups, shown, args.teacher, None)
    else:
        subprocess.run(["quarto", "render"], check=True)


if __name__ == "__main__":
    main()

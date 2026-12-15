import re
from dataclasses import dataclass
from pathlib import Path

from .models import ProblemStep
from .numbers import InputError, fits_exact_field, read_number, read_vector
from .rendering import DISPLAY_MATH_RE

SECTIONS = range(1, 5)
IMAGE = re.compile(r"!\[[^\]]*\]\((img/[^)]+)\)")
ANSWER_TYPES = {label: value for value, label in ProblemStep.AnswerType.choices}


class ContentError(ValueError):
    pass


@dataclass
class Source:
    path: Path
    lines: list[str]
    warnings: list[str]

    @classmethod
    def read(cls, path, warnings, image_root):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise ContentError(f"{path}:1: {error}") from error
        source = cls(path, text.split("\n"), warnings)
        # Keep line offsets while ignoring valid multiline display math.
        inline = DISPLAY_MATH_RE.sub(lambda match: "\n" * match[0].count("\n"), text)
        for index, (line, inline_line) in enumerate(
            zip(source.lines, inline.split("\n"), strict=True)
        ):
            if re.search(r"[\x00-\x08\x0b-\x1f\x7f]", line):
                source.warn(index, "control character")
            if (
                re.search(r"(?<!\\)\$\$", inline_line)
                or len(re.findall(r"(?<!\\)\$", inline_line)) % 2
            ):
                source.warn(index, "unpaired $")
            for image in IMAGE.findall(line):
                target = (image_root / image).resolve()
                if (
                    not target.is_relative_to((image_root / "img").resolve())
                    or not target.is_file()
                ):
                    source.warn(index, f"missing image {image}")
        return source

    def warn(self, index, message):
        self.warnings.append(f"{self.path}:{index + 1}: {message}")

    def fail(self, index, message):
        raise ContentError(f"{self.path}:{index + 1}: {message}")

    def text(self, start, end):
        return "\n".join(self.lines[start:end]).strip()

    def required(self, start, end, label):
        value = self.text(start, end)
        if not value:
            self.fail(start, f"missing {label}")
        return value

    def headings(self, start, end, level):
        prefix = "#" * level + " "
        return [
            (index, self.lines[index][len(prefix) :].strip())
            for index in range(start, end)
            if self.lines[index].startswith(prefix)
        ]

    def title(self, index, title):
        if not title or len(title) > 255:
            self.fail(index, "expected a title of 1–255 characters")
        return title


def read_titled(source):
    headings = source.headings(0, len(source.lines), 1)
    if len(headings) != 1 or source.text(0, headings[0][0]):
        source.fail(0, "expected one # Title before the text")
    index, title = headings[0]
    return {
        "title": source.title(index, title),
        "text": source.required(index + 1, len(source.lines), "text"),
    }


def read_definitions(source):
    topics = source.headings(0, len(source.lines), 1)
    if topics and source.text(0, topics[0][0]):
        source.fail(0, "expected # Topic before the first definition")
    # Older files with only ## entries form one untitled list.
    definitions = []
    for (start, title), stop in blocks(topics or [(-1, "")], len(source.lines)):
        topic = source.title(start, title) if start >= 0 else ""
        headings = source.headings(start + 1, stop, 2)
        if not headings or source.text(start + 1, headings[0][0]):
            source.fail(start + 1, "expected ## Name followed by definition text")
        for (index, name), end in blocks(headings, stop):
            definitions.append(
                {
                    "topic": topic,
                    "name": source.title(index, name),
                    "order": len(definitions) + 1,
                    "text": source.required(index + 1, end, "definition text"),
                }
            )
    return definitions


def blocks(headings, end):
    return zip(headings, [index for index, _ in headings[1:]] + [end], strict=True)


def read_answer(source, start, end):
    index = next((i for i in range(start, end) if source.lines[i].strip()), end)
    if index == end:
        source.fail(start, "missing answer")
    label = source.lines[index].strip().removeprefix("тип: ").strip()
    if not source.lines[index].strip().startswith("тип: ") or label not in ANSWER_TYPES:
        source.fail(index, "expected тип: " + ", ".join(ANSWER_TYPES))
    answer_type = ANSWER_TYPES[label]
    answer = source.required(index + 1, end, "answer")
    kind = ProblemStep.AnswerType
    options, labels, properties = [], [], []
    choice_prompt = ""
    choice_start = index + 1
    if answer_type in (kind.NUMBERS, kind.NUMBERS_CHOICE):
        values = []
        for i in range(index + 1, end):
            line = source.lines[i].strip()
            if not line:
                continue
            if answer_type == kind.NUMBERS_CHOICE and line.startswith("? "):
                choice_prompt = line[2:].strip()
                choice_start = i + 1
                break
            match = re.fullmatch(r"- (.+?) \| (.+?)(?: \| (.+))?", line)
            if not match:
                source.fail(i, "expected - label | number")
            if match[3] and not re.fullmatch(r"[1-9][0-9]*", match[2]):
                source.fail(i, "expected a positive property number")
            try:
                value = read_number(match[2], reference=True)
                fits = fits_exact_field(value)
            except (ValueError, ArithmeticError, RecursionError):
                source.fail(i, "unreadable field answer")
            if not fits:
                source.fail(
                    i,
                    "field answer must fit exactly as an integer, decimal or reduced fraction",
                )
            labels.append(match[1])
            values.append(match[2])
            if match[3]:
                properties.append(match[3])
        if len(values) < 2:
            source.fail(index, "expected at least two numeric fields")
        if properties and (len(properties) != len(labels) or answer_type != kind.NUMBERS):
            source.fail(index, "property names require тип: числа and a name for each field")
        if answer_type == kind.NUMBERS_CHOICE and not choice_prompt:
            source.fail(index, "expected ? question after numeric fields")
        answer = "(" + "; ".join(values) + ")"
    if answer_type in (kind.CHOICE, kind.NUMBERS_CHOICE):
        for i in range(choice_start, end):
            line = source.lines[i].strip()
            if not line:
                continue
            match = re.fullmatch(r"- \[([ xX])\] (.+)", line)
            if not match:
                source.fail(i, "expected a choice checklist item")
            options.append({"text": match[2], "correct": match[1].lower() == "x"})
        if not any(option["correct"] for option in options):
            source.fail(index, "expected at least one correct option")
        if answer_type == kind.CHOICE:
            answer = ""
        elif len(options) < 2 or sum(o["correct"] for o in options) != 1:
            source.fail(index, "expected at least two choices and one correct option")
    if answer_type in {ProblemStep.AnswerType.NUMBER, ProblemStep.AnswerType.VECTOR}:
        try:
            reader = read_number if answer_type == ProblemStep.AnswerType.NUMBER else read_vector
            reader(answer, reference=True)
        except (InputError, ArithmeticError, RecursionError):
            source.warn(index + 1, f"unreadable {label} answer")
    return {
        "answer_type": answer_type,
        "reference_answer": answer,
        "choice_options": options,
        "choice_prompt": choice_prompt,
        "number_labels": labels,
        "property_names": properties,
    }


def read_step(source, start, end, level, number, title):
    headings = source.headings(start, end, level)
    names = [name for _, name in headings]
    optional = ["Критерий", "Решение", "Вывод"]
    if names != ["Ответ", *(name for name in optional if name in names)]:
        source.fail(start, "expected Ответ followed by optional Критерий, Решение, Вывод")
    parts = {name: (i + 1, stop) for (i, name), stop in blocks(headings, end)}
    answer_index = headings[0][0]
    prompt = source.required(start, answer_index, "step prompt") if number else ""
    answer = read_answer(source, *parts["Ответ"])
    criteria = ""
    if "Критерий" in parts:
        if answer["answer_type"] != ProblemStep.AnswerType.FREE_FORM:
            source.fail(parts["Критерий"][0] - 1, "Критерий requires тип: развёрнутый")
        criteria = source.required(*parts["Критерий"], "grading criteria")
    solution = source.text(*parts["Решение"]) if "Решение" in parts else ""
    if not solution:
        source.warn(answer_index, "missing solution")
    return {
        "number": number,
        "title": title,
        "prompt": prompt,
        "solution": solution,
        "grading_criteria": criteria,
        "conclusion": source.required(*parts["Вывод"], "conclusion") if "Вывод" in parts else "",
        **answer,
    }


def read_problem(source, start, end, section, order):
    index, heading = start
    match = re.fullmatch(r"(?:Упражнение|Задача) ([1-9][0-9]{0,8})(?:\. .+)?", heading)
    if not match:
        source.fail(index, "expected ## Упражнение N or ## Задача N")
    number = int(match[1])
    headings = source.headings(index + 1, end, 3)
    if not headings or headings[0][1] != "Условие":
        source.fail(index, "expected ### Условие")
    statement_index = headings[0][0]
    if source.text(index + 1, statement_index) != f"раздел: {section}":
        source.fail(index + 1, f"expected раздел: {section}")
    answer_blocks = headings[1:]
    if not answer_blocks:
        source.fail(statement_index, "expected an answer or steps")
    statement = source.required(statement_index + 1, answer_blocks[0][0], "statement")
    solution = ""
    if answer_blocks[0][1] == "Ответ":
        steps = [read_step(source, answer_blocks[0][0], end, 3, 0, "")]
        solution = steps[0]["solution"]
    else:
        steps = []
        for step_number, ((step_index, name), step_end) in enumerate(blocks(answer_blocks, end), 1):
            heading = re.fullmatch(rf"(?:Пункт|Шаг) {step_number}\. (.+)", name)
            if not heading:
                source.fail(step_index, f"expected ### Пункт {step_number}. Title")
            title = source.title(step_index, heading[1])
            steps.append(read_step(source, step_index + 1, step_end, 4, step_number, title))
    return {"number": number, "statement": statement, "solution": solution, "order": order}, steps


def read_problems(source, section):
    separators = [index for index, line in enumerate(source.lines) if line.strip() == "---"]
    starts = [0, *(index + 1 for index in separators)]
    ends = [*separators, len(source.lines)]
    problems = []
    seen = set()
    for start, end in zip(starts, ends, strict=True):
        if not source.text(start, end) and not separators:
            return []
        headings = source.headings(start, end, 2)
        if len(headings) != 1 or source.text(start, headings[0][0]):
            source.fail(start, "expected one problem per --- separated block")
        problem, steps = read_problem(source, headings[0], end, section, len(problems) + 1)
        if problem["number"] in seen:
            source.fail(headings[0][0], "duplicate problem number in section")
        seen.add(problem["number"])
        problems.append((problem, steps))
    return problems


def read_content(root, warnings):
    def read(name):
        return Source.read(root / name, warnings, root)

    intro = read_titled(read("intro.md"))
    definitions = read_definitions(read("definitions.md"))
    sections = [
        (
            {"number": number, "order": number, **read_titled(read(f"{number}.md"))},
            read_problems(read(f"problems/{number}.md"), number),
        )
        for number in SECTIONS
    ]
    return intro, definitions, sections

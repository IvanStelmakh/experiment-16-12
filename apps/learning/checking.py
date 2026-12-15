"""Parse student input and check locally graded answers."""

from io import BytesIO

import sympy
from PIL import Image

from apps.content.models import ProblemStep
from apps.content.numbers import InputError, read_number, read_vector

from .models import Attempt

Kind = ProblemStep.AnswerType
COUNTERS = (Kind.MEAN_COUNTER, Kind.DIST_COUNTER)
FIELD_TYPES = (Kind.NUMBERS, Kind.NUMBERS_CHOICE, *COUNTERS)
MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_TEXT = 10000
DECIMAL_TOLERANCE = sympy.Rational(5, 1000)


def read_photo(upload):
    if upload.size > MAX_PHOTO_BYTES:
        raise InputError("Размер фото превышает 5 МБ. Уменьши файл и прикрепи его ещё раз.")
    data = upload.read()
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
            if getattr(image, "is_animated", False):
                raise InputError("Выбери одно статичное фото.")
            image.load()
            return data, Image.MIME[image.format]
    except InputError:
        raise
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        raise InputError("Не удалось открыть фото. Прикрепи JPEG, PNG или WebP.") from error


def numeric(kind, text, *, reference=False):
    if len(text) > 2000 and kind not in (Kind.NUMBERS, Kind.NUMBERS_CHOICE):
        raise InputError("Слишком длинная запись.")
    try:
        if kind == Kind.NUMBER:
            return [read_number(text, reference=reference)]
        return read_vector(text, reference=reference)
    except InputError:
        raise
    except (ArithmeticError, ValueError, TypeError, RecursionError) as error:
        raise InputError("Не удалось прочитать выражение. Проверь запись.") from error


def preview_math(kind, text):
    values = numeric(kind, text)
    if kind == Kind.NUMBER:
        return values[0].tex
    return r"\left(" + r";\ ".join(item.tex for item in values) + r"\right)"


def reference_values(step):
    try:
        return numeric(step.answer_type, step.reference_answer, reference=True)
    except InputError as error:
        raise InputError("Сейчас этот ответ проверить нельзя. Попробуй позже.") from error


def check_numeric(step, text):
    given = numeric(step.answer_type, text)
    expected = reference_values(step)
    if len(given) != len(expected):
        raise InputError(f"В ответе должно быть компонент: {len(expected)}.")
    try:
        for value, target in zip(given, expected, strict=True):
            delta = target.expr - value.expr
            if value.decimal:
                if abs(delta) > DECIMAL_TOLERANCE:
                    return False
            elif delta != 0 and sympy.simplify(delta) != 0:
                return False
    except (ArithmeticError, ValueError, TypeError, RecursionError) as error:
        raise InputError("Не удалось сравнить выражения. Попробуй упростить запись.") from error
    return True


def format_fields(step, values):
    if step.property_names:
        return "\n\n".join(
            f"{label} — № ${value.tex}$"
            for label, value in zip(step.number_labels, values, strict=True)
        )
    pairs = [
        f"{label} = ${value.tex}$"
        for (_, label), value in zip(step.numeric_fields, values, strict=True)
    ]
    if step.answer_type in COUNTERS:
        return "\n\n".join([", ".join(pairs[:3]), *pairs[3:]])
    return ", ".join(pairs)


def check_choice(attempt, post):
    options = attempt.step.choice_options
    choices = post.getlist("choice")
    correct = [i for i, option in enumerate(options) if option["correct"]]
    selected = [i for i in range(len(options)) if str(i) in choices]
    if not selected or len(selected) != len(choices) or (len(correct) == 1 and len(selected) != 1):
        raise InputError("Выбери вариант ответа.")
    attempt.selected = selected
    answer = "\n".join(options[i]["text"] for i in selected)
    if attempt.step.choice_prompt:
        answer = f"{attempt.answer}\n\n{attempt.step.choice_prompt} {answer}"
    attempt.answer = answer
    return selected == correct


def check_fields(attempt, post):
    step = attempt.step
    values = []
    for i, (name, _) in enumerate(step.numeric_fields, 1):
        try:
            values.append(numeric(Kind.NUMBER, post.get(name, ""))[0])
        except InputError as error:
            field = f"Поле {i}"
            if step.answer_type in COUNTERS:
                field = {"lhs": "Левая часть", "rhs": "Правая часть", "alpha": "Значение α"}.get(
                    name, f"Значение {name}"
                )
            raise InputError(f"{field}. {error}") from error

    attempt.answer = format_fields(step, values)
    given = [value.expr for value in values]
    try:
        if step.answer_type == Kind.MEAN_COUNTER:
            x, y, z, left, right = given
            given = [left, right]
            expected = [(x + y + 2 * z) / 4, (2 * x + y + z) / 4]
        elif step.answer_type == Kind.DIST_COUNTER:
            alpha, x, y, left, right = given
            given = [left, right]
            expected = [alpha * (x + y + 1), alpha * x + alpha * y + 1]
        else:
            expected = [value.expr for value in reference_values(step)]
        # Both identities and a counterexample require exact equalities. Rounding
        # two equal sides differently must never turn them into a counterexample.
        matches = [sympy.simplify(a - b) == 0 for a, b in zip(given, expected, strict=True)]
        if all(matches) and step.answer_type in COUNTERS:
            equal = sympy.simplify(left - right).is_zero
            if equal is None:
                raise InputError("Не удалось сравнить части. Попробуй упростить запись.")
            if equal:
                attempt.verdict = Attempt.Verdict.PARTIAL
                attempt.feedback = "Обе части вычислены верно, но совпадают. Подбери другие числа."
                return
    except InputError:
        raise
    except (ArithmeticError, ValueError, TypeError, RecursionError) as error:
        raise InputError("Не удалось сравнить выражения. Попробуй упростить запись.") from error

    if step.answer_type == Kind.NUMBERS_CHOICE:
        matches.append(check_choice(attempt, post))
    if all(matches):
        attempt.verdict = Attempt.Verdict.CORRECT
        return
    attempt.verdict = Attempt.Verdict.PARTIAL if any(matches) else Attempt.Verdict.WRONG
    if step.answer_type in COUNTERS:
        side = "правую часть" if matches[0] else "левую часть" if matches[1] else "обе части"
        attempt.feedback = f"Проверь {side}. Начни с операции в скобках."
    elif step.answer_type == Kind.NUMBERS_CHOICE:
        attempt.feedback = (
            "Вычисления верны. Подумай, что можно заключить из одного примера."
            if all(matches[:-1])
            else "Проверь оба вычисления и свой вывод."
        )
    elif step.property_names:
        attempt.feedback = "Сверь номера свойств с формулировками в таблице 1."
    else:
        attempt.feedback = "Проверь вычисления в каждом поле."


def read_answer(student, step, number, post, files):
    attempt = Attempt(
        student=student, step=step, number=number, answer=post.get("answer", "").strip()
    )
    if "\x00" in attempt.answer or len(attempt.answer) > MAX_TEXT:
        raise InputError("Проверь текст ответа. Максимальная длина — 10 000 символов.")
    if step.answer_type == Kind.FREE_FORM:
        if upload := files.get("photo"):
            attempt.photo, attempt.photo_type = read_photo(upload)
        if not (attempt.answer or attempt.photo):
            raise InputError("Напиши решение или прикрепи фото.")
        return attempt

    if step.numeric_fields:
        check_fields(attempt, post)
        return attempt
    if step.answer_type == Kind.CHOICE:
        passed = check_choice(attempt, post)
        if not passed:
            attempt.feedback = "Проверь свой выбор по определению."
    else:
        passed = check_numeric(step, attempt.answer)
        if not passed:
            attempt.feedback = "Проверь вычисления и знаки."
    attempt.verdict = Attempt.Verdict.CORRECT if passed else Attempt.Verdict.WRONG
    return attempt

import math
import re
from dataclasses import dataclass
from decimal import Decimal, localcontext

import sympy

MAX_LENGTH = 200
MAX_EXPONENT = 100
MAX_DIGITS = 100


class InputError(ValueError):
    """The answer can't be read (not an attempt): the message is for the student."""


RESULT = re.compile(r"([+-]?[0-9]+)(?:[.,][0-9]+|\s*/\s*([0-9]+))?")
REFERENCE_TOKEN_RE = re.compile(
    r"\s*(?:(?P<number>\d+(?:\.\d+)?)|(?P<name>[a-zA-Zа-яА-Яπ]+)"
    r"|(?P<op>\*\*|[-+*/^()√·×:,]))"
)
NAMES = {"sqrt": "sqrt", "pi": "pi", "π": "pi", "корень": "sqrt"}
REFERENCE_FUNCTIONS = {"sin": sympy.sin, "cos": sympy.cos, "tan": sympy.tan}
REFERENCE_NAMES = NAMES | {name: name for name in (*REFERENCE_FUNCTIONS, "Rational")}


@dataclass
class Value:
    expr: sympy.Expr
    tex: str  # LaTeX of what the student typed (the preview), not SymPy's simplified form
    decimal: bool = False  # written with a decimal point or comma somewhere
    bracketed: bool = False  # «(…)»: \frac drops the brackets


def literal(text):
    tex = re.sub(r"[.,]", "{,}", text)
    return Value(sympy.Rational(text.replace(",", ".")), tex, "." in text or "," in text)


def read_result(text):
    """Student fields take one final value, including exact non-integer fractions."""
    text = text.strip().replace("−", "-")
    if not text:
        raise InputError("Введи ответ.")
    match = RESULT.fullmatch(text)
    if not match:
        raise InputError("Введи только результат вычислений, например −2, 0,5 или 3/4.")
    if match[2] is None:
        return literal(text.removeprefix("+"))
    numerator, denominator = int(match[1]), int(match[2])
    if not denominator:
        raise InputError("Деление на ноль.")
    if denominator == 1 or math.gcd(numerator, denominator) != 1:
        raise InputError("Сократи дробь или запиши результат целым числом.")
    sign = "-" if numerator < 0 else ""
    tex = rf"{sign}\frac{{{abs(numerator)}}}{{{denominator}}}"
    return Value(sympy.Rational(numerator, denominator), tex)


def fits_exact_field(value):
    """A grouped field has no tolerance for an approximation."""
    number = sympy.simplify(value.expr)
    if not number.is_Rational:
        return False
    if len(str(number)) <= MAX_LENGTH:
        return True
    # A terminating decimal may be shorter than its reduced fraction.
    with localcontext() as ctx:
        ctx.prec = MAX_LENGTH
        decimal = format(Decimal(int(number.p)) / Decimal(int(number.q)), "f")
    return len(decimal) <= MAX_LENGTH and read_result(decimal).expr == number


class ReferenceParser:
    """
    expr   := term (("+" | "-") term)*
    term   := unary (("*" | "/") unary | unary)*      (the second form: 2sqrt(3))
    unary  := ("+" | "-") unary | power
    power  := atom ("^" unary)?
    atom   := number | "pi" | "sqrt" "(" expr ")" | "√" atom | "(" expr ")"
    """

    def __init__(self, text):
        self.tokens = []
        position = 0
        text = text.strip()
        while position < len(text):
            match = REFERENCE_TOKEN_RE.match(text, position)
            if not match or match.end() == position:
                raise InputError(f"Не получилось прочитать «{text[position:].strip()[:10]}».")
            kind = match.lastgroup
            value = match.group(kind)
            if kind == "name":
                if not (name := REFERENCE_NAMES.get(value, REFERENCE_NAMES.get(value.lower()))):
                    raise InputError(f"Неизвестное обозначение «{value}».")
                value = name
            if kind == "op":
                value = {"**": "^", "·": "*", "×": "*", ":": "/"}.get(value, value)
            if kind == "number" and self.tokens and self.tokens[-1][0] == "number":
                raise InputError("Поставь знак действия между числами.")
            self.tokens.append((kind, value))
            position = match.end()
        self.index = 0

    def peek(self):
        return self.tokens[self.index] if self.index < len(self.tokens) else (None, None)

    def take(self, value=None):
        token = self.peek()
        if token[0] is None or (value is not None and token[1] != value):
            raise InputError("Выражение оборвалось: проверь скобки и знаки.")
        self.index += 1
        return token

    def parse(self):
        if not self.tokens:
            raise InputError("Введи ответ.")
        result = self.expr()
        if self.peek()[0] is not None:
            raise InputError("Лишние символы в конце ответа: проверь скобки.")
        return result

    def expr(self):
        left = self.term()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            right = self.term()
            expr = left.expr + right.expr if op == "+" else left.expr - right.expr
            left = combine(left, right, expr, f"{left.tex} {op} {right.tex}")
        return left

    def starts_atom(self):
        kind, value = self.peek()
        return kind in ("number", "name") or value in ("(", "√")

    def term(self):
        left = self.unary()
        while self.peek()[1] in ("*", "/") or self.starts_atom():
            implicit = self.peek()[1] not in ("*", "/")
            op = "*" if implicit else self.take()[1]
            right = self.unary()
            if op == "/":
                if right.expr == 0:
                    raise InputError("Деление на ноль.")
                tex = rf"\frac{{{unbracket(left)}}}{{{unbracket(right)}}}"
                left = combine(left, right, left.expr / right.expr, tex)
            else:
                # «2sqrt(3)» reads as 2√3; «2·3» needs the dot.
                joint = r" \cdot " if not implicit or right.tex[:1].isdigit() else r"\,"
                left = combine(left, right, left.expr * right.expr, left.tex + joint + right.tex)
        return left

    def unary(self):
        if self.peek()[1] in ("+", "-"):
            sign = self.take()[1]
            value = self.unary()
            if sign == "+":
                return value
            return Value(-value.expr, f"-{value.tex}", value.decimal)
        return self.power()

    def power(self):
        base = self.atom()
        if self.peek()[1] == "^":
            self.take()
            exponent = self.unary()
            if not (
                exponent.expr.is_Rational
                and abs(exponent.expr.p) <= MAX_EXPONENT
                and abs(exponent.expr.q) <= MAX_EXPONENT
            ):
                raise InputError("Слишком сложная степень.")
            if base.expr == 0 and exponent.expr < 0:
                raise InputError("Деление на ноль.")
            if too_big(base.expr, exponent.expr):
                raise InputError("Слишком большое или слишком маленькое число.")
            tex = f"{{{base.tex}}}^{{{unbracket(exponent)}}}"
            return combine(base, exponent, base.expr**exponent.expr, tex)
        return base

    def atom(self):
        kind, value = self.take()
        if kind == "number":
            return literal(value)
        if value == "pi":
            return Value(sympy.pi, r"\pi")
        if value == "sqrt":
            self.take("(")
            inner = self.expr()
            self.take(")")
            return Value(sympy.sqrt(inner.expr), rf"\sqrt{{{inner.tex}}}", inner.decimal)
        if value in REFERENCE_FUNCTIONS:
            self.take("(")
            inner = self.expr()
            self.take(")")
            return Value(REFERENCE_FUNCTIONS[value](inner.expr), rf"\{value}({inner.tex})")
        if value == "Rational":
            self.take("(")
            numerator = self.expr()
            self.take(",")
            denominator = self.expr()
            self.take(")")
            if not (numerator.expr.is_Integer and denominator.expr.is_Integer and denominator.expr):
                raise InputError("Нужны целые числитель и ненулевой знаменатель.")
            tex = rf"\frac{{{numerator.tex}}}{{{denominator.tex}}}"
            return Value(sympy.Rational(numerator.expr, denominator.expr), tex)
        if value == "√":
            inner = self.atom()
            return Value(sympy.sqrt(inner.expr), rf"\sqrt{{{unbracket(inner)}}}", inner.decimal)
        if value == "(":
            inner = self.expr()
            self.take(")")
            return Value(inner.expr, rf"\left({inner.tex}\right)", inner.decimal, bracketed=True)
        raise InputError("Выражение оборвалось: проверь скобки и знаки.")


def too_big(base, exponent):
    """Whether base^exponent would have more than MAX_DIGITS digits (either way)."""
    if base == 0:
        return False
    magnitude = abs(float(sympy.N(abs(base), 15)))
    if magnitude == 0:  # e.g. (1+√2)² − 3 − 2√2: zero, though SymPy can't tell
        return False
    return abs(float(exponent)) * abs(math.log10(magnitude)) > MAX_DIGITS


def combine(left, right, expr, tex):
    return Value(expr, tex, left.decimal or right.decimal)


def unbracket(value):
    """The LaTeX without the outer «(…)» the student typed (a fraction bar groups it)."""
    if value.bracketed:
        return value.tex[len(r"\left(") : -len(r"\right)")]
    return value.tex


def read_number(text, *, reference=False):
    """Parse a student answer or the reference grammar used by import and grading."""
    if len(text) > MAX_LENGTH:
        raise InputError("Слишком длинный ответ.")
    if not reference:
        return read_result(text)
    value = ReferenceParser(text).parse()
    if not value.expr.is_real:
        raise InputError("Ответ должен быть действительным числом.")
    return value


def read_vector(text, *, reference=False):
    """«(2; -1; 3)» (brackets optional) → [Value]."""
    text = text.strip()
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1]
    parts = [part.strip() for part in text.split(";")]
    if len(parts) < 2 or not all(parts):
        raise InputError("Запиши вектор через точку с запятой, например (2; -1; 3).")
    return [read_number(part, reference=reference) for part in parts]

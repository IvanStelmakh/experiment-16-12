"""Present the Section 3 verification guide without changing the stored prompt."""

import re
from dataclasses import dataclass

TOPICS = ("Множество и операции", "Аксиомы 3, 4, 6", "Аксиомы 1, 2, 5, 7, 8")


@dataclass(frozen=True)
class VerificationPlan:
    label: str
    explanation: str
    question: str
    active: tuple[int, ...] = ()
    topics: tuple[str, ...] = TOPICS

    @property
    def topic(self):
        if len(self.active) == 1:
            return self.topics[self.active[0] - 1]
        if self.active == (2, 3) and self.topics == TOPICS:
            return "Все восемь аксиом"
        return ""


def verification_plan(prompt):
    """Split only a recognized introduction. Otherwise render the original Markdown."""
    intro, _, rest = prompt.partition("\n\n")
    if not rest:
        return None
    if phase := re.fullmatch(r"\*\*(Подготовка|Вывод)\*\* · (.+)", intro):
        return VerificationPlan(phase[1], phase[2], rest)

    rows = intro.splitlines()
    if len(rows) != 3 or not all(row.startswith("|") and row.endswith("|") for row in rows):
        return None
    headers, dividers, labels = [[cell.strip() for cell in row[1:-1].split("|")] for row in rows]
    if len(headers) != 3 or len(labels) != 3 or dividers != [":---:"] * 3:
        return None

    active = []
    topics = []
    for number, (header, label) in enumerate(zip(headers, labels, strict=True), 1):
        if header == f"**🔵 Шаг {number}**" and label.startswith("**") and label.endswith("**"):
            active.append(number)
            label = label[2:-2]
        elif header != f"Шаг {number}":
            return None
        topics.append(label)

    explanation, _, question = rest.partition("\n\n")
    if not active or not question or "\n" in explanation or not explanation.endswith("."):
        return None
    label = f"Шаг {active[0]}" if len(active) == 1 else "Шаги " + " и ".join(map(str, active))
    return VerificationPlan(label, explanation, question, tuple(active), tuple(topics))

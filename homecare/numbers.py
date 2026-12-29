"""Read numbers from speech: the recogniser writes "one twenty over eighty", not 120/80."""

import re

ONES = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
ONES.update({"oh": 0, "none": 0, "a": 1, "an": 1})
TENS = {w: (i + 2) * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_ARTICLES = {"a", "an", "oh"}


def words(text):
    return re.sub(r"[^a-z0-9.' ]+", " ", str(text or "").lower().replace("-", " ")).split()


def numbers_in(text):
    """Every number in the text, in order: digits ("7.5") or words ("seven and a half")."""
    tokens, found, i = [t.strip(".") for t in words(text)], [], 0
    while i < len(tokens):
        token = tokens[i]
        if re.fullmatch(r"\d+(?:\.\d+)?", token):
            value, i = float(token), i + 1
        elif token in TENS or (token in ONES and token not in _ARTICLES) or \
                (token in ("a", "an") and i + 1 < len(tokens) and tokens[i + 1] == "hundred"):
            value, i = _spoken(tokens, i)
        else:
            i += 1
            continue
        if tokens[i:i + 3] == ["and", "a", "half"]:
            value, i = value + 0.5, i + 3
        found.append(value)
    return found


def _below_hundred(tokens, i):
    if i < len(tokens) and tokens[i] in TENS:
        value = TENS[tokens[i]]
        if i + 1 < len(tokens) and 1 <= ONES.get(tokens[i + 1], 0) <= 9 and tokens[i + 1] not in _ARTICLES:
            return value + ONES[tokens[i + 1]], i + 2
        return value, i + 1
    if i < len(tokens) and tokens[i] in ONES and tokens[i] != "none":
        return ONES[tokens[i]], i + 1
    return None, i


def _spoken(tokens, i):
    if tokens[i] == "none":
        return 0.0, i + 1
    value, i = _below_hundred(tokens, i)
    if i < len(tokens) and tokens[i] == "hundred":
        value, i = value * 100, i + 1
        j = i + 1 if i < len(tokens) and tokens[i] == "and" else i
        rest, end = _below_hundred(tokens, j)
        if rest is not None and not (tokens[j] in _ARTICLES):
            value, i = value + rest, end
    elif 1 <= value <= 9 and i < len(tokens) and (tokens[i] in TENS or 10 <= ONES.get(tokens[i], 0) <= 19):
        rest, i = _below_hundred(tokens, i)  # "one twenty" = 120
        value = value * 100 + rest
    if i + 1 < len(tokens) and tokens[i] == "point" and tokens[i + 1] in ONES:
        digits, i = "", i + 1
        while i < len(tokens) and tokens[i] in ONES and ONES[tokens[i]] <= 9 and tokens[i] not in ("a", "an"):
            digits, i = digits + str(ONES[tokens[i]]), i + 1
        value = float(f"{int(value)}.{digits or 0}")
    return float(value), i


def digits_in(text):
    """Single digits said one after another: "four seven two" -> [4, 7, 2]."""
    out = []
    for token in words(text):
        if token.isdigit():
            out.extend(int(c) for c in token)
        elif token in ONES and ONES[token] <= 9 and token not in ("a", "an", "none"):
            out.append(ONES[token])
    return out

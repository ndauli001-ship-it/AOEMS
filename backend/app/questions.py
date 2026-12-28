"""Turns a simple spreadsheet row into a question. Only 'question' is compulsory."""
TYPES = {"mcq": "Multiple choice", "multiple choice": "Multiple choice", "tf": "True or false", "true or false": "True or false",
         "true/false": "True or false", "fill": "Fill in the blank", "fill in the blank": "Fill in the blank", "numerical": "Numerical",
         "number": "Numerical", "short": "Short answer", "short answer": "Short answer", "essay": "Essay"}

def parse(r):
    text, answer = r.get("question", ""), r.get("answer", "")
    options = [r.get(f"option_{x}", "") for x in "abcd"]
    options = [o for o in options if o]
    if len(text) < 3:
        raise ValueError("write the question in the 'question' column")
    given = r.get("type", "").strip().lower()
    if given and given not in TYPES:
        raise ValueError("'type' must be MCQ, TF, FILL, NUMBER, SHORT or ESSAY (or leave it empty)")
    kind = TYPES.get(given) or ("Multiple choice" if options else "True or false" if answer.lower() in ("true", "false")
                                else "Essay" if not answer else "Fill in the blank")
    try:
        marks = float((r.get("marks") or "1").replace(",", "."))
    except ValueError:
        raise ValueError("'marks' must be a number, for example 2")
    if not 0 < marks <= 100:
        raise ValueError("'marks' must be between 0 and 100")
    if kind == "Multiple choice":
        letters = {x: r.get(f"option_{x}", "") for x in "abcd"}
        answer = letters.get(answer.strip().lower()) or answer
        match = [o for o in options if o.casefold() == answer.casefold()]
        if len(options) < 2 or not match:
            raise ValueError("fill option_a and option_b at least, and put A, B, C or D in 'answer'")
        answer = match[0]
    elif kind == "True or false":
        options, answer = ["True", "False"], answer.strip().capitalize()
        if answer not in options:
            raise ValueError("'answer' must be True or False")
    else:
        options = []
        if kind in ("Fill in the blank", "Numerical") and not answer:
            raise ValueError("'answer' is empty")
    return dict(kind=kind, text=text, options=options, answer=answer, marks=marks)

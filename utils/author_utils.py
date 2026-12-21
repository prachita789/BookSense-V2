import re


PEN_NAME = re.compile(
    r"\s*\(pseudonym\)$",
    re.IGNORECASE
)


def format_authors(credits):

    if not credits:
        return ""

    # Preserve complex contributor roles
    if re.search(r"\([^)]*,", credits):
        return credits.strip()

    # Remove repeated names while preserving their order
    names = dict.fromkeys(
        name.strip()
        for name in credits.split(",")
        if name.strip()
    )

    # The Great Gatsby lists both forms of the same name
    if "F. Scott Fitzgerald" in names:
        names.pop("Francis Scott Fitzgerald", None)

    return ", ".join(names)


def author_key(credits):

    names = [
        name.strip()
        for name in (credits or "").split(",")
    ]

    first = names[0]

    # Resolve explicitly labelled pen names
    if len(names) == 2 and PEN_NAME.search(first):

        if names[1] and "(" not in names[1]:
            first = names[1]

    return PEN_NAME.sub("", first).strip().casefold()
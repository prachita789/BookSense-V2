import re


# Identify repeated publisher notices at the end of descriptions
PUBLISHER_NOTES = re.compile(
    r"(?:"
    r"For more than seventy years,\s+Penguin has been the leading publisher"
    r".{0,600}?translations by award-winning translators\."
    r"|About the Series:\s+For over 100 years Oxford World's Classics"
    r".{0,600}?for further study, and much more\."
    r"|At the Publisher's request, this title is being sold without "
    r"Digital Rights Management Software \(DRM\) applied\."
    r")\s*$",
    re.DOTALL
)


# Identify introduction credits at the end of descriptions
INTRO_CREDIT = re.compile(
    r"\s+This edition includes an introduction by [^.!?\n]{2,120}\.$"
)


def clean_description(text):

    text = PUBLISHER_NOTES.sub("", text or "").strip()

    return INTRO_CREDIT.sub("", text)


def format_description(text):

    def fix_word(match):

        word = match.group()

        # Preserve URLs and email addresses
        if "://" in word or "@" in word or word.lower().startswith("www."):
            return word

        return re.sub(
            r"(?<=[A-Za-z]{2})([.!?])(?=[A-Z])",
            r"\1 ",
            word
        )

    # Restore spacing after ellipses
    text = re.sub(
        r"(\.(?:[ \t]*\.){2,})(?=[A-Z])",
        r"\1 ",
        text or ""
    )

    return re.sub(r"\S+", fix_word, text)
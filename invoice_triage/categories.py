"""Closed-list categorization; ambiguous and unknown descriptions stay unknown."""
def allowed_category(proposal, config):
    return proposal if proposal in config["categories"] else "?"


def categorize(invoice, config):
    choices = set()
    for line in invoice.lines:
        text = (line.description or "").casefold()
        hits = {category for category, words in config["keywords"].items()
                if any(word.casefold() in text for word in words)}
        if len(hits) != 1:
            return "?"
        choices.update(hits)
    return allowed_category(next(iter(choices)), config) if len(choices) == 1 else "?"

from difflib import SequenceMatcher

from .analysis import normalize


def compare(original, revised):
    before, after = original["clauses"], revised["clauses"]
    pairs = {}
    unused = set(range(len(after)))

    def consume(i, j):
        pairs[i] = j
        unused.remove(j)

    after_text = [normalize(clause["text"]) for clause in after]
    before_text = [normalize(clause["text"]) for clause in before]
    for i, item in enumerate(before):
        exact = next((j for j in sorted(unused) if before_text[i] == after_text[j]), None)
        if exact is not None:
            consume(i, exact)
    for i, item in enumerate(before):
        if i in pairs:
            continue
        headings = [j for j in unused if item["heading"].casefold() == after[j]["heading"].casefold()]
        if len(headings) == 1:
            consume(i, headings[0])
    for i, item in enumerate(before):
        if i in pairs or not unused:
            continue
        candidates = [j for j in unused if set(item["categories"]) & set(after[j]["categories"])]
        source = before_text[i][:1500]
        scores = [(SequenceMatcher(None, source, after_text[j][:1500]).ratio(),j) for j in candidates
                  if min(len(source),len(after_text[j][:1500])) >= .43*max(len(source),len(after_text[j][:1500]))]
        if scores:
            score, best = max(scores,key=lambda entry:(entry[0],-entry[1]))
            if score >= .60:
                consume(i, best)
    changes = []
    for i, item in enumerate(before):
        replacement = after[pairs[i]] if i in pairs else None
        old_rules = {f["rule"] for f in item["findings"]}
        new_rules = {f["rule"] for f in replacement["findings"]} if replacement else set()
        if replacement and item["text"] == replacement["text"] and item["severity"] == replacement["severity"] and old_rules == new_rules:
            continue
        changes.append({"kind":"modified" if replacement else "removed",
                        "before":item, "after":replacement, "introduced":sorted(new_rules-old_rules),
                        "potentially_resolved":sorted(old_rules-new_rules)})
    changes.extend({"kind":"added","before":None,"after":after[j],
                    "introduced":[f["rule"] for f in after[j]["findings"]],"potentially_resolved":[]}
                   for j in sorted(unused))
    return {"original":original["name"],"revised":revised["name"],"before_severity":original["overall"],
            "after_severity":revised["overall"],"changes":changes}

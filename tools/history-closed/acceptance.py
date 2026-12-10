"""Closed fixture expectations, checked again before staging admission."""
SINGLE = {"CONTROL":"UNCHANGED", "REPLACE":"SAME_REPLACE", "PUSH":"SAME_PUSH"}
MULTIPLE = {"RELOAD":"TWO_COMMITS_SAME_URL", "OTHER_URL":"TWO_COMMITS_OTHER_URL"}
EXPECTED_GATE = {**SINGLE, **MULTIPLE}


def accepted(role, row):
    retired = row.get("retirement", {})
    if not (retired.get("unitExit") == "CLEAN" and retired.get("unitCollected") is True and
            retired.get("rootRemoved") is True):
        return False
    if role in SINGLE:
        return (row.get("singleDocument") is True and row.get("secondDocumentRejected") is False and
                row.get("classification") == SINGLE[role])
    if role not in MULTIPLE:
        return False
    evidence = row.get("evidence", {})
    return (row.get("singleDocument") is False and row.get("secondDocumentRejected") is True and
            row.get("committedPair") == MULTIPLE[role] and evidence.get("sameFrame") is True and
            evidence.get("sameLoader") is False and evidence.get("docResponses") == 2 and
            evidence.get("frameCommits") == 2 and evidence.get("sameDocument") == 0)

CURRENT = {"INK":"CURRENT_INK","WHITE":"CURRENT_BLANK","ERROR":"CURRENT_ERROR","MOVE":"CURRENT_BINDING"}

def current_accepted(rows):
    if type(rows) is not dict or set(rows)!=set(CURRENT):
        return False
    return all(rows[key]==dict(label=label, collected=True) for key,label in CURRENT.items())

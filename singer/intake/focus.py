"""One optional addition after seven distinct newly released Taiwan drama actors."""
from collections import deque

MIN_TW = 7
TW_KINDS = {"台劇", "臺劇", "台灣偶像劇", "臺灣偶像劇", "台灣電視劇", "臺灣電視劇"}


def drama_run(latest):
    """Only the last up-to-seven relevant IDs carry over. Never bank extra slots."""
    ids = latest.get("taiwanDramaRun", [])
    if not isinstance(ids,list) or len(ids)>MIN_TW or len(set(ids))!=len(ids) or not all(isinstance(v,str) and v for v in ids):
        raise ValueError("invalid_taiwan_drama_history")
    return deque(ids, maxlen=MIN_TW)


def allow_person(run, pid, role, market, topics, kind):
    """Call only after all per-person checks pass. Alternate photos never enter here."""
    if market == "taiwan" and role == "actor" and kind in TW_KINDS and "drama" in topics:
        if pid in run:
            raise ValueError("duplicate_in_drama_history")
        run.append(pid)
        return
    if market == "korea":
        if role != "actor" or kind != "韓劇" or "korea" not in topics or "drama" in topics:
            raise ValueError("korean_drama_only")
    elif market != "taiwan":
        raise ValueError("market")
    if len(run) < MIN_TW:
        raise ValueError("needs_seven_taiwan_drama_actors")
    run.clear()


def select_due(due, can_add_korea, limit):
    """Filter after applying cooldown, completed names and retry priority."""
    taiwan = [item for item in due if item[1] == "taiwan"]
    korean = next((item for item in due if item[1] == "korea"), None)
    if can_add_korea and korean and limit > 0:
        return taiwan[:limit-1] + [korean]
    return taiwan[:limit]

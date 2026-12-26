from dataclasses import dataclass

FAIL_TO_PASS = "FAIL_TO_PASS"
PASS_TO_PASS = "PASS_TO_PASS"
FAIL_TO_FAIL = "FAIL_TO_FAIL"
PASS_TO_FAIL = "PASS_TO_FAIL"
UNMATCHED = "UNMATCHED"

BUCKETS = (FAIL_TO_PASS, PASS_TO_PASS, FAIL_TO_FAIL, PASS_TO_FAIL, UNMATCHED)

@dataclass(frozen=True)
class SwtVerdict:
    resolved: bool
    added_f2p: tuple[str, ...]
    missing_f2p: tuple[str, ...]
    added_p2f: tuple[str, ...]
    added_f2f: tuple[str, ...]

def status_map(results: tuple[tuple[str, str], ...]) -> dict[str, str]:
    groups = {}
    for status, nodeid in results:
        groups.setdefault(nodeid, []).append(status)

    nodeid_status_map = {}
    for key, values in groups.items():
        if all(status == "PASSED" for status in values):
            nodeid_status_map[key] = "P"
        elif "FAILED" in values:
            nodeid_status_map[key] = "F"
        else:
            nodeid_status_map[key] = "X"

    return nodeid_status_map

def transitions(pre: dict[str, str], post: dict[str, str]) -> dict[str, tuple[str, ...]]:
    nodeids = set(pre) | set(post)
    nodeid_transitions = {bucket: [] for bucket in BUCKETS}

    for nodeid in nodeids:
        pre_code = pre.get(nodeid, "X")
        post_code = post.get(nodeid, "X")

        if pre_code in ("F", "X"):
            if post_code == "P":
                nodeid_transitions[FAIL_TO_PASS].append(nodeid)
            elif post_code == "F":
                nodeid_transitions[FAIL_TO_FAIL].append(nodeid)
            elif post_code == "X":
                nodeid_transitions[UNMATCHED].append(nodeid)

        else:
            if post_code == "P":
                nodeid_transitions[PASS_TO_PASS].append(nodeid)
            else:
                nodeid_transitions[PASS_TO_FAIL].append(nodeid)

    for bucket, bucket_nodeids in nodeid_transitions.items():
        nodeid_transitions[bucket] = tuple(sorted(bucket_nodeids))

    return nodeid_transitions

def swt_verdict(pred: dict[str, tuple[str, ...]], base: dict[str, tuple[str, ...]]) -> SwtVerdict:
    added_f2p = set(pred[FAIL_TO_PASS]) - set(base[FAIL_TO_PASS])
    missing_f2p = set(base[FAIL_TO_PASS]) - set(pred[FAIL_TO_PASS])
    added_p2f = set(pred[PASS_TO_FAIL]) - set(base[PASS_TO_FAIL])
    added_f2f = set(pred[FAIL_TO_FAIL]) - set(base[FAIL_TO_FAIL])

    if added_p2f or added_f2f or missing_f2p:
        resolved = False
    elif len(added_f2p) > 0:
        resolved = True
    else:
        resolved = False

    verdict = SwtVerdict(resolved=resolved, added_f2f=tuple(sorted(added_f2f)), added_f2p=tuple(sorted(added_f2p)), added_p2f=tuple(sorted(added_p2f)), missing_f2p=tuple(sorted(missing_f2p)))
    return verdict
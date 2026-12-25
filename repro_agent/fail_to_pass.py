FAIL_TO_PASS = "FAIL_TO_PASS"
PASS_TO_PASS = "PASS_TO_PASS"
FAIL_TO_FAIL = "FAIL_TO_FAIL"
PASS_TO_FAIL = "PASS_TO_FAIL"
UNMATCHED = "UNMATCHED"

BUCKETS = (FAIL_TO_PASS, PASS_TO_PASS, FAIL_TO_FAIL, PASS_TO_FAIL, UNMATCHED)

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
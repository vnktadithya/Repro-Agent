# The one place in the repo that downloads from Hugging Face.
# Every dataset we read is pinned to a full commit sha, so the same call
# returns the same rows forever, whatever is pushed to the Hub later.
import time

from datasets import load_dataset
from datasets.exceptions import DatasetNotFoundError
from huggingface_hub.errors import (
    BadRequestError,
    DisabledRepoError,
    GatedRepoError,
    HFValidationError,
    RemoteEntryNotFoundError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
)

from mining.backoff_utils import compute_backoff

SWE_BENCH_LITE = "princeton-nlp/SWE-bench_Lite"
SWE_BENCH_LITE_REVISION = "6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2"

SWT_BENCH_LITE_ZSB = "nmuendler/SWT-bench_Lite_bm25_27k_zsb"
SWT_BENCH_LITE_ZSB_REVISION = "2c5fc9dfb431b68aa72dd2083fc74ea9235eff20"

MAX_ATTEMPTS = 5

# Errors that fail the same way on every attempt: a wrong repo, revision or
# file, a gated or disabled repo, a malformed request, or (ValueError, raised
# by datasets) an unknown split or config. Retrying them cannot help.
# datasets wraps the hub's RevisionNotFoundError in its own
# DatasetNotFoundError, so that one is listed too; without it a bad revision
# was retried 4 times (36 s). FileNotFoundError is deliberately not listed:
# it appears inside the chain of a network-down failure, which must be retried.
#
# Everything else is retried. We list what is permanent instead of what is
# transient because the transport-error classes change between library
# versions (requests, then httpx, now httpx2), so a list of them goes stale
# without warning. Getting it wrong one way costs about 30 s of backoff on a
# permanent error; getting it wrong the other way fails the run on a network
# reset, which on this connection happens often.
#
# huggingface_hub also retries internally, 5 times per attempt here, so a dead
# network (it arrives as builtins.ConnectionError) takes about 2.5 min before
# the final error.
_PERMANENT_ERRORS = (
    DatasetNotFoundError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
    GatedRepoError,
    DisabledRepoError,
    RemoteEntryNotFoundError,
    HFValidationError,
    BadRequestError,
    ValueError,
)


def load_split(dataset, revision, split):
    """Load one split of a pinned dataset, retrying when the network drops."""
    for attempt in range(MAX_ATTEMPTS):
        try:
            return load_dataset(dataset, revision=revision, split=split)
        # The permanent errors come first: several of them are subclasses of
        # HfHubHTTPError, which is an OSError, so `except Exception` would
        # otherwise catch them and retry.
        except _PERMANENT_ERRORS:
            raise
        except Exception as e:
            last_error = e
            reason = type(e).__name__
            time_to_wait = compute_backoff(attempt)

        if attempt == MAX_ATTEMPTS - 1:
            break
        print(f"  retry {attempt + 1}/{MAX_ATTEMPTS - 1}: {dataset} {reason}, waiting {time_to_wait:.0f}s")
        time.sleep(time_to_wait)

    raise RuntimeError(f"gave up on {dataset}@{revision} after {MAX_ATTEMPTS} attempts ({reason})") from last_error

"""Run `portolan push` (or any portolan command) with obstore uploads routed
around two Source Cooperative gateway limits.

Usage, from the catalog directory, with the remote in ../.env and session
credentials exported from `source-coop login` + `source-coop creds`:

    python3 ../tools/push_source_coop.py push --concurrency 2

Observed 2026-12-09 against s3://tge-labs with portolan-cli 0.8.0 and
obstore 0.8.2. Every file under ~8 MB pushes fine with plain `portolan push`;
this wrapper exists for the larger ones.

1. Multipart uploads fail: the abort DELETE returns 403 SignatureDoesNotMatch
   because the gateway re-signs for s3.us-west-2.amazonaws.com while the
   client signed for data.source.coop. So force single-part PUTs.
2. obstore's single-part PUT of a body over ~8 MB never completes against the
   gateway ("error sending request" after the 180 s retry timeout), while
   boto3's PutObject of the same bytes succeeds. So hand large bodies to
   boto3.

Small bodies still go through obstore, which keeps portolan's conditional
(e_tag) writes intact.
"""
import os
import sys
from pathlib import Path

import boto3
import obstore

BIG = 8 * 1024 * 1024
BUCKET = os.environ["PORTOLAN_REMOTE"].split("//", 1)[1].split("/", 1)[0]
_s3 = boto3.Session(profile_name=os.environ.get("PORTOLAN_AWS_PROFILE", "source-coop")).client(
    "s3", endpoint_url=os.environ["PORTOLAN_S3_ENDPOINT"]
)

_put = obstore.put
_put_async = obstore.put_async


def _body(file):
    if isinstance(file, (str, Path)):
        return Path(file).read_bytes()
    return file


def _route(store, path, file, kw):
    """Returns (handled, result). Large bodies go to boto3."""
    body = _body(file)
    if isinstance(body, bytes) and len(body) > BIG and "mode" not in kw:
        _s3.put_object(Bucket=BUCKET, Key=path, Body=body)
        print(f"   [boto3] {path} ({len(body)/1048576:.1f} MB)", flush=True)
        return True, None, body
    return False, None, body


def put(store, path, file, **kw):
    kw.pop("max_concurrency", None)
    handled, _, body = _route(store, path, file, kw)
    if handled:
        return None
    kw["use_multipart"] = False
    return _put(store, path, body, **kw)


async def put_async(store, path, file, **kw):
    kw.pop("max_concurrency", None)
    handled, _, body = _route(store, path, file, kw)
    if handled:
        return None
    kw["use_multipart"] = False
    return await _put_async(store, path, body, **kw)


obstore.put = put
obstore.put_async = put_async

from portolan_cli.cli import cli  # noqa: E402

sys.argv = ["portolan"] + sys.argv[1:]
cli()

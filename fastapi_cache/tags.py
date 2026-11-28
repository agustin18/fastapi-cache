"""Private validation and domain separation for literal cache tags."""

import hashlib
import json
import re
from typing import List, Optional, Sequence, Tuple

_TAG = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def normalize_tags(tags: Optional[Sequence[str]]) -> Tuple[str, ...]:
    if tags is None:
        return ()
    if isinstance(tags, (str, bytes)) or not isinstance(tags, Sequence):
        raise TypeError("tags must be a sequence of strings")
    if len(tags) > 8:
        raise ValueError("Invalid cache tag count")
    result: List[str] = []
    for tag in tags:
        if type(tag) is not str or _TAG.fullmatch(tag) is None:
            raise ValueError("Invalid cache tag")
        if tag in result or len(result) >= 8:
            raise ValueError("Invalid cache tag count or duplicate")
        result.append(tag)
    return tuple(sorted(result))


def tagged_digest(logical_digest: str, tags: Tuple[str, ...]) -> str:
    # Compose an existing app-key digest, not raw application input.
    # This is cache identity, not password hashing or secret protection.
    # Legacy hashes valid UTF-8 text; the non-UTF-8 domain byte prevents
    # an untagged custom builder from supplying the same preimage.
    framed = json.dumps((logical_digest, tags), ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(b"\xfffastapi-cache-tags-v1\0" + framed.encode("ascii")).hexdigest()


def validate_tag_ttl(expire: Optional[int], *, maximum: Optional[int] = None) -> int:
    if type(expire) is not int or expire <= 0:
        raise ValueError("Tags require a positive integer TTL")
    if maximum is not None and expire > maximum:
        raise ValueError("Tagged TTL exceeds backend limit")
    return expire

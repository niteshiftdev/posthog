import re
from typing import TYPE_CHECKING, Any, Optional

from ..utils import HogVMException, _require_string
from .print import print_hog_string_output

if TYPE_CHECKING:
    from posthog.models import Team


def concat(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    return "".join([print_hog_string_output(arg) if arg is not None else "" for arg in args])


def base64Encode(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    import base64

    return base64.b64encode(args[0].encode()).decode()


def base64Decode(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    import base64

    return base64.b64decode(args[0].encode()).decode()


def encodeURLComponent(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    import urllib.parse

    return urllib.parse.quote(args[0], safe="")


def decodeURLComponent(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    import urllib.parse

    return urllib.parse.unquote(args[0])


def tryDecodeURLComponent(
    args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float
) -> Optional[str]:
    import re
    import urllib.parse

    s = args[0]
    if not s:
        return s

    # JavaScript's decodeURIComponent throws on invalid percent-encoding
    # Python's unquote is lenient, so check for % not followed by 2 hex digits
    if re.search(r"%(?![0-9A-Fa-f]{2})", s):
        return None

    try:
        return urllib.parse.unquote(s)
    except Exception:
        return None


def position(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> int:
    return (args[0].index(str(args[1])) + 1) if isinstance(args[0], str) and str(args[1]) in args[0] else 0


def positionCaseInsensitive(
    args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float
) -> int:
    return (
        (args[0].lower().index(str(args[1]).lower()) + 1)
        if isinstance(args[0], str) and str(args[1]).lower() in args[0].lower()
        else 0
    )


def trim(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    char = str(args[1]) if len(args) > 1 and isinstance(args[1], str) else None
    if len(args) > 1:
        if char is None:
            char = " "
        if len(char) > 1:
            return ""
    return args[0].strip(char)


def trimLeft(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    char = str(args[1]) if len(args) > 1 and isinstance(args[1], str) else None
    if len(args) > 1:
        if char is None:
            char = " "
        if len(char) > 1:
            return ""
    return args[0].lstrip(char)


def trimRight(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    char = str(args[1]) if len(args) > 1 and isinstance(args[1], str) else None
    if len(args) > 1:
        if char is None:
            char = " "
        if len(char) > 1:
            return ""
    return args[0].rstrip(char)


def splitByString(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> list:
    separator = args[0]
    string = args[1]
    if len(args) > 2 and args[2] is not None:
        parts = string.split(separator, args[2])
        if len(parts) > args[2]:
            return parts[: args[2]]
        return parts
    return string.split(separator)


def startsWith(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> bool:
    return isinstance(args[0], str) and isinstance(args[1], str) and args[0].startswith(args[1])


def substring(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> Any:
    # substring(str, start, length)
    # start is 1-based.
    s = args[0]
    start = args[1]
    if not isinstance(s, str):
        return ""
    start_idx = start - 1
    length = args[2] if len(args) > 2 else len(s) - start_idx
    if start_idx < 0 or length < 0:
        return ""
    end_idx = start_idx + length
    return s[start_idx:end_idx] if 0 <= start_idx < len(s) else ""


def multiSearchAnyCaseInsensitive(args: list[Any], team, stdout, timeout):
    if args[0] is None or args[1] is None:
        return 0
    haystack = str(args[0]).lower()
    needles = args[1] if isinstance(args[1], list) else []
    return int(any(str(needle).lower() in haystack for needle in needles))


def extractRegex(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    """
    Extract substring matching a regex pattern.
    Matches ClickHouse extract(haystack, pattern) behavior:
    - Returns first capture group if pattern has groups
    - Returns whole match if no capture groups
    - Returns empty string if no match
    """
    if args[0] is None or args[1] is None:
        return ""
    haystack = str(args[0])
    pattern = str(args[1])
    try:
        match = re.search(pattern, haystack)
        if not match:
            return ""
        if match.lastindex and match.lastindex >= 1:
            return match.group(1) or ""
        return match.group(0) or ""
    except re.error:
        return ""


def match(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> bool:
    if args[1] is None or args[0] is None:
        return False
    input_string = _require_string(args[0], "input", "match")
    pattern = _require_string(args[1], "pattern", "match")
    try:
        return re.search(pattern, input_string) is not None
    except re.error as e:
        raise HogVMException(f"Invalid regex pattern: {e}") from e

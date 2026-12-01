import time
import random
import datetime
import dataclasses
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Optional

import pytz

from ..objects import is_hog_callable, is_hog_closure, is_hog_error, new_hog_error
from ..utils import HogVMException, like
from .array import (
    arrayPopBack,
    arrayPopFront,
    arrayPushBack,
    arrayPushFront,
    arrayReverse,
    arrayReverseSort,
    arraySort,
    arrayStringConcat,
    has,
    indexOf,
    keys,
    range_fn,
    values,
)
from .crypto import md5, sha1, sha1HmacChain, sha256, sha256HmacChain
from .date import (
    formatDateTime,
    fromUnixTimestamp,
    fromUnixTimestampMilli,
    is_hog_date,
    is_hog_datetime,
    now,
    toDate,
    toDateTime,
    toTimeZone,
    toUnixTimestamp,
    toUnixTimestampMilli,
)
from .date_arithmetic import (
    _formatDateTime,
    addDays,
    apply_interval_to_datetime,
    date_add,
    date_diff,
    date_trunc,
    extract,
    today,
    toIntervalDay,
    toIntervalHour,
    toIntervalMinute,
    toIntervalMonth,
    toMonth_fn,
    toStartOfDay,
    toStartOfHour,
    toStartOfMonth,
    toStartOfWeek,
    toYear,
    toYYYYMM,
    trunc_to_unit,
)
from .ip import isIPAddressInRange
from .json import (
    JSONExtractArrayRaw,
    JSONExtractBool,
    JSONExtractFloat,
    JSONExtractGeneric,
    JSONExtractInt,
    JSONExtractString,
    JSONHas,
    JSONLength,
    isValidJSON,
    jsonParse,
    jsonStringify,
)
from .logic import (
    and_fn,
    assumeNotNull,
    coalesce,
    equals,
    floor_fn,
    greater,
    greaterOrEquals,
    if_fn,
    in_fn,
    less,
    lessOrEquals,
    max2,
    min2,
    minus,
    multiIf,
    not_fn,
    notEquals,
    or_fn,
    plus,
    round_fn,
)
from .print import print_hog_string_output
from .string import (
    base64Decode,
    base64Encode,
    concat,
    decodeURLComponent,
    encodeURLComponent,
    extractRegex,
    match,
    multiSearchAnyCaseInsensitive,
    position,
    positionCaseInsensitive,
    splitByString,
    startsWith,
    substring,
    trim,
    trimLeft,
    trimRight,
    tryDecodeURLComponent,
)

if TYPE_CHECKING:
    from posthog.models import Team


@dataclasses.dataclass
class STLFunction:
    fn: Callable[[list[Any], Optional["Team"], list[str] | None, float], Any]
    minArgs: Optional[int] = None
    maxArgs: Optional[int] = None
    # Blocks the thread on time or I/O the VM's cooperative timeout can't interrupt, so callers
    # that run untrusted Hog on a request thread (e.g. HogQL placeholders) must refuse it.
    is_blocking: bool = False


def toString(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float):
    if isinstance(args[0], dict) and is_hog_datetime(args[0]):
        dt = datetime.datetime.fromtimestamp(args[0]["dt"], pytz.timezone(args[0]["zone"] or "UTC"))
        if args[0]["zone"] == "UTC":
            return dt.isoformat("T", "milliseconds").replace("+00:00", "") + "Z"
        return dt.isoformat("T", "milliseconds")
    elif isinstance(args[0], dict) and is_hog_date(args[0]):
        year = args[0]["year"]
        month = args[0]["month"]
        day = args[0]["day"]
        return f"{year}-{month:02d}-{day:02d}"
    elif isinstance(args[0], dict) and is_hog_error(args[0]):
        return (
            f"{args[0]['name']}({toString(args[0]['message'], team, stdout, timeout)}"
            + (f", {toString(args[0]['payload'], team, stdout, timeout)}" if "payload" in args[0] else "")
            + ")"
        )
    elif args[0] is True:
        return "true"
    elif args[0] is False:
        return "false"
    elif args[0] is None:
        return "null"
    else:
        return str(args[0])


def toInt(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float):
    try:
        if is_hog_datetime(args[0]):
            return int(args[0]["dt"])
        elif is_hog_date(args[0]):
            return (
                datetime.datetime(args[0]["year"], args[0]["month"], args[0]["day"]) - datetime.datetime(1970, 1, 1)
            ).days
        return int(args[0])
    except ValueError:
        return None


def toFloat(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float):
    try:
        if is_hog_datetime(args[0]):
            return float(args[0]["dt"])
        elif is_hog_date(args[0]):
            return float(
                (
                    datetime.datetime(args[0]["year"], args[0]["month"], args[0]["day"]) - datetime.datetime(1970, 1, 1)
                ).days
            )
        return float(args[0])
    except ValueError:
        return None


# ifNull is complied into JUMP instructions. Keeping the function here for backwards compatibility
def ifNull(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float):
    if args[0] is not None:
        return args[0]
    else:
        return args[1]


def empty(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float):
    if isinstance(args[0], bool) or isinstance(args[0], int) or isinstance(args[0], float):
        return False
    return not bool(args[0])


def length(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float):
    if args[0] is None:
        raise HogVMException("Can not call length on null")
    return len(args[0])


def sleep(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float):
    # Clamp to the VM's remaining budget (`timeout`) so a script can't pin the thread past its cap.
    time.sleep(max(0.0, min(args[0], timeout)))
    return None


def print(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float):
    if stdout is not None:
        value = " ".join(map(print_hog_string_output, args))
        stdout.append(value)
    return


def run(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> list[Any]:
    if team is None:
        return []
    from posthog.hogql.query import execute_hogql_query

    response = execute_hogql_query(query=args[0], team=team)
    return response.results


def generateUUIDv4(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    import uuid

    return str(uuid.uuid4())


def randomFloat(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> float:
    return random.random()


def _typeof(args: list[Any], team: Optional["Team"], stdout: Optional[list[str]], timeout: float) -> str:
    if args[0] is None:
        return "null"
    elif is_hog_datetime(args[0]):
        return "datetime"
    elif is_hog_date(args[0]):
        return "date"
    elif is_hog_error(args[0]):
        return "error"
    elif is_hog_callable(args[0]) or is_hog_closure(args[0]):
        return "function"
    elif isinstance(args[0], list):
        return "array"
    elif isinstance(args[0], tuple):
        return "tuple"
    elif isinstance(args[0], dict):
        return "object"
    elif args[0] is True or args[0] is False:
        return "boolean"
    elif isinstance(args[0], int):
        return "integer"
    elif isinstance(args[0], float):
        return "float"
    elif isinstance(args[0], str):
        return "string"
    return "unknown"


STL: dict[str, STLFunction] = {
    "concat": STLFunction(fn=concat, minArgs=1, maxArgs=None),
    "match": STLFunction(fn=match, minArgs=2, maxArgs=2),
    "extractRegex": STLFunction(fn=extractRegex, minArgs=2, maxArgs=2),
    "like": STLFunction(fn=lambda args, team, stdout, timeout: like(args[0], args[1]), minArgs=2, maxArgs=2),
    "ilike": STLFunction(fn=lambda args, team, stdout, timeout: like(args[0], args[1], True), minArgs=2, maxArgs=2),
    "notLike": STLFunction(fn=lambda args, team, stdout, timeout: not like(args[0], args[1]), minArgs=2, maxArgs=2),
    "notILike": STLFunction(
        fn=lambda args, team, stdout, timeout: not like(args[0], args[1], True), minArgs=2, maxArgs=2
    ),
    "toString": STLFunction(fn=toString, minArgs=1, maxArgs=1),
    "toUUID": STLFunction(fn=toString, minArgs=1, maxArgs=1),
    "toInt": STLFunction(fn=toInt, minArgs=1, maxArgs=1),
    "toFloat": STLFunction(fn=toFloat, minArgs=1, maxArgs=1),
    "ifNull": STLFunction(fn=ifNull, minArgs=2, maxArgs=2),
    "isNull": STLFunction(fn=lambda args, team, stdout, timeout: args[0] is None, minArgs=1, maxArgs=1),
    "isNotNull": STLFunction(fn=lambda args, team, stdout, timeout: args[0] is not None, minArgs=1, maxArgs=1),
    "length": STLFunction(fn=length, minArgs=1, maxArgs=1),
    "empty": STLFunction(fn=empty, minArgs=1, maxArgs=1),
    "notEmpty": STLFunction(
        fn=lambda args, team, stdout, timeout: not empty(args, team, stdout, timeout), minArgs=1, maxArgs=1
    ),
    "tuple": STLFunction(fn=lambda args, team, stdout, timeout: tuple(args), minArgs=0, maxArgs=None),
    "lower": STLFunction(
        fn=lambda args, team, stdout, timeout: args[0].lower() if args[0] is not None else None, minArgs=1, maxArgs=1
    ),
    "upper": STLFunction(fn=lambda args, team, stdout, timeout: args[0].upper(), minArgs=1, maxArgs=1),
    "reverse": STLFunction(fn=lambda args, team, stdout, timeout: args[0][::-1], minArgs=1, maxArgs=1),
    "print": STLFunction(fn=print, minArgs=0, maxArgs=None),
    "jsonParse": STLFunction(fn=jsonParse, minArgs=1, maxArgs=1),
    "jsonStringify": STLFunction(fn=jsonStringify, minArgs=1, maxArgs=1),
    "JSONHas": STLFunction(fn=JSONHas, minArgs=2, maxArgs=None),
    "isValidJSON": STLFunction(fn=isValidJSON, minArgs=1, maxArgs=1),
    "JSONLength": STLFunction(fn=JSONLength, minArgs=2, maxArgs=None),
    "JSONExtractBool": STLFunction(fn=JSONExtractBool, minArgs=1, maxArgs=None),
    "base64Encode": STLFunction(fn=base64Encode, minArgs=1, maxArgs=1),
    "base64Decode": STLFunction(fn=base64Decode, minArgs=1, maxArgs=1),
    "encodeURLComponent": STLFunction(fn=encodeURLComponent, minArgs=1, maxArgs=1),
    "decodeURLComponent": STLFunction(fn=decodeURLComponent, minArgs=1, maxArgs=1),
    "tryDecodeURLComponent": STLFunction(fn=tryDecodeURLComponent, minArgs=1, maxArgs=1),
    "replaceOne": STLFunction(
        fn=lambda args, team, stdout, timeout: args[0].replace(args[1], args[2], 1), minArgs=3, maxArgs=3
    ),
    "replaceAll": STLFunction(
        fn=lambda args, team, stdout, timeout: args[0].replace(args[1], args[2]), minArgs=3, maxArgs=3
    ),
    "position": STLFunction(fn=position, minArgs=2, maxArgs=2),
    "positionCaseInsensitive": STLFunction(fn=positionCaseInsensitive, minArgs=2, maxArgs=2),
    "trim": STLFunction(fn=trim, minArgs=1, maxArgs=2),
    "trimLeft": STLFunction(fn=trimLeft, minArgs=1, maxArgs=2),
    "trimRight": STLFunction(fn=trimRight, minArgs=1, maxArgs=2),
    "splitByString": STLFunction(fn=splitByString, minArgs=2, maxArgs=3),
    "generateUUIDv4": STLFunction(fn=generateUUIDv4, minArgs=0, maxArgs=0),
    "randomFloat": STLFunction(fn=randomFloat, minArgs=0, maxArgs=0),
    "sha256Hex": STLFunction(fn=lambda args, team, stdout, timeout: sha256(args[0]), minArgs=1, maxArgs=1),
    "sha256": STLFunction(
        fn=lambda args, team, stdout, timeout: sha256(args[0], args[1] if len(args) > 1 else "hex"),
        minArgs=1,
        maxArgs=2,
    ),
    "sha1Hex": STLFunction(fn=lambda args, team, stdout, timeout: sha1(args[0]), minArgs=1, maxArgs=1),
    "sha1": STLFunction(
        fn=lambda args, team, stdout, timeout: sha1(args[0], args[1] if len(args) > 1 else "hex"),
        minArgs=1,
        maxArgs=2,
    ),
    "md5Hex": STLFunction(fn=lambda args, team, stdout, timeout: md5(args[0]), minArgs=1, maxArgs=1),
    "md5": STLFunction(
        fn=lambda args, team, stdout, timeout: md5(args[0], args[1] if len(args) > 1 else "hex"), minArgs=1, maxArgs=2
    ),
    "sha1HmacChainHex": STLFunction(
        fn=lambda args, team, stdout, timeout: sha1HmacChain(args[0], "hex"),
        minArgs=1,
        maxArgs=1,
    ),
    "sha1HmacChain": STLFunction(
        fn=lambda args, team, stdout, timeout: sha1HmacChain(args[0], args[1] if len(args) > 1 else "hex"),
        minArgs=1,
        maxArgs=2,
    ),
    "sha256HmacChainHex": STLFunction(
        fn=lambda args, team, stdout, timeout: sha256HmacChain(args[0], "hex"),
        minArgs=1,
        maxArgs=1,
    ),
    "sha256HmacChain": STLFunction(
        fn=lambda args, team, stdout, timeout: sha256HmacChain(args[0], args[1] if len(args) > 1 else "hex"),
        minArgs=1,
        maxArgs=2,
    ),
    "isIPAddressInRange": STLFunction(
        fn=lambda args, team, stdout, timeout: isIPAddressInRange(args[0], args[1]), minArgs=2, maxArgs=2
    ),
    "keys": STLFunction(fn=keys, minArgs=1, maxArgs=1),
    "values": STLFunction(fn=values, minArgs=1, maxArgs=1),
    "indexOf": STLFunction(fn=indexOf, minArgs=2, maxArgs=2),
    "arrayPushBack": STLFunction(fn=arrayPushBack, minArgs=2, maxArgs=2),
    "arrayPushFront": STLFunction(fn=arrayPushFront, minArgs=2, maxArgs=2),
    "arrayPopBack": STLFunction(fn=arrayPopBack, minArgs=1, maxArgs=1),
    "arrayPopFront": STLFunction(fn=arrayPopFront, minArgs=1, maxArgs=1),
    "arraySort": STLFunction(fn=arraySort, minArgs=1, maxArgs=1),
    "arrayReverse": STLFunction(fn=arrayReverse, minArgs=1, maxArgs=1),
    "arrayReverseSort": STLFunction(fn=arrayReverseSort, minArgs=1, maxArgs=1),
    "arrayStringConcat": STLFunction(fn=arrayStringConcat, minArgs=1, maxArgs=2),
    "has": STLFunction(fn=has, minArgs=2, maxArgs=2),
    "now": STLFunction(fn=lambda args, team, stdout, timeout: now(), minArgs=0, maxArgs=0),
    "toUnixTimestamp": STLFunction(
        fn=lambda args, team, stdout, timeout: toUnixTimestamp(args[0], args[1] if len(args) > 1 else None),
        minArgs=1,
        maxArgs=2,
    ),
    "fromUnixTimestamp": STLFunction(
        fn=lambda args, team, stdout, timeout: fromUnixTimestamp(args[0]), minArgs=1, maxArgs=1
    ),
    "toUnixTimestampMilli": STLFunction(
        fn=lambda args, team, stdout, timeout: toUnixTimestampMilli(args[0]), minArgs=1, maxArgs=2
    ),
    "fromUnixTimestampMilli": STLFunction(
        fn=lambda args, team, stdout, timeout: fromUnixTimestampMilli(args[0]), minArgs=1, maxArgs=1
    ),
    "toTimeZone": STLFunction(
        fn=lambda args, team, stdout, timeout: toTimeZone(args[0], args[1]), minArgs=2, maxArgs=2
    ),
    "toDate": STLFunction(fn=lambda args, team, stdout, timeout: toDate(args[0]), minArgs=1, maxArgs=1),
    "toDateTime": STLFunction(fn=lambda args, team, stdout, timeout: toDateTime(args[0]), minArgs=1, maxArgs=2),
    "formatDateTime": STLFunction(fn=_formatDateTime, minArgs=2, maxArgs=3),
    "HogError": STLFunction(
        fn=lambda args, team, stdout, timeout: new_hog_error(args[0], args[1], args[2] if len(args) > 2 else None),
        minArgs=1,
        maxArgs=3,
    ),
    "Error": STLFunction(
        fn=lambda args, team, stdout, timeout: new_hog_error(
            "Error", args[0] if len(args) > 0 else None, args[1] if len(args) > 1 else None
        ),
        minArgs=0,
        maxArgs=2,
    ),
    "RetryError": STLFunction(
        fn=lambda args, team, stdout, timeout: new_hog_error("RetryError", args[0], args[1] if len(args) > 1 else None),
        minArgs=0,
        maxArgs=2,
    ),
    "NotImplementedError": STLFunction(
        fn=lambda args, team, stdout, timeout: new_hog_error(
            "NotImplementedError", args[0], args[1] if len(args) > 1 else None
        ),
        minArgs=0,
        maxArgs=2,
    ),
    "typeof": STLFunction(fn=_typeof, minArgs=1, maxArgs=1),
    "JSONExtract": STLFunction(fn=JSONExtractGeneric, minArgs=2),
    "JSONExtractArrayRaw": STLFunction(fn=JSONExtractArrayRaw, minArgs=1),
    "JSONExtractFloat": STLFunction(fn=JSONExtractFloat, minArgs=1),
    "JSONExtractInt": STLFunction(fn=JSONExtractInt, minArgs=1),
    "JSONExtractString": STLFunction(fn=JSONExtractString, minArgs=1),
    "and": STLFunction(fn=and_fn, minArgs=2, maxArgs=2),
    "addDays": STLFunction(fn=addDays, minArgs=2, maxArgs=2),
    "assumeNotNull": STLFunction(fn=assumeNotNull, minArgs=1, maxArgs=1),
    "coalesce": STLFunction(fn=coalesce, minArgs=1, maxArgs=None),
    "dateAdd": STLFunction(fn=date_add, minArgs=3, maxArgs=3),
    "dateDiff": STLFunction(fn=date_diff, minArgs=3, maxArgs=3),
    "dateTrunc": STLFunction(fn=date_trunc, minArgs=2, maxArgs=2),
    "equals": STLFunction(fn=equals, minArgs=2, maxArgs=2),
    "extract": STLFunction(fn=extract, minArgs=2, maxArgs=2),
    "floor": STLFunction(fn=floor_fn, minArgs=1, maxArgs=1),
    "greater": STLFunction(fn=greater, minArgs=2, maxArgs=2),
    "greaterOrEquals": STLFunction(fn=greaterOrEquals, minArgs=2, maxArgs=2),
    "if": STLFunction(fn=if_fn, minArgs=3, maxArgs=3),
    "in": STLFunction(fn=in_fn, minArgs=2, maxArgs=2),
    "less": STLFunction(fn=less, minArgs=2, maxArgs=2),
    "lessOrEquals": STLFunction(fn=lessOrEquals, minArgs=2, maxArgs=2),
    "min2": STLFunction(fn=min2, minArgs=2, maxArgs=2),
    "max2": STLFunction(fn=max2, minArgs=2, maxArgs=2),
    "minus": STLFunction(fn=minus, minArgs=2, maxArgs=2),
    "multiIf": STLFunction(fn=multiIf, minArgs=3),
    "not": STLFunction(fn=not_fn, minArgs=1, maxArgs=1),
    "notEquals": STLFunction(fn=notEquals, minArgs=2, maxArgs=2),
    "or": STLFunction(fn=or_fn, minArgs=2, maxArgs=2),
    "plus": STLFunction(fn=plus, minArgs=2, maxArgs=2),
    "range": STLFunction(fn=range_fn, minArgs=1, maxArgs=2),
    "round": STLFunction(fn=round_fn, minArgs=1, maxArgs=1),
    "startsWith": STLFunction(fn=startsWith, minArgs=2, maxArgs=2),
    "substring": STLFunction(fn=substring, minArgs=2, maxArgs=3),
    "toIntervalDay": STLFunction(fn=toIntervalDay, minArgs=1, maxArgs=1),
    "toIntervalHour": STLFunction(fn=toIntervalHour, minArgs=1, maxArgs=1),
    "toIntervalMinute": STLFunction(fn=toIntervalMinute, minArgs=1, maxArgs=1),
    "toIntervalMonth": STLFunction(fn=toIntervalMonth, minArgs=1, maxArgs=1),
    "toMonth": STLFunction(fn=toMonth_fn, minArgs=1, maxArgs=1),
    "toStartOfDay": STLFunction(fn=toStartOfDay, minArgs=1, maxArgs=1),
    "toStartOfHour": STLFunction(fn=toStartOfHour, minArgs=1, maxArgs=1),
    "toStartOfMonth": STLFunction(fn=toStartOfMonth, minArgs=1, maxArgs=1),
    "toStartOfWeek": STLFunction(fn=toStartOfWeek, minArgs=1, maxArgs=1),
    "toYYYYMM": STLFunction(fn=toYYYYMM, minArgs=1, maxArgs=1),
    "toYear": STLFunction(fn=toYear, minArgs=1, maxArgs=1),
    "today": STLFunction(fn=today, minArgs=0, maxArgs=0),
    # only in python, async function in nodejs
    "sleep": STLFunction(fn=sleep, minArgs=1, maxArgs=1, is_blocking=True),
    "run": STLFunction(fn=run, minArgs=1, maxArgs=1, is_blocking=True),
    "multiSearchAnyCaseInsensitive": STLFunction(
        fn=multiSearchAnyCaseInsensitive,
        minArgs=2,
        maxArgs=2,
    ),
}

BLOCKING_FUNCTIONS: frozenset[str] = frozenset(name for name, spec in STL.items() if spec.is_blocking)

# Deprecated re-exports kept for one release so existing imports from
# `common.hogvm.python.stl` keep working. New code should import from the
# specific module (`stl.json`, `stl.string`, `stl.array`, `stl.date_arithmetic`,
# `stl.logic`, etc.); this block will be removed after the next release.
__all__ = [
    # Registry and core helpers defined in this module
    "BLOCKING_FUNCTIONS",
    "STL",
    "STLFunction",
    "empty",
    "generateUUIDv4",
    "ifNull",
    "length",
    "print",
    "randomFloat",
    "run",
    "sleep",
    "toFloat",
    "toInt",
    "toString",
    # Deprecated re-exports from stl.json
    "JSONExtractArrayRaw",
    "JSONExtractBool",
    "JSONExtractFloat",
    "JSONExtractGeneric",
    "JSONExtractInt",
    "JSONExtractString",
    "JSONHas",
    "JSONLength",
    "isValidJSON",
    "jsonParse",
    "jsonStringify",
    # Deprecated re-exports from stl.string
    "base64Decode",
    "base64Encode",
    "concat",
    "decodeURLComponent",
    "encodeURLComponent",
    "extractRegex",
    "match",
    "multiSearchAnyCaseInsensitive",
    "position",
    "positionCaseInsensitive",
    "splitByString",
    "startsWith",
    "substring",
    "trim",
    "trimLeft",
    "trimRight",
    "tryDecodeURLComponent",
    # Deprecated re-exports from stl.array
    "arrayPopBack",
    "arrayPopFront",
    "arrayPushBack",
    "arrayPushFront",
    "arrayReverse",
    "arrayReverseSort",
    "arraySort",
    "arrayStringConcat",
    "has",
    "indexOf",
    "keys",
    "range_fn",
    "values",
    # Deprecated re-exports from stl.date_arithmetic
    "addDays",
    "apply_interval_to_datetime",
    "date_add",
    "date_diff",
    "date_trunc",
    "extract",
    "toIntervalDay",
    "toIntervalHour",
    "toIntervalMinute",
    "toIntervalMonth",
    "toMonth_fn",
    "toStartOfDay",
    "toStartOfHour",
    "toStartOfMonth",
    "toStartOfWeek",
    "toYYYYMM",
    "toYear",
    "today",
    "trunc_to_unit",
    # Deprecated re-exports from stl.logic
    "and_fn",
    "assumeNotNull",
    "coalesce",
    "equals",
    "floor_fn",
    "greater",
    "greaterOrEquals",
    "if_fn",
    "in_fn",
    "less",
    "lessOrEquals",
    "max2",
    "min2",
    "minus",
    "multiIf",
    "notEquals",
    "not_fn",
    "or_fn",
    "plus",
    "round_fn",
    # Deprecated re-exports from existing submodules (stl.crypto, stl.date, stl.ip, stl.print)
    "formatDateTime",
    "fromUnixTimestamp",
    "fromUnixTimestampMilli",
    "isIPAddressInRange",
    "is_hog_date",
    "is_hog_datetime",
    "md5",
    "now",
    "print_hog_string_output",
    "sha1",
    "sha1HmacChain",
    "sha256",
    "sha256HmacChain",
    "toDate",
    "toDateTime",
    "toTimeZone",
    "toUnixTimestamp",
    "toUnixTimestampMilli",
]

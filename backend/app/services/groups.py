import re
from dataclasses import dataclass

# The final О (often typed as 0) belongs to the prefix, not to the institute number.
GROUP = re.compile(
    r"^\s*(?P<campus>[МMТT])\s*(?P<code>[1-9][0-9]?|И)[ОO0]"
    r"(?:\s*[-–—]\s*|\s+)(?P<course>[1-9])(?P<number>[0-9]{2})"
    r"\s*-?\s*(?P<program>[А-ЯЁA-Z]{1,6})(?:\s*-\s*(?P<year>[0-9]{2}))?\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GroupInfo:
    institute: str
    course: int
    number: str
    program: str
    year: str | None


def parse_group(value: str) -> GroupInfo | None:
    match = GROUP.fullmatch(value)
    if not match:
        return None
    code = match["code"].upper()
    if code == "И":
        if match["campus"].upper() not in ("М", "M"):
            return None
        code = "МИО"
    return GroupInfo(code, int(match["course"]), match["number"], match["program"], match["year"])


def promote(group: str, course: int) -> str | None:
    match = GROUP.fullmatch(group)
    if not match or int(match["course"]) != course or course >= 9:
        return None
    start = match.start("course")
    return group[:start] + str(course + 1) + group[start + 1 :]


def name_key(name: str) -> str:
    return " ".join(name.casefold().split())


def group_key(group: str) -> str:
    raw = "".join(group.upper().split())
    info = parse_group(group)
    if not info:
        return raw
    campus = raw[0].translate(str.maketrans("MT", "МТ"))
    return f"{campus}:{info.institute}:{info.course}{info.number}:{info.program.upper()}:{info.year or ''}"

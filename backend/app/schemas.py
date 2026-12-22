from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Status = Literal["active", "inactive", "graduated", "unknown"]
Identifier = Annotated[int, Field(gt=0, le=2**63 - 1)]
Result = Literal["passed", "failed"]
Course = Annotated[int, Field(ge=1, le=9)]
InstituteCode = Annotated[str, Field(min_length=1, max_length=32, pattern=r"^\S+$")]
Name = Annotated[str, Field(min_length=1, max_length=250, pattern=r"\S")]
Group = Annotated[str, Field(min_length=1, max_length=80, pattern=r"\S")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="after")
    def check_text(self):
        for value in self.__dict__.values():
            if isinstance(value, str) and any(ord(c) < 32 and c not in "\r\n\t" for c in value):
                raise ValueError("Недопустимый символ")
        return self


class Patch(Input):
    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set or any(
            getattr(self, k) is None
            for k in self.model_fields_set
            if k not in ("starts_on", "ends_on")
        ):
            raise ValueError("Укажите изменяемые поля")
        return self


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Error(BaseModel):
    detail: str


class NameInput(Input):
    full_name: Name


class Placement(Input):
    semester_id: Identifier
    group: Group
    course: Course | None = None
    institute: InstituteCode | None = None


class StudentCreate(Placement, NameInput):
    pass


class EnrollmentCreate(Placement):
    student_id: Identifier


class EnrollmentPatch(Patch):
    group: Group | None = None
    course: Course | None = None
    institute: InstituteCode | None = None
    archived: bool | None = None
    status: Status | None = None
    notes: str | None = Field(default=None, max_length=4000)
    needs_review: bool | None = None


class Row(Output):
    enrollment_id: int
    student_id: int
    semester_id: int
    full_name: str
    group: str
    course: int
    institute: str | None
    archived: bool
    status: Status
    needs_review: bool
    actual_visits: int
    earned_visits: int
    required_visits: int
    missing: int
    met: bool
    result: Result | None


class Record(Row):
    notes: str


class Card(Output):
    student_id: int
    full_name: str
    enrollments: list[Record]


class Filters(Input):
    semester_id: Identifier
    q: str | None = Field(None, max_length=250)
    institute: InstituteCode | None = None
    group: Group | None = None
    course: Course | None = None
    status: Status | None = None
    archived: bool | None = None
    met: bool | None = None
    result: Literal["passed", "failed", "unset"] | None = None
    needs_review: bool | None = None


class ResultInput(Input):
    result: Result | None

from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    name: str = Field(default="", max_length=120)

    @field_validator("password")
    @classmethod
    def _pw(cls, v):
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes.")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ProfileIn(BaseModel):
    name: str = Field(max_length=120)


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=72)


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    research_question: str = Field(min_length=3, max_length=3000)
    hypothesis: str = Field(min_length=3, max_length=3000)

    @field_validator("name", "research_question", "hypothesis")
    @classmethod
    def _strip(cls, v):
        v = v.strip()
        if len(v) < 1:
            raise ValueError("This field is required.")
        return v


class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    research_question: str | None = Field(default=None, min_length=3, max_length=3000)
    hypothesis: str | None = Field(default=None, min_length=3, max_length=3000)


class TypeIn(BaseModel):
    column: str
    type: Literal["numeric", "categorical", "date", "identifier"]


class ActionIn(BaseModel):
    action_type: str
    params: dict[str, Any] = {}


class DecisionIn(BaseModel):
    kind: Literal["range", "outlier", "logic", "unit"]
    decision: Literal["keep", "exclude", "edit", "rescale"]
    column: str | None = None
    row_ids: list[int] | Literal["all"] = "all"
    rule_id: str | None = None
    edits: list[dict[str, Any]] | None = None


class ConfigIn(BaseModel):
    valid_ranges: dict[str, dict[str, float | None]] | None = None
    units: dict[str, dict[str, Any]] | None = None
    logic_rules: list[dict[str, Any]] | None = None


class FormulaIn(BaseModel):
    formula: str


class DescriptiveIn(BaseModel):
    columns: list[str] | None = None


class DemographicIn(BaseModel):
    columns: list[str]
    group_var: str | None = None
    split: bool = False
    alpha: float = 0.05


class TestOptionsIn(BaseModel):
    dv: str
    iv: str


class TestIn(BaseModel):
    dv: str
    iv: str
    test: str | None = None
    alpha: float = Field(default=0.05, gt=0, lt=1)
    h0: str = Field(default="", max_length=2000)
    h1: str = Field(default="", max_length=2000)
    options: dict[str, Any] = {}


class ChartSuggestIn(BaseModel):
    x: str
    y: str | None = None


class ChartIn(BaseModel):
    chart_type: Literal["bar", "pie", "histogram", "box", "scatter", "line"]
    x: str
    y: str | None = None
    options: dict[str, Any] = {}


class ChartPatch(BaseModel):
    include_in_report: bool


class ReportIn(BaseModel):
    format: Literal["pdf", "docx"]
    sections: dict[str, bool] = {"demographic": True, "descriptive": True, "tests": True, "charts": True}
    test_ids: list[int] | None = None
    allow_stale: bool = False


class FinalizeIn(BaseModel):
    finalized: bool

from typing import Any, Literal

from pydantic import BaseModel, Field, field_serializer, model_validator


class Need(BaseModel):
    text: str = Field(min_length=2, max_length=800)
    quote: str = Field(min_length=2, max_length=1200)
    line: int = 0
    action: Literal["add", "modify", "remove", "idea"] = "add"
    target: str = ""
    acceptance: str = ""
    kind: Literal["functional", "non-functional", "business rule"] = "functional"
    edited: bool = False
    dependencies: list[str] = []


class Discovery(BaseModel):
    objectives: list[str] = []
    stakeholders: list[str] = []
    constraints: list[str] = []
    implicit: list[str] = []
    questions: list[str] = []
    conflicts: list[str] = []
    needs: list[Need]
    problems: list[str] = []
    rules: list[str] = []
    risks: list[str] = []
    assumptions: list[str] = []


class Requirement(Need):
    id: str
    meeting: int


class Lookup(BaseModel):
    question: str = Field(min_length=2, max_length=350)


class Citation(BaseModel):
    title: str
    url: str
    excerpt: str


class Evidence(BaseModel):
    status: str
    answer: str
    citations: list[Citation]
    confidence: float


class Assessment(BaseModel):
    approach: Literal["setting", "native", "integration", "configuration", "custom", "investigate"]
    reason: str


class Capability(Assessment):
    id: str
    sources: list[Citation] = []


class Task(BaseModel):
    id: str
    requirement: str
    description: str
    dependencies: list[str] = []
    low: float = Field(ge=0.25, le=5000, multiple_of=0.25)
    likely: float = Field(ge=0.25, le=5000, multiple_of=0.25)
    high: float = Field(ge=0.25, le=5000, multiple_of=0.25)
    complexity: Literal["low", "medium", "high"]
    risks: list[str]
    assumptions: list[str]

    @field_serializer("low", "likely", "high")
    def hours(self, value: float) -> int | float:
        return int(value) if value.is_integer() else value

    @model_validator(mode="after")
    def ordered(self) -> "Task":
        if not self.low <= self.likely <= self.high:
            raise ValueError("Unordered range")
        return self


class Estimate(BaseModel):
    tasks: list[Task]


class Review(BaseModel):
    issues: list[str]
    questions: list[str]
    revise: bool


class Proposal(BaseModel):
    summary: str = Field(min_length=3, max_length=8000)
    milestones: list[str]
    exclusions: list[str]
    assumptions: list[str]
    risks: list[str]


class Scope(BaseModel):
    discovery: Discovery
    requirements: list[Requirement]
    capabilities: list[Capability]
    tasks: list[Task]
    review: Review
    proposal: Proposal
    changes: dict[str, list[str]]
    totals: dict[str, float]
    rate: float
    cost: float
    delta_hours: float
    delta_cost: float
    additional: float
    previous: int | None
    trace: list[dict[str, Any]]

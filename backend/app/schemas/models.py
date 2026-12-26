"""Request and response models. They define the OpenAPI documentation at /docs."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class PredictRequest(BaseModel):
    """Either an account and a date (features are computed from the stored transactions)
    or a ready feature vector for a new account."""
    account_id: str | None = Field(None, examples=["C4638"])
    as_of: date | None = Field(None, description="Any date in the review week", examples=["2026-03-29"])
    features: dict[str, float] | None = Field(None, description="Feature name -> value (see GET /model/info)")
    store: bool = Field(True, description="Save the prediction in MongoDB")

    @model_validator(mode="after")
    def one_input(self):
        if not self.features and not (self.account_id and self.as_of):
            raise ValueError("give account_id and as_of, or features")
        return self


class Factor(BaseModel):
    feature: str
    label: str
    value: float
    contribution: float
    direction: Literal["up", "down"]


class Typology(BaseModel):
    label: str
    probabilities: dict[str, float]


class PredictResponse(BaseModel):
    prediction_id: str | None = None
    account_id: str | None = None
    week_ending: str | None = None
    window_start: str | None = None
    risk_probability: float
    risk_level: Literal["low", "medium", "high"]
    thresholds: dict[str, float]
    typology: Typology
    top_factors: list[Factor]
    summary: dict[str, float] = {}
    model_version: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=600,
                          examples=["How soon must a suspicious matter report be submitted?"])
    case_id: str | None = Field(None, description="Answer in the context of this case")
    doc: str | None = Field(None, description="Limit retrieval to one document (file name from GET /documents)")


class AgentRequest(BaseModel):
    account_ids: list[str] = Field(default_factory=list, examples=[["C4638"]])
    as_of: date | None = Field(None, examples=["2026-03-29"])
    instruction: str | None = Field(None, max_length=600, examples=["Focus on the new payees."])
    request: str | None = Field(None, max_length=600, description="A free-form request when no account is given",
                                examples=["What must the grounds for suspicion in an SMR cover?"])

    @model_validator(mode="after")
    def something_to_do(self):
        if not self.account_ids and not self.request:
            raise ValueError("give account_ids or a request")
        if self.account_ids and not self.as_of:
            raise ValueError("as_of is required with account_ids")
        return self


class DecisionRequest(BaseModel):
    option: Literal["escalate", "request_info", "close"]
    reason: str = Field(..., max_length=200)
    note: str | None = Field(None, max_length=2000)
    decided_by: str = "Analyst"


class FileQuestionRequest(BaseModel):
    question: str
    answer: dict

from pydantic import BaseModel, Field


class TrainRequest(BaseModel):
    dataset_id: int
    version_id: int | None = None
    task: str = Field(default="auto", pattern="^(auto|classification|regression|clustering|forecasting)$")
    target: str | None = None
    features: list[str] | None = None
    date_column: str | None = None
    horizon: int = Field(default=6, ge=1, le=365)
    freq: str | None = Field(default=None, pattern="^(D|W|MS)$")
    test_size: float = Field(default=0.2, ge=0.1, le=0.4)
    tune: bool = True
    max_clusters: int = Field(default=8, ge=2, le=15)


class PredictRequest(BaseModel):
    model_id: int
    records: list[dict] = []
    horizon: int | None = Field(default=None, ge=1, le=365)
    explain: bool = False


class ExplainInstanceRequest(BaseModel):
    record: dict
    method: str = Field(default="auto", pattern="^(auto|shap|occlusion)$")
    top_n: int = Field(default=8, ge=1, le=30)


class AnomalyRequest(BaseModel):
    dataset_id: int
    version_id: int | None = None
    methods: list[str] = ["isolation_forest", "robust_zscore", "lof"]
    contamination: float = Field(default=0.01, gt=0.0005, le=0.2)
    features: list[str] | None = None


class AnomalyFeedback(BaseModel):
    status: str = Field(pattern="^(open|confirmed|false_positive)$")


class ChatRequest(BaseModel):
    dataset_id: int
    question: str = Field(min_length=2, max_length=2000)
    conversation_id: int | None = None


class RecommendationStatus(BaseModel):
    status: str = Field(pattern="^(pending|accepted|rejected)$")


class ReportRequest(BaseModel):
    dataset_id: int
    format: str = Field(default="pdf", pattern="^(pdf|xlsx|csv)$")
    csv_section: str = Field(default="stats", pattern="^(stats|schema|anomalies|recommendations|data)$")


class DriftCheckRequest(BaseModel):
    model_id: int
    version_id: int | None = None
    source: str = Field(default="dataset", pattern="^(dataset|predictions)$")

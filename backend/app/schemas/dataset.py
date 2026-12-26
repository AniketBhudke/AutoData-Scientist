from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    workspace_id: int
    name: str
    filename: str
    table_name: str
    source_type: str
    description: str | None = None
    status: str
    row_count: int
    col_count: int
    created_at: datetime


class PreprocessOptions(BaseModel):
    drop_duplicates: bool = True
    missing_numeric: str = Field(default="median", pattern="^(median|mean|zero|drop|none)$")
    missing_categorical: str = Field(default="mode", pattern="^(mode|unknown|drop|none)$")
    outliers: str = Field(default="none", pattern="^(none|clip_iqr|winsorize|remove_iqr)$")
    drop_columns: list[str] = []
    drop_high_missing_threshold: float | None = Field(default=0.6, ge=0.05, le=1.0)
    exclude_columns_from_outliers: list[str] = []


class ApiImport(BaseModel):
    url: str
    name: str | None = None
    headers: dict[str, str] = {}
    json_path: str | None = Field(default=None, description="Dot path to the list of records, e.g. 'data.items'")


class DatabaseImport(BaseModel):
    connection_url: str
    table: str | None = None
    query: str | None = Field(default=None, description="Read-only SELECT statement")
    name: str | None = None


class DocumentIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=5, max_length=20000)

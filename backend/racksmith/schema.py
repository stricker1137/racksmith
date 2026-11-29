from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


MM_PER_INCH = 25.4
LUMBER_THICKNESS_IN = 1.5
DEFAULT_SHELF_DEPTH_IN = 24


def mm(inches: float) -> float:
    return round(inches * MM_PER_INCH, 6)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


Inches = Annotated[float, Field(gt=0, le=144)]
ToteInches = Annotated[float, Field(ge=1, le=60)]
Price = Annotated[float, Field(ge=0, le=10000)]


class Tote(StrictModel):
    width: ToteInches = 19.6
    depth: ToteInches = 28.5
    height: ToteInches = 15.2
    body_width: ToteInches = 17.85
    body_depth: ToteInches = 26.75
    lip_width: ToteInches = 19.35
    lip_depth: ToteInches = 28.25
    clearance: Annotated[float, Field(ge=0, le=3)] = 0.25
    lid_height: Annotated[float, Field(gt=0, le=4)] = 0.75

    @model_validator(mode="after")
    def fitting_dimensions(self):
        if not self.body_width <= self.lip_width <= self.width or not self.body_depth <= self.lip_depth <= self.depth:
            raise ValueError("Body dimensions must be no greater than the support span or overall dimensions.")
        if self.lid_height >= self.height:
            raise ValueError("The height above the bearing surface must be less than the tote height.")
        return self


class Shelves(StrictModel):
    bays: Annotated[int, Field(ge=1, le=6)] = 1
    levels: Annotated[int, Field(ge=1, le=10)] = 3
    width: Annotated[float, Field(ge=8, le=48)] = 24
    depth: Annotated[float, Field(ge=8, le=48)] = DEFAULT_SHELF_DEPTH_IN
    mixed_depth: ToteInches | None = None
    spacing: Annotated[float, Field(ge=5, le=36)] = 15
    side: Literal["left", "right"] = "right"


BENCH_HEIGHT_RANGE = (18, 96)
BENCH_DEPTH_RANGE = (12, 96)


class Bench(StrictModel):
    enabled: bool = False
    height: Annotated[float, Field(ge=BENCH_HEIGHT_RANGE[0], le=BENCH_HEIGHT_RANGE[1])] = 36
    depth: Annotated[float, Field(ge=BENCH_DEPTH_RANGE[0], le=BENCH_DEPTH_RANGE[1])] = 30
    overhang: Annotated[float, Field(ge=0, le=3)] = 0.75


class Prices(StrictModel):
    board_8: Price = 4.5
    board_10: Price = 6.5
    board_12: Price = 8.5
    plywood: Price = 52
    screw: Price = 0.12
    anchor: Price = 3
    tote: Price = 12


class Stock(StrictModel):
    lengths: list[Literal[8, 10, 12]] = Field(default_factory=lambda: [8, 10, 12], min_length=1, max_length=3)
    kerf: Annotated[float, Field(ge=0, le=0.5)] = 0.125
    grain_locked: bool = False
    objective: Literal["cost", "waste"] = "cost"
    owned_totes: Annotated[int, Field(ge=0, le=120)] = 0
    prices: Prices = Field(default_factory=Prices)


class Config(StrictModel):
    version: Literal[2] = 2
    storage: Literal["totes", "mixed", "shelves"] = "totes"
    preset: Annotated[str, Field(pattern=r"^[a-z0-9-]+$", max_length=24)] = "27"
    tote: Tote | None = None
    fit_verified: bool = False
    orientation: Literal["short", "long"] = "short"
    quantity: Annotated[int, Field(ge=1, le=120)] = 12
    width: Inches = 96
    height: Inches = 82
    depth: Inches = 36
    layout: Literal["auto", "manual", "compact", "low", "capacity"] = "auto"
    rows: Annotated[int, Field(ge=1, le=12)] = 4
    columns: Annotated[int, Field(ge=1, le=16)] = 3
    gap_override: Annotated[float, Field(gt=0, le=65)] | None = None
    shelves: Shelves = Field(default_factory=Shelves)
    bench: Bench = Field(default_factory=Bench)
    stock: Stock = Field(default_factory=Stock)

    @model_validator(mode="before")
    @classmethod
    def upgrade_saved_design(cls, payload):
        if not isinstance(payload, dict) or payload.get("version") != 1:
            return payload
        updated = {**payload, "version": 2}
        if isinstance(payload.get("bench"), dict):
            bench = Bench.model_validate(payload["bench"])
            if bench.enabled:
                coverage = max(0, LUMBER_THICKNESS_IN - bench.overhang)
                updated["bench"] = {**payload["bench"], "depth": min(BENCH_DEPTH_RANGE[1], bench.depth + coverage)}
        if payload.get("storage") == "mixed" and isinstance(payload.get("shelves"), dict):
            shelves = Shelves.model_validate(payload["shelves"])
            if "mixed_depth" not in payload["shelves"] and shelves.depth != DEFAULT_SHELF_DEPTH_IN:
                updated["shelves"] = {**payload["shelves"], "mixed_depth": shelves.depth}
        return updated

    @model_validator(mode="after")
    def custom_tote(self):
        if self.storage != "shelves" and self.preset == "custom" and self.tote is None:
            raise ValueError("Enter dimensions for the custom container.")
        return self


Vec3 = tuple[float, float, float]


class Part(StrictModel):
    id: str
    description: str
    material: Literal["lumber", "plywood", "tote", "lid"]
    dimensions: Vec3
    position: Vec3
    rotation: Vec3 = (0, 0, 0)
    assembly: str
    group: str
    quantity: Literal[1] = 1
    cut_length: float
    function: str
    cut_size: Vec3


class Manifest(StrictModel):
    units: Literal["mm"] = "mm"
    config: Config
    dimensions: Vec3
    parts: list[Part]
    rows: int
    columns: int
    capacity: int
    tote_count: int
    runner_gap: float | None
    bearing: float | None
    warnings: list[str]

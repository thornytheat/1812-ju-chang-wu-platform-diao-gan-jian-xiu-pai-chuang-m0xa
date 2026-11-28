from dataclasses import dataclass

from .contracts import flybar_Calibration

# 分区校准与全场校准共用的最低成熟样本门槛（与 calibration 模块的 LOW_SUPPORT 对齐）。
flybar_AREA_MIN_SUPPORT = 8
# 留出回测里每个分区至少要有这么多完工单，否则少量完工单无法支撑一次独立复核。
flybar_AREA_MIN_HOLDOUT = 8


@dataclass(frozen=True, slots=True)
class flybar_BandScore:
    """同一批留出样本在一种区间下的回测结果。

    完工单（target 已知且未截尾）计入完工覆盖率；未完工单只有已耗时，
    已耗时超过区间上界记一次漏报，不进入完工覆盖率的分母。
    """
    sample_key: str
    completed: int
    covered: int
    open_elapsed: int
    open_misses: int

    @property
    def coverage(self):
        return self.covered / self.completed if self.completed else None

    @property
    def open_miss_rate(self):
        return self.open_misses / self.open_elapsed if self.open_elapsed else 0.0

    def public(self):
        return {'sample_key': self.sample_key, 'completed': self.completed, 'covered': self.covered,
                'coverage': self.coverage, 'open_elapsed': self.open_elapsed,
                'open_misses': self.open_misses, 'open_miss_rate': self.open_miss_rate}


@dataclass(frozen=True, slots=True)
class flybar_AreaDecision:
    area: str
    adopted: str                 # 'AREA' 启用分区区间，'GLOBAL' 沿用全场区间
    gate: str                    # 判定依据：通过或具体否决门
    holdout_completed: int
    holdout_open: int
    global_score: flybar_BandScore
    area_score: flybar_BandScore | None
    area_calibration: flybar_Calibration | None

    def public(self):
        return {'area': self.area, 'adopted': self.adopted, 'gate': self.gate,
                'holdout_completed': self.holdout_completed, 'holdout_open': self.holdout_open,
                'global': self.global_score.public(),
                'area': None if self.area_score is None else self.area_score.public(),
                'area_calibration': None if self.area_calibration is None else self.area_calibration.public()}


@dataclass(frozen=True, slots=True)
class flybar_AreaBandPolicy:
    sample_key: str
    decisions: tuple[flybar_AreaDecision, ...]
    calibrations: dict[str, flybar_Calibration]
    areas: tuple[str, ...]

    def mapping_for(self, area):
        """待检单只能使用获准启用的区间：分区未启用时回落到全场校准。"""
        return self.calibrations[area]

    def public(self):
        return {'sample_key': self.sample_key,
                'areas': [decision.public() for decision in self.decisions]}

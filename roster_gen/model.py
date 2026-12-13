"""Configuration models and YAML loading."""
from dataclasses import dataclass, field
from calendar import monthrange
from pathlib import Path
from typing import Any
import yaml

class ConfigError(ValueError):
    """Invalid roster configuration."""

@dataclass
class Person:
    name: str
    role: str
    rest_days: int
    rest_blocks: list[int] | None = None
    pinned_rest: list[int] = field(default_factory=list)
    night_duty: bool | None = None

@dataclass
class Rules:
    night_roles: list[str] = field(default_factory=list)
    night_per_night: int = 1
    no_consecutive_nights: bool = True
    max_absent_per_night: dict[str, int] = field(default_factory=dict)
    all_on_duty_dates: list[int] = field(default_factory=list)
    leave_early_before_rest: bool = True

@dataclass
class Config:
    year: int
    month: int
    people: list[Person]
    rules: Rules
    marks: dict[str, str] = field(default_factory=lambda: {"on_duty":"在岗","night":"值班","day_only":"白班","rest":"休息"})

    @property
    def days(self) -> int: return monthrange(self.year, self.month)[1]
    def does_night_duty(self, p: Person) -> bool:
        return p.night_duty if p.night_duty is not None else p.role in self.rules.night_roles

def load_config(path: str | Path) -> Config:
    try:
        with open(path, encoding="utf-8") as f: raw = yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as e: raise ConfigError(f"无法读取配置文件：{e}") from e
    if not isinstance(raw, dict) or "month" not in raw or "people" not in raw or "rules" not in raw: raise ConfigError("配置必须包含 month、people、rules")
    try:
        y, m = map(int, str(raw["month"]).split("-"))
        if not 1 <= m <= 12: raise ValueError()
        days = monthrange(y,m)[1]
    except Exception as e: raise ConfigError("month 格式须为 YYYY-MM") from e
    if not raw["people"]: raise ConfigError("people 至少需要一人")
    people=[]
    try:
        for x in raw["people"]:
            p=Person(str(x["name"]),str(x["role"]),int(x["rest_days"]),list(map(int,x["rest_blocks"])) if x.get("rest_blocks") is not None else None,list(map(int,x.get("pinned_rest",[]))),x.get("night_duty"))
            if not 0 <= p.rest_days <= days: raise ConfigError(f"{p.name} 的 rest_days 超出范围")
            if p.rest_blocks is not None and (any(n<=0 for n in p.rest_blocks) or sum(p.rest_blocks)!=p.rest_days): raise ConfigError(f"{p.name} 的 rest_blocks 之和必须等于 rest_days，且各段为正数")
            if any(d<1 or d>days for d in p.pinned_rest): raise ConfigError(f"{p.name} 的 pinned_rest 超出当月天数")
            people.append(p)
    except ConfigError: raise
    except (KeyError,TypeError,ValueError) as e: raise ConfigError(f"人员配置字段错误：{e}") from e
    r=raw["rules"]
    try: rules=Rules(list(r.get("night_roles",[])),int(r.get("night_per_night",1)),bool(r.get("no_consecutive_nights",True)),{str(k):int(v) for k,v in r.get("max_absent_per_night",{}).items()},list(map(int,r.get("all_on_duty_dates",[]))),bool(r.get("leave_early_before_rest",True)))
    except (AttributeError,TypeError,ValueError) as e: raise ConfigError(f"rules 配置错误：{e}") from e
    if rules.night_per_night<0: raise ConfigError("night_per_night 不能为负数")
    if any(d<1 or d>days for d in rules.all_on_duty_dates): raise ConfigError("all_on_duty_dates 超出当月天数")
    marks={**Config(y,m,people,rules).marks,**(raw.get("marks") or {})}
    return Config(y,m,people,rules,marks)

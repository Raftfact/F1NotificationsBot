from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Session:
    key: int
    meeting_key: int
    meeting_name: str
    location: str
    country: str
    name: str
    starts_at: datetime
    ends_at: datetime

    @property
    def is_practice(self) -> bool:
        return self.name in {"Practice 1", "Practice 2", "Practice 3"}

    @property
    def has_results(self) -> bool:
        return self.name in {
            "Qualifying",
            "Sprint Qualifying",
            "Sprint Shootout",
            "Sprint",
            "Race",
        }


@dataclass(frozen=True)
class Result:
    position: int
    driver: str
    team: str
    detail: str


@dataclass(frozen=True)
class Standing:
    position: int
    name: str
    points: float

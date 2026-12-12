"""Settings from the environment. Every value has a default that works on a laptop."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fieldkit.config import Common, env_int, env_str


@dataclass(frozen=True)
class Settings:
    common: Common
    # One sweep a day; the mail goes out at the end of a sweep that found something to show.
    schedule: str
    # Most new listings judged in one sweep; the rest stay new for the next one.
    judge_cap: int
    # Most "same statue?" questions the model is asked in one sweep or one `twins` run.
    twin_cap: int
    # Names the pages answer to besides the public URL's, comma-separated. With neither set,
    # any Host is answered.
    allowed_hosts: str

    @property
    def img_dir(self) -> Path:
        return self.common.data_dir / "img"


def load() -> Settings:
    s = Settings(
        common=Common.load("OKIMONO"),
        schedule=env_str("OKIMONO_SCHEDULE", "0 7 * * *"),
        judge_cap=env_int("OKIMONO_JUDGE_CAP", 80),
        twin_cap=env_int("OKIMONO_TWIN_CAP", 40),
        allowed_hosts=env_str("OKIMONO_ALLOWED_HOSTS"),
    )
    s.img_dir.mkdir(parents=True, exist_ok=True)
    return s

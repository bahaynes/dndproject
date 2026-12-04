from pydantic import BaseModel, field_validator
import re
from typing import Optional, List
import datetime
from ..items.schemas import Item
from ..characters.base_schema import CharacterBase

# Schema for Character inside Mission response to avoid circular recursion
class CharacterInMission(CharacterBase):
    id: int
    owner_id: int
    class Config:
        from_attributes = True

# Mission Schemas
class MissionRewardBase(BaseModel):
    item_id: Optional[int] = None
    gold: Optional[int] = None
    xp: Optional[int] = 0
    is_hidden: bool = False
    hint: Optional[str] = None

class MissionRewardCreate(MissionRewardBase):
    pass

class MissionReward(MissionRewardBase):
    id: int
    item: Optional[Item] = None
    class Config:
        from_attributes = True

class MissionBase(BaseModel):
    name: str
    description: Optional[str] = None
    status: str = "Available"
    tier: Optional[str] = None
    region: Optional[str] = None
    last_run_date: Optional[datetime.datetime] = None
    cooldown_days: int = 7
    is_retired: bool = False
    is_discoverable: bool = True
    prerequisite_id: Optional[int] = None

FOUNDRY_MODULE_RE = re.compile(r"oneshot-[a-z0-9][a-z0-9-]{0,98}")


class MissionCreate(MissionBase):
    rewards: List[MissionRewardCreate] = []
    # The Foundry one-shot that runs this mission. Left out of an update, the link is kept; "" or null clears it.
    foundry_module: Optional[str] = None

    @field_validator("foundry_module")
    @classmethod
    def _module_id(cls, value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        if not FOUNDRY_MODULE_RE.fullmatch(value):
            raise ValueError("must look like 'oneshot-<slug>' (lowercase letters, digits, hyphens)")
        return value

class Mission(MissionBase):
    id: int
    campaign_id: int
    foundry_module: Optional[str] = None
    rewards: List[MissionReward] = []
    players: List[CharacterInMission] = []
    class Config:
        from_attributes = True

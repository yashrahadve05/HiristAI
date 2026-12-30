from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ClerkTimestamp = Annotated[int, Field(ge=0, le=9_223_372_036_854_775_807)]


class ClerkEmailVerification(BaseModel):
    status: str


class ClerkEmail(BaseModel):
    id: str
    email_address: str
    verification: ClerkEmailVerification | None = None


class ClerkUserData(BaseModel):
    id: Annotated[str, Field(pattern=r"^user_.+")]
    first_name: str | None = None
    last_name: str | None = None
    created_at: ClerkTimestamp | None = None
    updated_at: ClerkTimestamp | None = None
    deleted: bool | None = None
    primary_email_address_id: str | None = None
    email_addresses: list[ClerkEmail] = Field(default_factory=list)


class ClerkUserEvent(BaseModel):
    type: Literal["user.created", "user.updated", "user.deleted"]
    timestamp: ClerkTimestamp
    data: ClerkUserData


Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]


class ConsentChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["terms", "privacy", "ai"]
    version: Text
    granted: bool


Experience = Literal[
    "Fresher / first job",
    "Under 1 year",
    "1 to under 3 years",
    "3 to under 5 years",
    "5 or more years",
]
Arrangement = Literal["Remote", "Hybrid", "On-site"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_roles: list[Text] = Field(min_length=1, max_length=20)
    experience: Experience
    arrangements: list[Arrangement] = Field(min_length=1, max_length=3)
    remote_country: Text | None = None
    cities: list[Text] = Field(default_factory=list, max_length=20)
    open_to_relocation: bool = False

    @model_validator(mode="after")
    def validate_locations(self):
        if "Remote" in self.arrangements and not self.remote_country:
            raise ValueError("Choose a remote work country.")
        if any(a != "Remote" for a in self.arrangements) and not (
            self.cities or self.open_to_relocation
        ):
            raise ValueError("Enter preferred cities or choose open to relocation.")
        return self

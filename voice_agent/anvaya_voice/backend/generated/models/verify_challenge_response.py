from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.journey_state import JourneyState
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="VerifyChallengeResponse")



@_attrs_define
class VerifyChallengeResponse:
    """ 
        Attributes:
            verified (bool):
            patient_id (UUID):
            journey_id (UUID):
            journey_state (JourneyState):
            verification_token (str):
            expires_at (datetime.datetime):
            resumed_existing_journey (bool | Unset):
     """

    verified: bool
    patient_id: UUID
    journey_id: UUID
    journey_state: JourneyState
    verification_token: str
    expires_at: datetime.datetime
    resumed_existing_journey: bool | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        verified = self.verified

        patient_id = str(self.patient_id)

        journey_id = str(self.journey_id)

        journey_state = self.journey_state.value

        verification_token = self.verification_token

        expires_at = self.expires_at.isoformat()

        resumed_existing_journey = self.resumed_existing_journey


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "verified": verified,
            "patient_id": patient_id,
            "journey_id": journey_id,
            "journey_state": journey_state,
            "verification_token": verification_token,
            "expires_at": expires_at,
        })
        if resumed_existing_journey is not UNSET:
            field_dict["resumed_existing_journey"] = resumed_existing_journey

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        verified = d.pop("verified")

        patient_id = UUID(d.pop("patient_id"))




        journey_id = UUID(d.pop("journey_id"))




        journey_state = JourneyState(d.pop("journey_state"))




        verification_token = d.pop("verification_token")

        expires_at = datetime.datetime.fromisoformat(d.pop("expires_at"))




        resumed_existing_journey = d.pop("resumed_existing_journey", UNSET)

        verify_challenge_response = cls(
            verified=verified,
            patient_id=patient_id,
            journey_id=journey_id,
            journey_state=journey_state,
            verification_token=verification_token,
            expires_at=expires_at,
            resumed_existing_journey=resumed_existing_journey,
        )


        verify_challenge_response.additional_properties = d
        return verify_challenge_response

    @property
    def additional_keys(self) -> list[str]:
        return list(self.additional_properties.keys())

    def __getitem__(self, key: str) -> Any:
        return self.additional_properties[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.additional_properties[key] = value

    def __delitem__(self, key: str) -> None:
        del self.additional_properties[key]

    def __contains__(self, key: str) -> bool:
        return key in self.additional_properties

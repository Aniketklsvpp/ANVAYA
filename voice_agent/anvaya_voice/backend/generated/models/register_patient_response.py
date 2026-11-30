from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.journey_state import JourneyState
from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.patient_profile import PatientProfile





T = TypeVar("T", bound="RegisterPatientResponse")



@_attrs_define
class RegisterPatientResponse:
    """ 
        Attributes:
            patient (PatientProfile):
            journey_id (UUID):
            journey_state (JourneyState):
            verification_token (str):
     """

    patient: PatientProfile
    journey_id: UUID
    journey_state: JourneyState
    verification_token: str
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.patient_profile import PatientProfile # noqa: PLC0415
        patient = self.patient.to_dict()

        journey_id = str(self.journey_id)

        journey_state = self.journey_state.value

        verification_token = self.verification_token


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "patient": patient,
            "journey_id": journey_id,
            "journey_state": journey_state,
            "verification_token": verification_token,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.patient_profile import PatientProfile # noqa: PLC0415
        d = dict(src_dict)
        patient = PatientProfile.from_dict(d.pop("patient"))




        journey_id = UUID(d.pop("journey_id"))




        journey_state = JourneyState(d.pop("journey_state"))




        verification_token = d.pop("verification_token")

        register_patient_response = cls(
            patient=patient,
            journey_id=journey_id,
            journey_state=journey_state,
            verification_token=verification_token,
        )


        register_patient_response.additional_properties = d
        return register_patient_response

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

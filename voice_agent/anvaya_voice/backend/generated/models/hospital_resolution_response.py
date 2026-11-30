from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset
from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.branch_summary import BranchSummary





T = TypeVar("T", bound="HospitalResolutionResponse")



@_attrs_define
class HospitalResolutionResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            hospital_name (str):  Example: Anvaya Multispecialty Hospital.
            hospital_code (str):  Example: anvaya-blr.
            default_timezone (str):  Example: Asia/Kolkata.
            supported_languages (list[str]):  Example: ['en', 'hi', 'kn', 'ta'].
            branch (BranchSummary | Unset):
            emergency_number (str | Unset):  Example: 108.
     """

    hospital_id: UUID
    hospital_name: str
    hospital_code: str
    default_timezone: str
    supported_languages: list[str]
    branch: BranchSummary | Unset = UNSET
    emergency_number: str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.branch_summary import BranchSummary # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        hospital_name = self.hospital_name

        hospital_code = self.hospital_code

        default_timezone = self.default_timezone

        supported_languages = self.supported_languages



        branch: dict[str, Any] | Unset = UNSET
        if not isinstance(self.branch, Unset):
            branch = self.branch.to_dict()

        emergency_number = self.emergency_number


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "hospital_name": hospital_name,
            "hospital_code": hospital_code,
            "default_timezone": default_timezone,
            "supported_languages": supported_languages,
        })
        if branch is not UNSET:
            field_dict["branch"] = branch
        if emergency_number is not UNSET:
            field_dict["emergency_number"] = emergency_number

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.branch_summary import BranchSummary # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        hospital_name = d.pop("hospital_name")

        hospital_code = d.pop("hospital_code")

        default_timezone = d.pop("default_timezone")

        supported_languages = cast(list[str], d.pop("supported_languages"))


        _branch = d.pop("branch", UNSET)
        branch: BranchSummary | Unset
        if isinstance(_branch,  Unset):
            branch = UNSET
        else:
            branch = BranchSummary.from_dict(_branch)




        emergency_number = d.pop("emergency_number", UNSET)

        hospital_resolution_response = cls(
            hospital_id=hospital_id,
            hospital_name=hospital_name,
            hospital_code=hospital_code,
            default_timezone=default_timezone,
            supported_languages=supported_languages,
            branch=branch,
            emergency_number=emergency_number,
        )


        hospital_resolution_response.additional_properties = d
        return hospital_resolution_response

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

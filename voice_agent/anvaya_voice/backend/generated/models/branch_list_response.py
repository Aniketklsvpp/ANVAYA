from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.branch_summary import BranchSummary





T = TypeVar("T", bound="BranchListResponse")



@_attrs_define
class BranchListResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            branches (list[BranchSummary]):
     """

    hospital_id: UUID
    branches: list[BranchSummary]
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.branch_summary import BranchSummary # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        branches = []
        for branches_item_data in self.branches:
            branches_item = branches_item_data.to_dict()
            branches.append(branches_item)




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "branches": branches,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.branch_summary import BranchSummary # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        branches = []
        _branches = d.pop("branches")
        for branches_item_data in (_branches):
            branches_item = BranchSummary.from_dict(branches_item_data)



            branches.append(branches_item)


        branch_list_response = cls(
            hospital_id=hospital_id,
            branches=branches,
        )


        branch_list_response.additional_properties = d
        return branch_list_response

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

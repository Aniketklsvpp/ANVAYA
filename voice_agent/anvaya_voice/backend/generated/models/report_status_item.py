from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.report_status_item_category import ReportStatusItemCategory
from ..models.report_status_item_status import ReportStatusItemStatus
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="ReportStatusItem")



@_attrs_define
class ReportStatusItem:
    """ 
        Attributes:
            order_id (UUID):
            test_name (str):  Example: Lipid Profile.
            category (ReportStatusItemCategory):
            status (ReportStatusItemStatus):
            ordered_at (datetime.datetime):
            expected_ready_at (datetime.datetime | None | Unset):
            pickup_location (None | str | Unset):
     """

    order_id: UUID
    test_name: str
    category: ReportStatusItemCategory
    status: ReportStatusItemStatus
    ordered_at: datetime.datetime
    expected_ready_at: datetime.datetime | None | Unset = UNSET
    pickup_location: None | str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        order_id = str(self.order_id)

        test_name = self.test_name

        category = self.category.value

        status = self.status.value

        ordered_at = self.ordered_at.isoformat()

        expected_ready_at: None | str | Unset
        if isinstance(self.expected_ready_at, Unset):
            expected_ready_at = UNSET
        elif isinstance(self.expected_ready_at, datetime.datetime):
            expected_ready_at = self.expected_ready_at.isoformat()
        else:
            expected_ready_at = self.expected_ready_at

        pickup_location: None | str | Unset
        if isinstance(self.pickup_location, Unset):
            pickup_location = UNSET
        else:
            pickup_location = self.pickup_location


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "order_id": order_id,
            "test_name": test_name,
            "category": category,
            "status": status,
            "ordered_at": ordered_at,
        })
        if expected_ready_at is not UNSET:
            field_dict["expected_ready_at"] = expected_ready_at
        if pickup_location is not UNSET:
            field_dict["pickup_location"] = pickup_location

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        order_id = UUID(d.pop("order_id"))




        test_name = d.pop("test_name")

        category = ReportStatusItemCategory(d.pop("category"))




        status = ReportStatusItemStatus(d.pop("status"))




        ordered_at = datetime.datetime.fromisoformat(d.pop("ordered_at"))




        def _parse_expected_ready_at(data: object) -> datetime.datetime | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                expected_ready_at_type_0 = datetime.datetime.fromisoformat(data)



                return expected_ready_at_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(datetime.datetime | None | Unset, data)

        expected_ready_at = _parse_expected_ready_at(d.pop("expected_ready_at", UNSET))


        def _parse_pickup_location(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        pickup_location = _parse_pickup_location(d.pop("pickup_location", UNSET))


        report_status_item = cls(
            order_id=order_id,
            test_name=test_name,
            category=category,
            status=status,
            ordered_at=ordered_at,
            expected_ready_at=expected_ready_at,
            pickup_location=pickup_location,
        )


        report_status_item.additional_properties = d
        return report_status_item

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

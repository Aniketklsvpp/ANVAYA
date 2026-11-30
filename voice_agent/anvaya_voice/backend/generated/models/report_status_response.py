from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.report_status_item import ReportStatusItem





T = TypeVar("T", bound="ReportStatusResponse")



@_attrs_define
class ReportStatusResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            patient_id (UUID):
            disclaimer (str):  Example: Report readiness status only. Clinical interpretation must be provided by a
                physician..
            reports (list[ReportStatusItem]):
     """

    hospital_id: UUID
    patient_id: UUID
    disclaimer: str
    reports: list[ReportStatusItem]
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.report_status_item import ReportStatusItem # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        patient_id = str(self.patient_id)

        disclaimer = self.disclaimer

        reports = []
        for reports_item_data in self.reports:
            reports_item = reports_item_data.to_dict()
            reports.append(reports_item)




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "patient_id": patient_id,
            "disclaimer": disclaimer,
            "reports": reports,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.report_status_item import ReportStatusItem # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        patient_id = UUID(d.pop("patient_id"))




        disclaimer = d.pop("disclaimer")

        reports = []
        _reports = d.pop("reports")
        for reports_item_data in (_reports):
            reports_item = ReportStatusItem.from_dict(reports_item_data)



            reports.append(reports_item)


        report_status_response = cls(
            hospital_id=hospital_id,
            patient_id=patient_id,
            disclaimer=disclaimer,
            reports=reports,
        )


        report_status_response.additional_properties = d
        return report_status_response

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

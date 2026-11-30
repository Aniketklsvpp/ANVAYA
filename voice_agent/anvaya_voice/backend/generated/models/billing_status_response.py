from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.invoice_summary import InvoiceSummary





T = TypeVar("T", bound="BillingStatusResponse")



@_attrs_define
class BillingStatusResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            patient_id (UUID):
            total_outstanding (float):
            currency (str):
            invoices (list[InvoiceSummary]):
     """

    hospital_id: UUID
    patient_id: UUID
    total_outstanding: float
    currency: str
    invoices: list[InvoiceSummary]
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.invoice_summary import InvoiceSummary # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        patient_id = str(self.patient_id)

        total_outstanding = self.total_outstanding

        currency = self.currency

        invoices = []
        for invoices_item_data in self.invoices:
            invoices_item = invoices_item_data.to_dict()
            invoices.append(invoices_item)




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "patient_id": patient_id,
            "total_outstanding": total_outstanding,
            "currency": currency,
            "invoices": invoices,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.invoice_summary import InvoiceSummary # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        patient_id = UUID(d.pop("patient_id"))




        total_outstanding = d.pop("total_outstanding")

        currency = d.pop("currency")

        invoices = []
        _invoices = d.pop("invoices")
        for invoices_item_data in (_invoices):
            invoices_item = InvoiceSummary.from_dict(invoices_item_data)



            invoices.append(invoices_item)


        billing_status_response = cls(
            hospital_id=hospital_id,
            patient_id=patient_id,
            total_outstanding=total_outstanding,
            currency=currency,
            invoices=invoices,
        )


        billing_status_response.additional_properties = d
        return billing_status_response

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

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.invoice_summary_payment_status import InvoiceSummaryPaymentStatus
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="InvoiceSummary")



@_attrs_define
class InvoiceSummary:
    """ 
        Attributes:
            invoice_id (UUID):
            invoice_number (str):  Example: INV-2026-5501.
            total_amount (float):
            amount_due (float):
            currency (str):  Example: INR.
            payment_status (InvoiceSummaryPaymentStatus):
            issued_at (datetime.datetime):
            description (str | Unset):
            amount_paid (float | Unset):
     """

    invoice_id: UUID
    invoice_number: str
    total_amount: float
    amount_due: float
    currency: str
    payment_status: InvoiceSummaryPaymentStatus
    issued_at: datetime.datetime
    description: str | Unset = UNSET
    amount_paid: float | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        invoice_id = str(self.invoice_id)

        invoice_number = self.invoice_number

        total_amount = self.total_amount

        amount_due = self.amount_due

        currency = self.currency

        payment_status = self.payment_status.value

        issued_at = self.issued_at.isoformat()

        description = self.description

        amount_paid = self.amount_paid


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "invoice_id": invoice_id,
            "invoice_number": invoice_number,
            "total_amount": total_amount,
            "amount_due": amount_due,
            "currency": currency,
            "payment_status": payment_status,
            "issued_at": issued_at,
        })
        if description is not UNSET:
            field_dict["description"] = description
        if amount_paid is not UNSET:
            field_dict["amount_paid"] = amount_paid

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        invoice_id = UUID(d.pop("invoice_id"))




        invoice_number = d.pop("invoice_number")

        total_amount = d.pop("total_amount")

        amount_due = d.pop("amount_due")

        currency = d.pop("currency")

        payment_status = InvoiceSummaryPaymentStatus(d.pop("payment_status"))




        issued_at = datetime.datetime.fromisoformat(d.pop("issued_at"))




        description = d.pop("description", UNSET)

        amount_paid = d.pop("amount_paid", UNSET)

        invoice_summary = cls(
            invoice_id=invoice_id,
            invoice_number=invoice_number,
            total_amount=total_amount,
            amount_due=amount_due,
            currency=currency,
            payment_status=payment_status,
            issued_at=issued_at,
            description=description,
            amount_paid=amount_paid,
        )


        invoice_summary.additional_properties = d
        return invoice_summary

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

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.verification_method import VerificationMethod
from ..types import UNSET, Unset
from typing import cast






T = TypeVar("T", bound="PatientLookupResponse")



@_attrs_define
class PatientLookupResponse:
    """ 
        Attributes:
            match_found (bool):
            available_methods (list[VerificationMethod]):
            candidate_ref (None | str | Unset): Opaque short-lived reference ID for starting verification (never a
                patient_id or PHI)
            masked_contact_hint (None | str | Unset):  Example: +91******3210.
     """

    match_found: bool
    available_methods: list[VerificationMethod]
    candidate_ref: None | str | Unset = UNSET
    masked_contact_hint: None | str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        match_found = self.match_found

        available_methods = []
        for available_methods_item_data in self.available_methods:
            available_methods_item = available_methods_item_data.value
            available_methods.append(available_methods_item)



        candidate_ref: None | str | Unset
        if isinstance(self.candidate_ref, Unset):
            candidate_ref = UNSET
        else:
            candidate_ref = self.candidate_ref

        masked_contact_hint: None | str | Unset
        if isinstance(self.masked_contact_hint, Unset):
            masked_contact_hint = UNSET
        else:
            masked_contact_hint = self.masked_contact_hint


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "match_found": match_found,
            "available_methods": available_methods,
        })
        if candidate_ref is not UNSET:
            field_dict["candidate_ref"] = candidate_ref
        if masked_contact_hint is not UNSET:
            field_dict["masked_contact_hint"] = masked_contact_hint

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        match_found = d.pop("match_found")

        available_methods = []
        _available_methods = d.pop("available_methods")
        for available_methods_item_data in (_available_methods):
            available_methods_item = VerificationMethod(available_methods_item_data)



            available_methods.append(available_methods_item)


        def _parse_candidate_ref(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        candidate_ref = _parse_candidate_ref(d.pop("candidate_ref", UNSET))


        def _parse_masked_contact_hint(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        masked_contact_hint = _parse_masked_contact_hint(d.pop("masked_contact_hint", UNSET))


        patient_lookup_response = cls(
            match_found=match_found,
            available_methods=available_methods,
            candidate_ref=candidate_ref,
            masked_contact_hint=masked_contact_hint,
        )


        patient_lookup_response.additional_properties = d
        return patient_lookup_response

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

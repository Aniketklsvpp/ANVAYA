from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime

if TYPE_CHECKING:
  from ..models.dashboard_overview_response_journeys_by_state import DashboardOverviewResponseJourneysByState





T = TypeVar("T", bound="DashboardOverviewResponse")



@_attrs_define
class DashboardOverviewResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            active_calls_count (int):
            open_escalations_count (int):
            critical_escalations_count (int):
            journeys_by_state (DashboardOverviewResponseJourneysByState):
            appointments_booked_today (int):
            generated_at (datetime.datetime):
            branch_id (None | Unset | UUID):
     """

    hospital_id: UUID
    active_calls_count: int
    open_escalations_count: int
    critical_escalations_count: int
    journeys_by_state: DashboardOverviewResponseJourneysByState
    appointments_booked_today: int
    generated_at: datetime.datetime
    branch_id: None | Unset | UUID = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.dashboard_overview_response_journeys_by_state import DashboardOverviewResponseJourneysByState # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        active_calls_count = self.active_calls_count

        open_escalations_count = self.open_escalations_count

        critical_escalations_count = self.critical_escalations_count

        journeys_by_state = self.journeys_by_state.to_dict()

        appointments_booked_today = self.appointments_booked_today

        generated_at = self.generated_at.isoformat()

        branch_id: None | str | Unset
        if isinstance(self.branch_id, Unset):
            branch_id = UNSET
        elif isinstance(self.branch_id, UUID):
            branch_id = str(self.branch_id)
        else:
            branch_id = self.branch_id


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "active_calls_count": active_calls_count,
            "open_escalations_count": open_escalations_count,
            "critical_escalations_count": critical_escalations_count,
            "journeys_by_state": journeys_by_state,
            "appointments_booked_today": appointments_booked_today,
            "generated_at": generated_at,
        })
        if branch_id is not UNSET:
            field_dict["branch_id"] = branch_id

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.dashboard_overview_response_journeys_by_state import DashboardOverviewResponseJourneysByState # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        active_calls_count = d.pop("active_calls_count")

        open_escalations_count = d.pop("open_escalations_count")

        critical_escalations_count = d.pop("critical_escalations_count")

        journeys_by_state = DashboardOverviewResponseJourneysByState.from_dict(d.pop("journeys_by_state"))




        appointments_booked_today = d.pop("appointments_booked_today")

        generated_at = datetime.datetime.fromisoformat(d.pop("generated_at"))




        def _parse_branch_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                branch_id_type_0 = UUID(data)



                return branch_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        branch_id = _parse_branch_id(d.pop("branch_id", UNSET))


        dashboard_overview_response = cls(
            hospital_id=hospital_id,
            active_calls_count=active_calls_count,
            open_escalations_count=open_escalations_count,
            critical_escalations_count=critical_escalations_count,
            journeys_by_state=journeys_by_state,
            appointments_booked_today=appointments_booked_today,
            generated_at=generated_at,
            branch_id=branch_id,
        )


        dashboard_overview_response.additional_properties = d
        return dashboard_overview_response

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

from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.availability_response import AvailabilityResponse
from ...models.consultation_type import ConsultationType
from ...models.error_response import ErrorResponse
from ...types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime



def _get_kwargs(
    *,
    department_id: UUID | Unset = UNSET,
    doctor_id: UUID | Unset = UNSET,
    date_from: datetime.date,
    date_to: datetime.date,
    consultation_type: ConsultationType | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id

    headers["X-Branch-ID"] = x_branch_id



    

    params: dict[str, Any] = {}

    json_department_id: str | Unset = UNSET
    if not isinstance(department_id, Unset):
        json_department_id = str(department_id)
    params["department_id"] = json_department_id

    json_doctor_id: str | Unset = UNSET
    if not isinstance(doctor_id, Unset):
        json_doctor_id = str(doctor_id)
    params["doctor_id"] = json_doctor_id

    json_date_from = date_from.isoformat()
    params["date_from"] = json_date_from

    json_date_to = date_to.isoformat()
    params["date_to"] = json_date_to

    json_consultation_type: str | Unset = UNSET
    if not isinstance(consultation_type, Unset):
        json_consultation_type = consultation_type.value

    params["consultation_type"] = json_consultation_type


    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}


    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/appointments/availability",
        "params": params,
    }


    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> AvailabilityResponse | ErrorResponse | None:
    if response.status_code == 200:
        response_200 = AvailabilityResponse.from_dict(response.json())



        return response_200

    if response.status_code == 400:
        response_400 = ErrorResponse.from_dict(response.json())



        return response_400

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if response.status_code == 422:
        response_422 = ErrorResponse.from_dict(response.json())



        return response_422

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[AvailabilityResponse | ErrorResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    department_id: UUID | Unset = UNSET,
    doctor_id: UUID | Unset = UNSET,
    date_from: datetime.date,
    date_to: datetime.date,
    consultation_type: ConsultationType | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,

) -> Response[AvailabilityResponse | ErrorResponse]:
    """ Check real-time appointment slot availability

    Args:
        department_id (UUID | Unset):
        doctor_id (UUID | Unset):
        date_from (datetime.date):  Example: 2026-12-01.
        date_to (datetime.date):  Example: 2026-12-03.
        consultation_type (ConsultationType | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[AvailabilityResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        department_id=department_id,
doctor_id=doctor_id,
date_from=date_from,
date_to=date_to,
consultation_type=consultation_type,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    *,
    client: AuthenticatedClient | Client,
    department_id: UUID | Unset = UNSET,
    doctor_id: UUID | Unset = UNSET,
    date_from: datetime.date,
    date_to: datetime.date,
    consultation_type: ConsultationType | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,

) -> AvailabilityResponse | ErrorResponse | None:
    """ Check real-time appointment slot availability

    Args:
        department_id (UUID | Unset):
        doctor_id (UUID | Unset):
        date_from (datetime.date):  Example: 2026-12-01.
        date_to (datetime.date):  Example: 2026-12-03.
        consultation_type (ConsultationType | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        AvailabilityResponse | ErrorResponse
     """


    return sync_detailed(
        client=client,
department_id=department_id,
doctor_id=doctor_id,
date_from=date_from,
date_to=date_to,
consultation_type=consultation_type,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    department_id: UUID | Unset = UNSET,
    doctor_id: UUID | Unset = UNSET,
    date_from: datetime.date,
    date_to: datetime.date,
    consultation_type: ConsultationType | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,

) -> Response[AvailabilityResponse | ErrorResponse]:
    """ Check real-time appointment slot availability

    Args:
        department_id (UUID | Unset):
        doctor_id (UUID | Unset):
        date_from (datetime.date):  Example: 2026-12-01.
        date_to (datetime.date):  Example: 2026-12-03.
        consultation_type (ConsultationType | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[AvailabilityResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        department_id=department_id,
doctor_id=doctor_id,
date_from=date_from,
date_to=date_to,
consultation_type=consultation_type,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    department_id: UUID | Unset = UNSET,
    doctor_id: UUID | Unset = UNSET,
    date_from: datetime.date,
    date_to: datetime.date,
    consultation_type: ConsultationType | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,

) -> AvailabilityResponse | ErrorResponse | None:
    """ Check real-time appointment slot availability

    Args:
        department_id (UUID | Unset):
        doctor_id (UUID | Unset):
        date_from (datetime.date):  Example: 2026-12-01.
        date_to (datetime.date):  Example: 2026-12-03.
        consultation_type (ConsultationType | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        AvailabilityResponse | ErrorResponse
     """


    return (await asyncio_detailed(
        client=client,
department_id=department_id,
doctor_id=doctor_id,
date_from=date_from,
date_to=date_to,
consultation_type=consultation_type,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    )).parsed

from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.appointment_list_response import AppointmentListResponse
from ...models.error_response import ErrorResponse
from ...models.list_patient_appointments_status import ListPatientAppointmentsStatus
from ...types import UNSET, Unset
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    patient_id: UUID,
    status: ListPatientAppointmentsStatus | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    x_verification_token: str,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id

    if not isinstance(x_branch_id, Unset):
        headers["X-Branch-ID"] = x_branch_id

    headers["X-Verification-Token"] = x_verification_token



    

    params: dict[str, Any] = {}

    json_patient_id = str(patient_id)
    params["patient_id"] = json_patient_id

    json_status: str | Unset = UNSET
    if not isinstance(status, Unset):
        json_status = status.value

    params["status"] = json_status


    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}


    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/appointments",
        "params": params,
    }


    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> AppointmentListResponse | ErrorResponse | None:
    if response.status_code == 200:
        response_200 = AppointmentListResponse.from_dict(response.json())



        return response_200

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if response.status_code == 403:
        response_403 = ErrorResponse.from_dict(response.json())



        return response_403

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[AppointmentListResponse | ErrorResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    patient_id: UUID,
    status: ListPatientAppointmentsStatus | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    x_verification_token: str,

) -> Response[AppointmentListResponse | ErrorResponse]:
    """ List appointments for a verified patient

     Returns existing appointments (including `preparation_required` and
    `preparation_instructions`) for a verified patient so returning callers can
    check, prepare for, reschedule, or cancel bookings. Requires `X-Verification-Token`.

    Args:
        patient_id (UUID):
        status (ListPatientAppointmentsStatus | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):
        x_verification_token (str):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[AppointmentListResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        patient_id=patient_id,
status=status,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    *,
    client: AuthenticatedClient | Client,
    patient_id: UUID,
    status: ListPatientAppointmentsStatus | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    x_verification_token: str,

) -> AppointmentListResponse | ErrorResponse | None:
    """ List appointments for a verified patient

     Returns existing appointments (including `preparation_required` and
    `preparation_instructions`) for a verified patient so returning callers can
    check, prepare for, reschedule, or cancel bookings. Requires `X-Verification-Token`.

    Args:
        patient_id (UUID):
        status (ListPatientAppointmentsStatus | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):
        x_verification_token (str):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        AppointmentListResponse | ErrorResponse
     """


    return sync_detailed(
        client=client,
patient_id=patient_id,
status=status,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    patient_id: UUID,
    status: ListPatientAppointmentsStatus | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    x_verification_token: str,

) -> Response[AppointmentListResponse | ErrorResponse]:
    """ List appointments for a verified patient

     Returns existing appointments (including `preparation_required` and
    `preparation_instructions`) for a verified patient so returning callers can
    check, prepare for, reschedule, or cancel bookings. Requires `X-Verification-Token`.

    Args:
        patient_id (UUID):
        status (ListPatientAppointmentsStatus | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):
        x_verification_token (str):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[AppointmentListResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        patient_id=patient_id,
status=status,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    patient_id: UUID,
    status: ListPatientAppointmentsStatus | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    x_verification_token: str,

) -> AppointmentListResponse | ErrorResponse | None:
    """ List appointments for a verified patient

     Returns existing appointments (including `preparation_required` and
    `preparation_instructions`) for a verified patient so returning callers can
    check, prepare for, reschedule, or cancel bookings. Requires `X-Verification-Token`.

    Args:
        patient_id (UUID):
        status (ListPatientAppointmentsStatus | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):
        x_verification_token (str):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        AppointmentListResponse | ErrorResponse
     """


    return (await asyncio_detailed(
        client=client,
patient_id=patient_id,
status=status,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,

    )).parsed

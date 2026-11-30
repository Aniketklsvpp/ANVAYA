from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.error_response import ErrorResponse
from ...models.queue_status_response import QueueStatusResponse
from ...types import UNSET, Unset
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    department_id: UUID | Unset = UNSET,
    doctor_id: UUID | Unset = UNSET,
    patient_id: UUID | Unset = UNSET,
    appointment_id: UUID | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id

    headers["X-Branch-ID"] = x_branch_id

    if not isinstance(x_verification_token, Unset):
        headers["X-Verification-Token"] = x_verification_token



    

    params: dict[str, Any] = {}

    json_department_id: str | Unset = UNSET
    if not isinstance(department_id, Unset):
        json_department_id = str(department_id)
    params["department_id"] = json_department_id

    json_doctor_id: str | Unset = UNSET
    if not isinstance(doctor_id, Unset):
        json_doctor_id = str(doctor_id)
    params["doctor_id"] = json_doctor_id

    json_patient_id: str | Unset = UNSET
    if not isinstance(patient_id, Unset):
        json_patient_id = str(patient_id)
    params["patient_id"] = json_patient_id

    json_appointment_id: str | Unset = UNSET
    if not isinstance(appointment_id, Unset):
        json_appointment_id = str(appointment_id)
    params["appointment_id"] = json_appointment_id


    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}


    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/operations/queues",
        "params": params,
    }


    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> ErrorResponse | QueueStatusResponse | None:
    if response.status_code == 200:
        response_200 = QueueStatusResponse.from_dict(response.json())



        return response_200

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if response.status_code == 403:
        response_403 = ErrorResponse.from_dict(response.json())



        return response_403

    if response.status_code == 503:
        response_503 = ErrorResponse.from_dict(response.json())



        return response_503

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[ErrorResponse | QueueStatusResponse]:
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
    patient_id: UUID | Unset = UNSET,
    appointment_id: UUID | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> Response[ErrorResponse | QueueStatusResponse]:
    """ Query live OPD queue status

     Returns department or doctor queue wait estimates. If `patient_id` or `appointment_id`
    is supplied to retrieve a patient's personal queue token, `X-Verification-Token` is required.

    Args:
        department_id (UUID | Unset):
        doctor_id (UUID | Unset):
        patient_id (UUID | Unset):
        appointment_id (UUID | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):
        x_verification_token (str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | QueueStatusResponse]
     """


    kwargs = _get_kwargs(
        department_id=department_id,
doctor_id=doctor_id,
patient_id=patient_id,
appointment_id=appointment_id,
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
    department_id: UUID | Unset = UNSET,
    doctor_id: UUID | Unset = UNSET,
    patient_id: UUID | Unset = UNSET,
    appointment_id: UUID | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> ErrorResponse | QueueStatusResponse | None:
    """ Query live OPD queue status

     Returns department or doctor queue wait estimates. If `patient_id` or `appointment_id`
    is supplied to retrieve a patient's personal queue token, `X-Verification-Token` is required.

    Args:
        department_id (UUID | Unset):
        doctor_id (UUID | Unset):
        patient_id (UUID | Unset):
        appointment_id (UUID | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):
        x_verification_token (str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | QueueStatusResponse
     """


    return sync_detailed(
        client=client,
department_id=department_id,
doctor_id=doctor_id,
patient_id=patient_id,
appointment_id=appointment_id,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    department_id: UUID | Unset = UNSET,
    doctor_id: UUID | Unset = UNSET,
    patient_id: UUID | Unset = UNSET,
    appointment_id: UUID | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> Response[ErrorResponse | QueueStatusResponse]:
    """ Query live OPD queue status

     Returns department or doctor queue wait estimates. If `patient_id` or `appointment_id`
    is supplied to retrieve a patient's personal queue token, `X-Verification-Token` is required.

    Args:
        department_id (UUID | Unset):
        doctor_id (UUID | Unset):
        patient_id (UUID | Unset):
        appointment_id (UUID | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):
        x_verification_token (str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | QueueStatusResponse]
     """


    kwargs = _get_kwargs(
        department_id=department_id,
doctor_id=doctor_id,
patient_id=patient_id,
appointment_id=appointment_id,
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
    department_id: UUID | Unset = UNSET,
    doctor_id: UUID | Unset = UNSET,
    patient_id: UUID | Unset = UNSET,
    appointment_id: UUID | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> ErrorResponse | QueueStatusResponse | None:
    """ Query live OPD queue status

     Returns department or doctor queue wait estimates. If `patient_id` or `appointment_id`
    is supplied to retrieve a patient's personal queue token, `X-Verification-Token` is required.

    Args:
        department_id (UUID | Unset):
        doctor_id (UUID | Unset):
        patient_id (UUID | Unset):
        appointment_id (UUID | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):
        x_verification_token (str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | QueueStatusResponse
     """


    return (await asyncio_detailed(
        client=client,
department_id=department_id,
doctor_id=doctor_id,
patient_id=patient_id,
appointment_id=appointment_id,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,

    )).parsed

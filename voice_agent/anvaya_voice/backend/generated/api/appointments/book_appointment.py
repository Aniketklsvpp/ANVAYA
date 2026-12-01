from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.appointment_response import AppointmentResponse
from ...models.book_appointment_request import BookAppointmentRequest
from ...models.error_response import ErrorResponse
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    body: BookAppointmentRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str,
    idempotency_key: str,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id

    headers["X-Branch-ID"] = x_branch_id

    headers["X-Verification-Token"] = x_verification_token

    headers["Idempotency-Key"] = idempotency_key



    

    

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/appointments",
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> AppointmentResponse | ErrorResponse | None:
    if response.status_code == 201:
        response_201 = AppointmentResponse.from_dict(response.json())



        return response_201

    if response.status_code == 400:
        response_400 = ErrorResponse.from_dict(response.json())



        return response_400

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if response.status_code == 403:
        response_403 = ErrorResponse.from_dict(response.json())



        return response_403

    if response.status_code == 404:
        response_404 = ErrorResponse.from_dict(response.json())



        return response_404

    if response.status_code == 409:
        response_409 = ErrorResponse.from_dict(response.json())



        return response_409

    if response.status_code == 422:
        response_422 = ErrorResponse.from_dict(response.json())



        return response_422

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[AppointmentResponse | ErrorResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: BookAppointmentRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str,
    idempotency_key: str,

) -> Response[AppointmentResponse | ErrorResponse]:
    """ Book an appointment (idempotent, verified, explicitly confirmed)

     Books a slot for a verified patient. Enforces:
    - Verified session (`X-Verification-Token`)
    - `explicit_confirmation: true`
    - Atomic DB lock & slot revalidation before commit
    - Idempotency via `Idempotency-Key`
    - Transitions linked journey to `APPOINTMENT_CONFIRMED`

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):
        x_verification_token (str):
        idempotency_key (str):  Example: idem-9f8c7b6a-1122-4455-8899-aabbccddeeff.
        body (BookAppointmentRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[AppointmentResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        body=body,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,
idempotency_key=idempotency_key,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    *,
    client: AuthenticatedClient | Client,
    body: BookAppointmentRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str,
    idempotency_key: str,

) -> AppointmentResponse | ErrorResponse | None:
    """ Book an appointment (idempotent, verified, explicitly confirmed)

     Books a slot for a verified patient. Enforces:
    - Verified session (`X-Verification-Token`)
    - `explicit_confirmation: true`
    - Atomic DB lock & slot revalidation before commit
    - Idempotency via `Idempotency-Key`
    - Transitions linked journey to `APPOINTMENT_CONFIRMED`

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):
        x_verification_token (str):
        idempotency_key (str):  Example: idem-9f8c7b6a-1122-4455-8899-aabbccddeeff.
        body (BookAppointmentRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        AppointmentResponse | ErrorResponse
     """


    return sync_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,
idempotency_key=idempotency_key,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: BookAppointmentRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str,
    idempotency_key: str,

) -> Response[AppointmentResponse | ErrorResponse]:
    """ Book an appointment (idempotent, verified, explicitly confirmed)

     Books a slot for a verified patient. Enforces:
    - Verified session (`X-Verification-Token`)
    - `explicit_confirmation: true`
    - Atomic DB lock & slot revalidation before commit
    - Idempotency via `Idempotency-Key`
    - Transitions linked journey to `APPOINTMENT_CONFIRMED`

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):
        x_verification_token (str):
        idempotency_key (str):  Example: idem-9f8c7b6a-1122-4455-8899-aabbccddeeff.
        body (BookAppointmentRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[AppointmentResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        body=body,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,
idempotency_key=idempotency_key,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    body: BookAppointmentRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID,
    x_verification_token: str,
    idempotency_key: str,

) -> AppointmentResponse | ErrorResponse | None:
    """ Book an appointment (idempotent, verified, explicitly confirmed)

     Books a slot for a verified patient. Enforces:
    - Verified session (`X-Verification-Token`)
    - `explicit_confirmation: true`
    - Atomic DB lock & slot revalidation before commit
    - Idempotency via `Idempotency-Key`
    - Transitions linked journey to `APPOINTMENT_CONFIRMED`

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID):
        x_verification_token (str):
        idempotency_key (str):  Example: idem-9f8c7b6a-1122-4455-8899-aabbccddeeff.
        body (BookAppointmentRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        AppointmentResponse | ErrorResponse
     """


    return (await asyncio_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
x_verification_token=x_verification_token,
idempotency_key=idempotency_key,

    )).parsed

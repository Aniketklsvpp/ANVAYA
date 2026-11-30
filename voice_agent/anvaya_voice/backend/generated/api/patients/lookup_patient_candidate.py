from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.error_response import ErrorResponse
from ...models.patient_lookup_request import PatientLookupRequest
from ...models.patient_lookup_response import PatientLookupResponse
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    body: PatientLookupRequest,
    x_hospital_id: UUID,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id



    

    

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/patients/lookup",
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> ErrorResponse | PatientLookupResponse | None:
    if response.status_code == 200:
        response_200 = PatientLookupResponse.from_dict(response.json())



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


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[ErrorResponse | PatientLookupResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: PatientLookupRequest,
    x_hospital_id: UUID,

) -> Response[ErrorResponse | PatientLookupResponse]:
    """ Look up a patient candidate without exposing PHI

     Checks whether a patient exists within the tenant hospital using phone, MRN, or email.
    Returns ONLY masked verification challenge metadata (zero PHI: no name, DOB, address,
    or medical/appointment details).

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (PatientLookupRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | PatientLookupResponse]
     """


    kwargs = _get_kwargs(
        body=body,
x_hospital_id=x_hospital_id,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    *,
    client: AuthenticatedClient | Client,
    body: PatientLookupRequest,
    x_hospital_id: UUID,

) -> ErrorResponse | PatientLookupResponse | None:
    """ Look up a patient candidate without exposing PHI

     Checks whether a patient exists within the tenant hospital using phone, MRN, or email.
    Returns ONLY masked verification challenge metadata (zero PHI: no name, DOB, address,
    or medical/appointment details).

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (PatientLookupRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | PatientLookupResponse
     """


    return sync_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: PatientLookupRequest,
    x_hospital_id: UUID,

) -> Response[ErrorResponse | PatientLookupResponse]:
    """ Look up a patient candidate without exposing PHI

     Checks whether a patient exists within the tenant hospital using phone, MRN, or email.
    Returns ONLY masked verification challenge metadata (zero PHI: no name, DOB, address,
    or medical/appointment details).

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (PatientLookupRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | PatientLookupResponse]
     """


    kwargs = _get_kwargs(
        body=body,
x_hospital_id=x_hospital_id,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    body: PatientLookupRequest,
    x_hospital_id: UUID,

) -> ErrorResponse | PatientLookupResponse | None:
    """ Look up a patient candidate without exposing PHI

     Checks whether a patient exists within the tenant hospital using phone, MRN, or email.
    Returns ONLY masked verification challenge metadata (zero PHI: no name, DOB, address,
    or medical/appointment details).

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (PatientLookupRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | PatientLookupResponse
     """


    return (await asyncio_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,

    )).parsed

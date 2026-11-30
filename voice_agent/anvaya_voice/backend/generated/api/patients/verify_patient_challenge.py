from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.error_response import ErrorResponse
from ...models.verify_challenge_request import VerifyChallengeRequest
from ...models.verify_challenge_response import VerifyChallengeResponse
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    body: VerifyChallengeRequest,
    x_hospital_id: UUID,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id



    

    

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/patients/verification/verify",
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> ErrorResponse | VerifyChallengeResponse | None:
    if response.status_code == 200:
        response_200 = VerifyChallengeResponse.from_dict(response.json())



        return response_200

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

    if response.status_code == 429:
        response_429 = ErrorResponse.from_dict(response.json())



        return response_429

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[ErrorResponse | VerifyChallengeResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: VerifyChallengeRequest,
    x_hospital_id: UUID,

) -> Response[ErrorResponse | VerifyChallengeResponse]:
    """ Verify patient challenge and issue verification token

     Validates the OTP or knowledge factors. On success, binds `patient_id` as verified
    for the active `call_id`, transitions journey to `VERIFIED` (or resumes an existing
    open journey for that patient), and issues a short-lived `verification_token`.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (VerifyChallengeRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | VerifyChallengeResponse]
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
    body: VerifyChallengeRequest,
    x_hospital_id: UUID,

) -> ErrorResponse | VerifyChallengeResponse | None:
    """ Verify patient challenge and issue verification token

     Validates the OTP or knowledge factors. On success, binds `patient_id` as verified
    for the active `call_id`, transitions journey to `VERIFIED` (or resumes an existing
    open journey for that patient), and issues a short-lived `verification_token`.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (VerifyChallengeRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | VerifyChallengeResponse
     """


    return sync_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: VerifyChallengeRequest,
    x_hospital_id: UUID,

) -> Response[ErrorResponse | VerifyChallengeResponse]:
    """ Verify patient challenge and issue verification token

     Validates the OTP or knowledge factors. On success, binds `patient_id` as verified
    for the active `call_id`, transitions journey to `VERIFIED` (or resumes an existing
    open journey for that patient), and issues a short-lived `verification_token`.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (VerifyChallengeRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | VerifyChallengeResponse]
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
    body: VerifyChallengeRequest,
    x_hospital_id: UUID,

) -> ErrorResponse | VerifyChallengeResponse | None:
    """ Verify patient challenge and issue verification token

     Validates the OTP or knowledge factors. On success, binds `patient_id` as verified
    for the active `call_id`, transitions journey to `VERIFIED` (or resumes an existing
    open journey for that patient), and issues a short-lived `verification_token`.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (VerifyChallengeRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | VerifyChallengeResponse
     """


    return (await asyncio_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,

    )).parsed

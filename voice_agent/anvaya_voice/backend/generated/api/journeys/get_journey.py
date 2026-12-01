from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.error_response import ErrorResponse
from ...models.journey_response import JourneyResponse
from ...types import UNSET, Unset
from typing import cast
from uuid import UUID



def _get_kwargs(
    journey_id: UUID,
    *,
    x_hospital_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id

    if not isinstance(x_verification_token, Unset):
        headers["X-Verification-Token"] = x_verification_token



    

    

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/journeys/{journey_id}".format(journey_id=quote(str(journey_id), safe=""),),
    }


    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> ErrorResponse | JourneyResponse | None:
    if response.status_code == 200:
        response_200 = JourneyResponse.from_dict(response.json())



        return response_200

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if response.status_code == 404:
        response_404 = ErrorResponse.from_dict(response.json())



        return response_404

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[ErrorResponse | JourneyResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    journey_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    x_hospital_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> Response[ErrorResponse | JourneyResponse]:
    """ Get current patient-journey state and allowed transitions

     Returns persisted journey state, active call reference, and `allowed_next_states`.
    Patient-identifying checkpoint fields are redacted unless the caller session is verified.

    Args:
        journey_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_verification_token (str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | JourneyResponse]
     """


    kwargs = _get_kwargs(
        journey_id=journey_id,
x_hospital_id=x_hospital_id,
x_verification_token=x_verification_token,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    journey_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    x_hospital_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> ErrorResponse | JourneyResponse | None:
    """ Get current patient-journey state and allowed transitions

     Returns persisted journey state, active call reference, and `allowed_next_states`.
    Patient-identifying checkpoint fields are redacted unless the caller session is verified.

    Args:
        journey_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_verification_token (str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | JourneyResponse
     """


    return sync_detailed(
        journey_id=journey_id,
client=client,
x_hospital_id=x_hospital_id,
x_verification_token=x_verification_token,

    ).parsed

async def asyncio_detailed(
    journey_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    x_hospital_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> Response[ErrorResponse | JourneyResponse]:
    """ Get current patient-journey state and allowed transitions

     Returns persisted journey state, active call reference, and `allowed_next_states`.
    Patient-identifying checkpoint fields are redacted unless the caller session is verified.

    Args:
        journey_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_verification_token (str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | JourneyResponse]
     """


    kwargs = _get_kwargs(
        journey_id=journey_id,
x_hospital_id=x_hospital_id,
x_verification_token=x_verification_token,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    journey_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    x_hospital_id: UUID,
    x_verification_token: str | Unset = UNSET,

) -> ErrorResponse | JourneyResponse | None:
    """ Get current patient-journey state and allowed transitions

     Returns persisted journey state, active call reference, and `allowed_next_states`.
    Patient-identifying checkpoint fields are redacted unless the caller session is verified.

    Args:
        journey_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_verification_token (str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | JourneyResponse
     """


    return (await asyncio_detailed(
        journey_id=journey_id,
client=client,
x_hospital_id=x_hospital_id,
x_verification_token=x_verification_token,

    )).parsed

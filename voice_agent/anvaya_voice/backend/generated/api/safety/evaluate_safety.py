from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.error_response import ErrorResponse
from ...models.safety_evaluate_request import SafetyEvaluateRequest
from ...models.safety_evaluate_response import SafetyEvaluateResponse
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    body: SafetyEvaluateRequest,
    x_hospital_id: UUID,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id



    

    

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/safety/evaluate",
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> ErrorResponse | SafetyEvaluateResponse | None:
    if response.status_code == 200:
        response_200 = SafetyEvaluateResponse.from_dict(response.json())



        return response_200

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


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[ErrorResponse | SafetyEvaluateResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: SafetyEvaluateRequest,
    x_hospital_id: UUID,

) -> Response[ErrorResponse | SafetyEvaluateResponse]:
    """ Evaluate caller text and signals using deterministic safety rules

     Evaluates red-flag symptoms, emergency phrases, distress cues, and administrative risks
    independently of Gemini/LLMs. Logs an audit record whenever `risk_level` is `HIGH` or `CRITICAL`.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (SafetyEvaluateRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | SafetyEvaluateResponse]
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
    body: SafetyEvaluateRequest,
    x_hospital_id: UUID,

) -> ErrorResponse | SafetyEvaluateResponse | None:
    """ Evaluate caller text and signals using deterministic safety rules

     Evaluates red-flag symptoms, emergency phrases, distress cues, and administrative risks
    independently of Gemini/LLMs. Logs an audit record whenever `risk_level` is `HIGH` or `CRITICAL`.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (SafetyEvaluateRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | SafetyEvaluateResponse
     """


    return sync_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: SafetyEvaluateRequest,
    x_hospital_id: UUID,

) -> Response[ErrorResponse | SafetyEvaluateResponse]:
    """ Evaluate caller text and signals using deterministic safety rules

     Evaluates red-flag symptoms, emergency phrases, distress cues, and administrative risks
    independently of Gemini/LLMs. Logs an audit record whenever `risk_level` is `HIGH` or `CRITICAL`.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (SafetyEvaluateRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | SafetyEvaluateResponse]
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
    body: SafetyEvaluateRequest,
    x_hospital_id: UUID,

) -> ErrorResponse | SafetyEvaluateResponse | None:
    """ Evaluate caller text and signals using deterministic safety rules

     Evaluates red-flag symptoms, emergency phrases, distress cues, and administrative risks
    independently of Gemini/LLMs. Logs an audit record whenever `risk_level` is `HIGH` or `CRITICAL`.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (SafetyEvaluateRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | SafetyEvaluateResponse
     """


    return (await asyncio_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,

    )).parsed

from aiohttp import ClientSession
from eth_utils.conversions import to_hex
from hexbytes import HexBytes
import pytest
from web3 import Web3

from tests.resources import (
    exclusive_dutch_order,
    limit_order,
    v2_dutch_order,
    v3_dutch_order,
)
from uniswapx_sdk.api import UniswapXAPI
from uniswapx_sdk.constants import (
    uniswapx_api_origin,
    uniswapx_limit_order_endpoint,
    uniswapx_limit_orders_endpoint,
    uniswapx_order_endpoint,
    uniswapx_orders_endpoint,
)
from uniswapx_sdk.decoder import (
    ExclusiveDutchOrderDecoder,
    V2DutchOrderDecoder,
    V3DutchOrderDecoder,
)
from uniswapx_sdk.encoder import encode_relative_blocks


# https://api.uniswap.org/v2/orders?limit=10&sortKey=createdAt&desc=true&chainId=1
# https://api.uniswap.org/v2/uniswapx/docs
# orderType: [Dutch, Dutch_V2, Dutch_V3, Limit, Dutch_V1_V2, Priority]


def check_v1_order(v1_order):
    decoded_order = ExclusiveDutchOrderDecoder().decode(v1_order["encodedOrder"])[0]
    decoded_info = decoded_order[0]
    if "swapper" in v1_order:
        assert Web3.to_checksum_address(decoded_info[1]) == Web3.to_checksum_address(v1_order["swapper"])
    if "nonce" in v1_order:
        assert decoded_info[2] == int(v1_order["nonce"])
    decoded_input = decoded_order[5]
    assert Web3.to_checksum_address(decoded_input[0]) == Web3.to_checksum_address(v1_order["input"]["token"])
    assert decoded_input[1] == int(v1_order["input"]["startAmount"])
    assert decoded_input[2] == int(v1_order["input"]["endAmount"])
    decoded_outputs = decoded_order[6]
    assert len(decoded_outputs) == len(v1_order["outputs"])
    for decoded_output, expected_output in zip(decoded_outputs, v1_order["outputs"]):
        assert Web3.to_checksum_address(decoded_output[0]) == Web3.to_checksum_address(expected_output["token"])
        assert decoded_output[1] == int(expected_output["startAmount"])
        assert decoded_output[2] == int(expected_output["endAmount"])
        assert Web3.to_checksum_address(decoded_output[3]) == Web3.to_checksum_address(expected_output["recipient"])
    return True


def check_v2_order(v2_order):
    decoded_order = V2DutchOrderDecoder().decode(v2_order["encodedOrder"])[0]
    decoded_info = decoded_order[0]
    if "swapper" in v2_order:
        assert Web3.to_checksum_address(decoded_info[1]) == Web3.to_checksum_address(v2_order["swapper"])
    if "nonce" in v2_order:
        assert decoded_info[2] == int(v2_order["nonce"])
    decoded_input = decoded_order[2]
    assert Web3.to_checksum_address(decoded_input[0]) == Web3.to_checksum_address(v2_order["input"]["token"])
    assert decoded_input[1] == int(v2_order["input"]["startAmount"])
    assert decoded_input[2] == int(v2_order["input"]["endAmount"])
    decoded_outputs = decoded_order[3]
    assert len(decoded_outputs) == len(v2_order["outputs"])
    for decoded_output, expected_output in zip(decoded_outputs, v2_order["outputs"]):
        assert Web3.to_checksum_address(decoded_output[0]) == Web3.to_checksum_address(expected_output["token"])
        assert decoded_output[1] == int(expected_output["startAmount"])
        assert decoded_output[2] == int(expected_output["endAmount"])
        assert Web3.to_checksum_address(decoded_output[3]) == Web3.to_checksum_address(expected_output["recipient"])
    decoded_cosigner_data = decoded_order[4]
    expected_cosigner_data = v2_order["cosignerData"]
    assert decoded_cosigner_data[0] == expected_cosigner_data["decayStartTime"]
    assert decoded_cosigner_data[1] == expected_cosigner_data["decayEndTime"]
    assert (
        Web3.to_checksum_address(decoded_cosigner_data[2])
        == Web3.to_checksum_address(expected_cosigner_data["exclusiveFiller"])
    )
    assert decoded_cosigner_data[4] == int(expected_cosigner_data["inputOverride"])
    assert decoded_cosigner_data[5] == tuple(int(override) for override in expected_cosigner_data["outputOverrides"])
    assert to_hex(decoded_order[5]) == v2_order["cosignature"]
    return True


def check_v3_order(v3_order):
    decoded_order = V3DutchOrderDecoder().decode(v3_order["encodedOrder"])[0]
    decoded_info = decoded_order[0]
    if "swapper" in v3_order:
        assert Web3.to_checksum_address(decoded_info[1]) == Web3.to_checksum_address(v3_order["swapper"])
    if "nonce" in v3_order:
        assert decoded_info[2] == int(v3_order["nonce"])
    assert decoded_order[2] == int(v3_order["startingBaseFee"])
    decoded_input = decoded_order[3]
    expected_input = v3_order["input"]
    assert Web3.to_checksum_address(decoded_input[0]) == Web3.to_checksum_address(expected_input["token"])
    assert decoded_input[1] == int(expected_input["startAmount"])
    assert decoded_input[2][0] == encode_relative_blocks(expected_input["curve"]["relativeBlocks"])
    assert decoded_input[2][1] == tuple(int(amount) for amount in expected_input["curve"]["relativeAmounts"])
    assert decoded_input[3] == int(expected_input["maxAmount"])
    assert decoded_input[4] == int(expected_input["adjustmentPerGweiBaseFee"])
    decoded_outputs = decoded_order[4]
    assert len(decoded_outputs) == len(v3_order["outputs"])
    for decoded_output, expected_output in zip(decoded_outputs, v3_order["outputs"]):
        assert Web3.to_checksum_address(decoded_output[0]) == Web3.to_checksum_address(expected_output["token"])
        assert decoded_output[1] == int(expected_output["startAmount"])
        assert decoded_output[2][0] == encode_relative_blocks(expected_output["curve"]["relativeBlocks"])
        assert decoded_output[2][1] == tuple(int(amount) for amount in expected_output["curve"]["relativeAmounts"])
        assert Web3.to_checksum_address(decoded_output[3]) == Web3.to_checksum_address(expected_output["recipient"])
        assert decoded_output[4] == int(expected_output["minAmount"])
        assert decoded_output[5] == int(expected_output["adjustmentPerGweiBaseFee"])
    decoded_cosigner_data = decoded_order[5]
    expected_cosigner_data = v3_order["cosignerData"]
    assert decoded_cosigner_data[0] == expected_cosigner_data["decayStartBlock"]
    assert (
        Web3.to_checksum_address(decoded_cosigner_data[1])
        == Web3.to_checksum_address(expected_cosigner_data["exclusiveFiller"])
    )
    assert decoded_cosigner_data[3] == int(expected_cosigner_data["inputOverride"])
    assert decoded_cosigner_data[4] == tuple(int(override) for override in expected_cosigner_data["outputOverrides"])
    assert to_hex(decoded_order[6]) == v3_order["cosignature"]
    return True


@pytest.mark.asyncio(loop_scope="session")
@pytest.mark.parametrize(
    "order_status, limit, order_hash, order_type, expected_order_count, expected_order, order_checker, chain_id",
    (
        ("filled", 12, None, None, 12, None, None, 1),
        (
            "filled",
            10,
            "0x84e53db3a3a213c5a7ea363339488f16d52fb19e407c275dc3d23ec59708f443",
            None,
            1,
            exclusive_dutch_order,
            check_v1_order,
            1,
        ),
        (
            "filled",
            10,
            "0x59da1ea4ea8fe9438ad335317c4eab3c3c7e9b30247a6c81541d07e9927c645d",
            None,
            1,
            v2_dutch_order,
            check_v2_order,
            1,
        ),
        (
            "filled",
            10,
            "0xe9b0ab8771b5b8d43ca8c4c31438a64f666220831615dc3a3eab2e10e8c106bc",
            "Limit",
            1,
            limit_order,
            check_v1_order,
            1,
        ),
        (
            "filled",
            10,
            "0x717e86dcb29a97c647664073b5cb03d0fb43d12b1af600802ede1a96f20c4a79",
            None,
            1,
            v3_dutch_order,
            check_v3_order,
            130,
        ),
    )
)
async def test_get_orders(
        order_status,
        limit,
        order_hash,
        order_type,
        expected_order_count,
        expected_order,
        order_checker,
        chain_id):
    api = UniswapXAPI(chain_id)
    kwargs = {}
    if order_hash:
        kwargs["orderHash"] = order_hash
    if order_type:
        kwargs["orderType"] = order_type
    api_result = await api.get_orders(order_status=order_status, limit=limit, **kwargs)
    assert len(api_result["orders"]) == expected_order_count
    if expected_order:
        # The API may return additional fields (e.g. quoteId, nonce, swapper),
        # so only check that the expected fields are present with the expected values.
        assert any(
            all(actual_order.get(key) == value for key, value in expected_order.items())
            for actual_order in api_result["orders"]
        )
        assert order_checker(expected_order)

    async with ClientSession() as client_session:
        api_result_with_seesion = await api.get_orders(order_status=order_status, limit=limit, session=client_session, **kwargs)  # noqa
        assert api_result_with_seesion == api_result


class FakeResponse:
    def __init__(self, data):
        self._data = data

    async def json(self):
        return self._data

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class FakeSession:
    def __init__(self, response_data):
        self.response_data = response_data
        self.get_calls = []
        self.post_calls = []

    def get(self, url, params):
        self.get_calls.append((url, params))
        return FakeResponse(self.response_data)

    def post(self, url, json, headers=None):
        self.post_calls.append((url, json, headers))
        return FakeResponse(self.response_data)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


@pytest.mark.asyncio
async def test_get_orders_with_session():
    session = FakeSession({"orders": []})
    api = UniswapXAPI(1)
    result = await api.get_orders(order_status="filled", limit=5, session=session)
    assert result == {"orders": []}
    assert session.get_calls == [
        (
            uniswapx_orders_endpoint,
            {"chainId": "1", "orderStatus": "filled", "limit": "5"},
        )
    ]


@pytest.mark.asyncio
async def test_get_limit_orders():
    session = FakeSession({"orders": []})
    api = UniswapXAPI(1)
    result = await api.get_limit_orders(order_status="filled", limit=5, cursor="abc", session=session)
    assert result == {"orders": []}
    assert session.get_calls == [
        (
            uniswapx_limit_orders_endpoint,
            {"chainId": "1", "orderStatus": "filled", "limit": "5", "cursor": "abc"},
        )
    ]


@pytest.mark.asyncio
async def test_get_limit_orders_without_session(monkeypatch):
    session = FakeSession({"orders": []})
    monkeypatch.setattr("uniswapx_sdk.api.ClientSession", lambda: session)
    api = UniswapXAPI(1)
    result = await api.get_limit_orders()
    assert result == {"orders": []}
    assert session.get_calls == [
        (
            uniswapx_limit_orders_endpoint,
            {"chainId": "1", "orderStatus": "open", "limit": "10"},
        )
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "order_type, expected_endpoint",
    (
        ("Limit", uniswapx_limit_order_endpoint),
        ("Dutch_V2", uniswapx_order_endpoint),
        ("Dutch_V3", uniswapx_order_endpoint),
    ),
)
async def test_submit_order(order_type, expected_endpoint):
    session = FakeSession({"hash": "0x1234"})
    api = UniswapXAPI(1)
    result = await api.submit_order(
        encoded_order=b"\x01\x02",
        signature=HexBytes("0x0304"),
        order_type=order_type,
        quote_id="quote-id",
        request_id="request-id",
        session=session,
    )
    assert result == {"hash": "0x1234"}
    assert session.post_calls == [
        (
            expected_endpoint,
            {
                "encodedOrder": "0x0102",
                "signature": "0x0304",
                "chainId": 1,
                "orderType": order_type,
                "quoteId": "quote-id",
                "requestId": "request-id",
            },
            {"Origin": uniswapx_api_origin},
        )
    ]


@pytest.mark.asyncio
async def test_submit_order_without_session(monkeypatch):
    session = FakeSession({"hash": "0x1234"})
    monkeypatch.setattr("uniswapx_sdk.api.ClientSession", lambda: session)
    api = UniswapXAPI(1)
    result = await api.submit_order("0x0102", "0304", "Dutch_V2")
    assert result == {"hash": "0x1234"}
    assert session.post_calls == [
        (
            uniswapx_order_endpoint,
            {
                "encodedOrder": "0x0102",
                "signature": "0x0304",
                "chainId": 1,
                "orderType": "Dutch_V2",
            },
            {"Origin": uniswapx_api_origin},
        )
    ]


@pytest.mark.asyncio
async def test_submit_order_unsupported_order_type():
    api = UniswapXAPI(1)
    with pytest.raises(ValueError, match="Unsupported order type"):
        await api.submit_order(b"\x01\x02", b"\x03\x04", "Dutch")

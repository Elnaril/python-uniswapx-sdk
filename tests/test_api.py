from aiohttp import ClientSession
from eth_account import Account
from eth_account.messages import encode_typed_data
from eth_utils import keccak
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
    uniswapx_trading_api_order_endpoint,
    uniswapx_trading_api_quote_endpoint,
)
from uniswapx_sdk.decoder import (
    ExclusiveDutchOrderDecoder,
    V2DutchOrderDecoder,
    V3DutchOrderDecoder,
)
from uniswapx_sdk.encoder import encode_relative_blocks
from uniswapx_sdk.types import (
    AutoSlippage,
    OrderStatus,
    OrderType,
    PermitAmount,
    Protocol,
    Routing,
    RoutingPreference,
    SpreadOptimization,
    SwapSource,
    TradeType,
    Urgency,
)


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
    api_result = await api.get_orders(order_status=order_status, limit=limit, order_type=order_type, **kwargs)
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
        api_result_with_seesion = await api.get_orders(
            order_status=order_status, limit=limit, order_type=order_type, session=client_session, **kwargs
        )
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

    def get(self, url, params, headers=None):
        self.get_calls.append((url, params, headers))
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
            {"Origin": uniswapx_api_origin},
        )
    ]


@pytest.mark.asyncio
async def test_get_orders_with_order_type():
    session = FakeSession({"orders": []})
    api = UniswapXAPI(1)
    result = await api.get_orders(
        order_status=OrderStatus.FILLED, limit=5, order_type=OrderType.Limit, session=session
    )
    assert result == {"orders": []}
    assert session.get_calls == [
        (
            uniswapx_orders_endpoint,
            {"chainId": "1", "orderStatus": "filled", "limit": "5", "orderType": "Limit"},
            {"Origin": uniswapx_api_origin},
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
            {"Origin": uniswapx_api_origin},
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
            {"Origin": uniswapx_api_origin},
        )
    ]


@pytest.mark.asyncio
async def test_submit_v1_order():
    session = FakeSession({"hash": "0x1234"})
    api = UniswapXAPI(1)
    result = await api.submit_v1_order(
        encoded_order=b"\x01\x02",
        signature=HexBytes("0x0304"),
        quote_id="quote-id",
        request_id="request-id",
        session=session,
    )
    assert result == {"hash": "0x1234"}
    assert session.post_calls == [
        (
            uniswapx_limit_order_endpoint,
            {
                "encodedOrder": "0x0102",
                "signature": "0x0304",
                "chainId": 1,
                "orderType": "Limit",
                "quoteId": "quote-id",
                "requestId": "request-id",
            },
            {"Origin": uniswapx_api_origin},
        )
    ]


@pytest.mark.asyncio
async def test_submit_v1_order_without_session(monkeypatch):
    session = FakeSession({"hash": "0x1234"})
    monkeypatch.setattr("uniswapx_sdk.api.ClientSession", lambda: session)
    api = UniswapXAPI(1)
    result = await api.submit_v1_order("0x0102", "0304")
    assert result == {"hash": "0x1234"}
    assert session.post_calls == [
        (
            uniswapx_limit_order_endpoint,
            {
                "encodedOrder": "0x0102",
                "signature": "0x0304",
                "chainId": 1,
                "orderType": "Limit",
            },
            {"Origin": uniswapx_api_origin},
        )
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("order_type", (OrderType.Dutch_V2, OrderType.Dutch_V3))
async def test_submit_cosigned_order(order_type):
    session = FakeSession({"hash": "0x1234"})
    api = UniswapXAPI(1)
    result = await api.submit_cosigned_order(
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
            uniswapx_order_endpoint,
            {
                "encodedOrder": "0x0102",
                "signature": "0x0304",
                "chainId": 1,
                "orderType": str(order_type),
                "quoteId": "quote-id",
                "requestId": "request-id",
            },
            {"Origin": uniswapx_api_origin},
        )
    ]


@pytest.mark.asyncio
async def test_submit_cosigned_order_unsupported_order_type():
    api = UniswapXAPI(1)
    with pytest.raises(ValueError, match="Unsupported cosigned order type"):
        await api.submit_cosigned_order(b"\x01\x02", b"\x03\x04", OrderType.Limit)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "submit_method, routing",
    (
        ("submit_v2_order", Routing.DUTCH_V2),
        ("submit_v3_order", Routing.DUTCH_V3),
    ),
)
async def test_submit_trading_api_order(submit_method, routing):
    session = FakeSession({"orderId": "0x1234"})
    api = UniswapXAPI(1, "api-key")
    quote_response = {"quote": {"encodedOrder": "0x0102"}, "routing": str(routing)}
    result = await getattr(api, submit_method)(quote_response, b"\x03\x04", session=session)
    assert result == {"orderId": "0x1234"}
    assert session.post_calls == [
        (
            uniswapx_trading_api_order_endpoint,
            {
                "signature": "0x0304",
                "quote": {"encodedOrder": "0x0102"},
                "routing": str(routing),
            },
            {"Origin": uniswapx_api_origin, "x-api-key": "api-key"},
        )
    ]


@pytest.mark.asyncio
async def test_submit_trading_api_order_without_session(monkeypatch):
    session = FakeSession({"orderId": "0x1234"})
    monkeypatch.setattr("uniswapx_sdk.api.ClientSession", lambda: session)
    api = UniswapXAPI(1, "api-key")
    quote_response = {"quote": {"encodedOrder": "0x0102"}, "routing": "DUTCH_V2"}
    result = await api.submit_v2_order(quote_response, "0x0304")
    assert result == {"orderId": "0x1234"}
    assert session.post_calls == [
        (
            uniswapx_trading_api_order_endpoint,
            {
                "signature": "0x0304",
                "quote": {"encodedOrder": "0x0102"},
                "routing": "DUTCH_V2",
            },
            {"Origin": uniswapx_api_origin, "x-api-key": "api-key"},
        )
    ]


@pytest.mark.asyncio
async def test_submit_trading_api_order_wrong_routing():
    api = UniswapXAPI(1, "api-key")
    quote_response = {"quote": {}, "routing": "DUTCH_V3"}
    with pytest.raises(ValueError, match="Expected a DUTCH_V2 quote"):
        await api.submit_v2_order(quote_response, b"\x03\x04")


@pytest.mark.asyncio
async def test_submit_trading_api_order_without_api_key():
    api = UniswapXAPI(1)
    quote_response = {"quote": {}, "routing": "DUTCH_V2"}
    with pytest.raises(ValueError, match="API key is required"):
        await api.submit_v2_order(quote_response, b"\x03\x04")


@pytest.mark.asyncio
async def test_get_quote():
    session = FakeSession({"quote": {}, "routing": "DUTCH_V2"})
    api = UniswapXAPI(1, "api-key")
    token_in = Web3.to_checksum_address("0x0000000000000000000000000000000000000001")
    token_out = Web3.to_checksum_address("0x0000000000000000000000000000000000000002")
    swapper = Web3.to_checksum_address("0x0000000000000000000000000000000000000003")
    result = await api.get_quote(
        token_in=token_in,
        token_out=token_out,
        amount=1000,
        trade_type=TradeType.EXACT_INPUT,
        swapper=swapper,
        slippage_tolerance=0.5,
        routing_preference=RoutingPreference.BEST_PRICE,
        protocols=[Protocol.UNISWAPX_V2],
        session=session,
    )
    assert result == {"quote": {}, "routing": "DUTCH_V2"}
    assert session.post_calls == [
        (
            uniswapx_trading_api_quote_endpoint,
            {
                "type": "EXACT_INPUT",
                "amount": "1000",
                "tokenInChainId": 1,
                "tokenOutChainId": 1,
                "tokenIn": token_in,
                "tokenOut": token_out,
                "slippageTolerance": 0.5,
                "routingPreference": "BEST_PRICE",
                "swapper": swapper,
                "protocols": ["UNISWAPX_V2"],
            },
            {"Origin": uniswapx_api_origin, "x-api-key": "api-key"},
        )
    ]


@pytest.mark.asyncio
async def test_get_quote_without_session(monkeypatch):
    session = FakeSession({"quote": {}})
    monkeypatch.setattr("uniswapx_sdk.api.ClientSession", lambda: session)
    api = UniswapXAPI(1, "api-key")
    token_in = Web3.to_checksum_address("0x0000000000000000000000000000000000000001")
    token_out = Web3.to_checksum_address("0x0000000000000000000000000000000000000002")
    result = await api.get_quote(token_in, token_out, 1000)
    assert result == {"quote": {}}
    assert session.post_calls == [
        (
            uniswapx_trading_api_quote_endpoint,
            {
                "type": "EXACT_INPUT",
                "amount": "1000",
                "tokenInChainId": 1,
                "tokenOutChainId": 1,
                "tokenIn": token_in,
                "tokenOut": token_out,
                "slippageTolerance": 0.5,
                "routingPreference": "BEST_PRICE",
            },
            {"Origin": uniswapx_api_origin, "x-api-key": "api-key"},
        )
    ]


@pytest.mark.asyncio
async def test_get_quote_with_all_options():
    session = FakeSession({"quote": {}})
    api = UniswapXAPI(1, "api-key")
    token_in = Web3.to_checksum_address("0x0000000000000000000000000000000000000001")
    token_out = Web3.to_checksum_address("0x0000000000000000000000000000000000000002")
    result = await api.get_quote(
        token_in=token_in,
        token_out=token_out,
        amount=1000,
        trade_type=TradeType.EXACT_OUTPUT,
        auto_slippage=AutoSlippage.DEFAULT,
        routing_preference=RoutingPreference.FASTEST,
        protocols=[Protocol.V3],
        permit_amount=PermitAmount.EXACT,
        urgency=Urgency.FAST,
        spread_optimization=SpreadOptimization.PRICE,
        swap_source=SwapSource.WALLET,
        session=session,
    )
    assert result == {"quote": {}}
    assert session.post_calls == [
        (
            uniswapx_trading_api_quote_endpoint,
            {
                "type": "EXACT_OUTPUT",
                "amount": "1000",
                "tokenInChainId": 1,
                "tokenOutChainId": 1,
                "tokenIn": token_in,
                "tokenOut": token_out,
                "routingPreference": "FASTEST",
                "autoSlippage": "DEFAULT",
                "protocols": ["V3"],
                "permitAmount": "EXACT",
                "urgency": "FAST",
                "spreadOptimization": "PRICE",
                "swapSource": "WALLET",
            },
            {"Origin": uniswapx_api_origin, "x-api-key": "api-key"},
        )
    ]


@pytest.mark.asyncio
async def test_get_quote_without_api_key():
    api = UniswapXAPI(1)
    token_in = Web3.to_checksum_address("0x0000000000000000000000000000000000000001")
    token_out = Web3.to_checksum_address("0x0000000000000000000000000000000000000002")
    with pytest.raises(ValueError, match="API key is required"):
        await api.get_quote(token_in, token_out, 1000)


def test_sign_permit_data():
    account = Account.from_key(keccak(text="moo"))
    permit_data = {
        "domain": {
            "name": "Permit2",
            "chainId": 1,
            "verifyingContract": "0x000000000022D473030F116dDEE9F6B43aC78BA3",
        },
        "types": {
            "EIP712Domain": [
                {"name": "name", "type": "string"},
                {"name": "chainId", "type": "uint256"},
                {"name": "verifyingContract", "type": "address"},
            ],
            "Foo": [{"name": "x", "type": "uint256"}],
        },
        "values": {"x": 1},
    }
    signature = UniswapXAPI.sign_permit_data(permit_data, account)
    assert signature.startswith("0x")
    message_types = dict(permit_data["types"])
    message_types.pop("EIP712Domain")
    signable_message = encode_typed_data(
        domain_data=permit_data["domain"],
        message_types=message_types,
        message_data=permit_data["values"],
    )
    assert Account.recover_message(signable_message, signature=signature) == account.address


def test_enums():
    assert str(OrderType.Dutch_V2) == "Dutch_V2"
    assert str(OrderStatus.OPEN) == "open"
    assert str(TradeType.EXACT_INPUT) == "EXACT_INPUT"
    assert str(RoutingPreference.BEST_PRICE) == "BEST_PRICE"
    assert str(Protocol.UNISWAPX_V2) == "UNISWAPX_V2"
    assert str(Routing.DUTCH_V2) == "DUTCH_V2"

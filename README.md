# Python UniswapX SDK

---

#### Project Information
[![Tests & Lint](https://github.com/Elnaril/python-uniswapx-sdk/actions/workflows/ci.yml/badge.svg)](https://github.com/Elnaril/python-uniswapx-sdk/actions/workflows/ci.yml)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/uniswapx-sdk)](https://pypi.org/project/python-uniswapx-sdk/)
[![GitHub release (latest by date)](https://img.shields.io/github/v/release/Elnaril/python-uniswapx-sdk)](https://github.com/Elnaril/python-uniswapx-sdk/releases)
[![PyPI Repository](https://img.shields.io/badge/repository-pypi.org-blue)](https://pypi.org/project/python-uniswapx-sdk/)
[![GitHub](https://img.shields.io/github/license/Elnaril/python-uniswapx-sdk)](https://github.com/Elnaril/python-uniswapx-sdk/blob/master/LICENSE)

#### Code Quality
[![CodeQL](https://github.com/elnaril/python-uniswapx-sdk/workflows/CodeQL/badge.svg)](https://github.com/Elnaril/python-uniswapx-sdk/actions/workflows/codeql.yml)
[![Test Coverage](https://img.shields.io/badge/dynamic/json?color=blueviolet&label=coverage&query=%24.totals.percent_covered_display&suffix=%25&url=https%3A%2F%2Fraw.githubusercontent.com%2FElnaril%2Fpython-uniswapx-sdk%2Fmaster%2Fcoverage.json)](https://github.com/Elnaril/python-uniswapx-sdk/blob/master/coverage.json)
[![Imports: isort](https://img.shields.io/badge/%20imports-isort-%231674b1?style=flat&labelColor=ef8336)](https://pycqa.github.io/isort/)
[![Type Checker: mypy](https://img.shields.io/badge/%20type%20checker-mypy-%231674b1?style=flat&labelColor=ef8336)](https://mypy-lang.org/)
[![Linter: flake8](https://img.shields.io/badge/%20linter-flake8-%231674b1?style=flat&labelColor=ef8336)](https://flake8.pycqa.org/en/latest/)

---

## Release Notes
### V0.1.0
 - V2 Dutch Order support (Ethereum mainnet): Encoder and Decoder
 - V3 Dutch Order support (Unichain): Encoder, Decoder, and local resolution
 - Cosigner data and cosignature support
 - V2 and V3 order hashing, signer/cosigner recovery, and local resolution
 - Exclusive Dutch Order local resolution (`resolve_exclusive_dutch_order`)
 - Unified `UniswapXAPI`: `get_orders()`, `get_limit_orders()`, `get_quote()`, `sign_permit_data()`, `submit_v1_order()`, `submit_v2_order()`, `submit_v3_order()`, and `submit_cosigned_order()`
 - Uniswap Trading API support for V2/V3 quotes and order submission, with an optional API key
 - Enums for API parameters (`TradeType`, `RoutingPreference`, `Protocol`, `Routing`, `OrderType`, `OrderStatus`, etc.)
 - V2 and V3 integration tests
 - Bring coverage to 100%
### V0.0.3
 - Python 3.10 to 3.15 support (Python 3.8 and 3.9 dropped)
 - Python 3.10 typing and syntax modernization
 - web3 >= 7.15.0, < 9.0.0 support with tox testing for web3 7.x and 8.x
 - Ethereum mainnet default addresses and ABIs, with custom overrides for other chains
 - Full OrderQuoter ABI
 - OrderResolver.close() to disconnect the underlying provider
 - Fixed pytest-asyncio deprecation warnings
 - Migrated integration tests from Ganache to Anvil
 - Updated CI workflows and pinned GitHub Actions versions
 - Added Dependabot configuration
### V0.0.2
 - Exclusive Dutch Order Encoder
 - Reactor Execute Encoder
 - Get Orders from UniswapX API
 - Integration Tests
 - Documentation
### V0.0.1
 - Exclusive Dutch Order Decoder
 - Order Resolver

---

## Overview and Points of Attention
This library is a Python SDK that can be used to easily interact with the UniswapX ecosystem: Reactors, Quoter, API.
It's partially inspired by https://github.com/Uniswap/uniswapx-sdk

⚠ This library has not been audited, so use at your own risk!

⚠ The API currently exposed is very likely to change in future versions: consider pinning the version.

⚠ This project is a work in progress so not all features have been implemented yet.

---

## Installation
A good practice is to use [Python virtual environments](https://python.readthedocs.io/en/latest/library/venv.html), here is a [tutorial](https://www.freecodecamp.org/news/how-to-setup-virtual-environments-in-python/).

The library can be installed with pip from [PyPI](https://pypi.org/project/uniswapx-sdk/) as usual:

```bash
# update pip to latest version if needed
pip install -U pip

# install the SDK from PyPI
pip install uniswapx-sdk
```

---

## Usage

### How to encode an Exclusive Dutch Order
First, you need to import the classes that will help you to structure the encoding, along with a function that will compute the order nonce:
```python
from uniswapx_sdk.encoder import get_nonce
from uniswapx_sdk.types import (
    DecayTime,
    ExclusiveDutchOrderInfo,
    ExclusiveDutchOrderInput,
    ExclusiveDutchOrderOutput,
    ExclusiveFiller,
)
```

Then you instantiate them:
```python
order_info = ExclusiveDutchOrderInfo(
    reactor="0x6000da47483062a0d734ba3dc7576ce6a0b645c4",
    swapper="0x...",  # your account address
    nonce=get_nonce(),
    deadline=deadline,  # Unix timestamp after which the order won't be valid anymore.
)

decay_time = DecayTime(start_timestamp, end_timestamp)

dutch_input = ExclusiveDutchOrderInput(in_token_address, start_amount_in_wei, end_amount_in_wei)

dutch_outputs = (
    ExclusiveDutchOrderOutput(
        token=out_token_address,  # or '0x0000000000000000000000000000000000000000' for native coin
        start_amount=start_amount_in_wei,
        end_amount=end_amount_in_wei,
        recipient=recipient_address,  # who is going to receive the output
    ),
)

exclusive_filler = ExclusiveFiller(filler_address, bps)  # the exclusive filler if any with the override bps
# or exclusive_filler = ExclusiveFiller() if no exclusive filler
```

And now you're ready to encode the order and sign it:
```python
from uniswapx_sdk.encoder import ExclusiveDutchOrderEncoder

encoder = ExclusiveDutchOrderEncoder(chain_id)
encoded_order, signable_message = encoder.encode_order(
    order_info,
    decay_time,
    dutch_input,
    dutch_outputs,
    exclusive_filler
)
signed_message = your_account.sign_message(signable_message)
```

### How to resolve/validate/quote an order
Let's say you have an encoded `order` along with its signature `sig`. Resolving it is as simple as:

```python
from uniswapx_sdk.resolver import OrderResolver

resolver = await OrderResolver.create(rpc_endpoint="https://...")
resolved_order = await resolver.resolve(order, sig)
await resolver.close()
```
You can also pass an existing `AsyncWeb3` instance with `OrderResolver.create(w3=...)`.

⚠ `OrderResolver.close()` disconnects the underlying web3 provider, even if the `AsyncWeb3` instance was passed to `OrderResolver.create(w3=...)`. If your application shares that `AsyncWeb3` instance elsewhere, do not call `close()` until you are done with it, or create a dedicated `AsyncWeb3` instance for the resolver.

### How to resolve an Exclusive Dutch Order locally
You can also resolve the order locally, without calling the OrderQuoter:
```python
from uniswapx_sdk.resolver import resolve_exclusive_dutch_order

resolved_order = resolve_exclusive_dutch_order(
    order_info,
    decay_time,
    dutch_input,
    dutch_outputs,
    exclusive_filler,
    timestamp=block_timestamp,
    filler=filler_address,  # optional, used for the exclusivity override
)
```
`resolved_order` contains the decayed input and output amounts, with the exclusivity override applied, matching the reactor's resolution behavior.

### How to decode an order
Let's say you have an encoded order. Decoding it is as simple as:
```python
from uniswapx_sdk.decoder import ExclusiveDutchOrderDecoder

decoder = ExclusiveDutchOrderDecoder()
decoded_order = decoder.decode(encoded_order)
```

### How to get orders from UniswapX API
```python
from uniswapx_sdk.api import UniswapXAPI
from uniswapx_sdk.types import OrderStatus, OrderType

api = UniswapXAPI(chain_id)
result = await api.get_orders(
    order_status=OrderStatus.OPEN,
    order_type=OrderType.Dutch_V2,  # optional
)
orders = result["orders"]
```
`get_orders()` returns a single page of the newest orders. V1 limit orders are stored separately, so they are not returned by `get_orders()` unless you pass `order_type=OrderType.Limit`. You can also fetch them from the dedicated paginated limit orders endpoint:
```python
result = await api.get_limit_orders(OrderStatus.OPEN)
limit_orders = result["orders"]
```
`get_limit_orders()` supports cursor pagination and sorting via `cursor`, `sortKey`, `sort`, and `desc`.

### How to submit a V1 limit order
V1 limit orders have no cosigner and can be submitted directly:
```python
from uniswapx_sdk.api import UniswapXAPI

api = UniswapXAPI(chain_id)
result = await api.submit_v1_order(
    encoded_order,
    signature,
    quote_id=quote_id,  # optional
    request_id=request_id,  # optional
)
order_hash = result["hash"]
```
V1 orders must be limit orders (no decay): the API no longer accepts decaying V1 orders.

### How to submit a V2 or V3 order through the Uniswap Trading API
V2 and V3 orders must be cosigned by Uniswap's backend, so the swapper cannot submit them directly to the UniswapX service. Instead, request a quote from the Uniswap Trading API, sign the returned permit data, and submit the signed quote. The Trading API adds the cosigner data and cosignature and posts the order to the UniswapX service. These methods require a Uniswap Trading API key.
```python
from uniswapx_sdk.api import UniswapXAPI
from uniswapx_sdk.types import Protocol, RoutingPreference, TradeType

api = UniswapXAPI(chain_id, api_key)  # api_key is your Uniswap Trading API key
quote_response = await api.get_quote(
    token_in=in_token_address,
    token_out=out_token_address,
    amount=amount_in_base_units,
    trade_type=TradeType.EXACT_INPUT,
    swapper=your_account.address,
    slippage_tolerance=0.5,
    routing_preference=RoutingPreference.BEST_PRICE,
    protocols=[Protocol.UNISWAPX_V2],  # or [Protocol.UNISWAPX_V3]
)
signature = UniswapXAPI.sign_permit_data(quote_response["permitData"], your_account)
order_response = await api.submit_v2_order(quote_response, signature)  # or submit_v3_order()
order_id = order_response["orderId"]
```
The order is then visible via `api.get_orders()` (the filler endpoint) or the Trading API's `GET /v1/orders` endpoint.

UniswapX support in the Trading API is chain-limited: V2 is available on Ethereum mainnet, while V3 is available on Arbitrum, Arc, Avalanche, Base, BNB, Ink, Monad, Robinhood, Tempo, and Unichain. Sepolia is not supported. Also note that `get_quote()` is a generic Uniswap Trading API quote endpoint and can return other routings (e.g. `CLASSIC`, `PRIORITY`, `BRIDGE`); `submit_v2_order()` and `submit_v3_order()` validate that the quote routing matches the expected UniswapX version.

If you already have a fully cosigned V2/V3 order (e.g. fetched from the UniswapX API after a Trading API submission), you can re-submit it to the legacy endpoint with `api.submit_cosigned_order(encoded_order, signature, OrderType.Dutch_V2)`.

### How to fill an order
Let's say you want to fill (execute) a Dutch order. First you encode it as follows:
```python
from uniswapx_sdk.encoder import ExclusiveDutchOrderEncoder

encoded_input = ExclusiveDutchOrderEncoder.encode_execute(order, sig)  # where sig is the signature corresponding to the order
```
Then you include the `encoded_input` in the transaction you sign and send to the Exclusive Dutch Order Reactor.

### How to encode a V2 Dutch Order (Ethereum mainnet)
First, import the V2 classes:
```python
from uniswapx_sdk.encoder import (
    V2DutchOrderEncoder,
    get_nonce,
)
from uniswapx_sdk.types import (
    CosignerData,
    V2DutchOrderInfo,
    V2DutchOrderInput,
    V2DutchOrderOutput,
)
```

Then instantiate the order:
```python
order_info = V2DutchOrderInfo(
    swapper="0x...",  # your account address
    nonce=get_nonce(),
    deadline=deadline,  # Unix timestamp after which the order won't be valid anymore.
    cosigner=cosigner_address,  # the trusted cosigner address
    # reactor defaults to the Ethereum mainnet V2 Dutch Order Reactor
)

dutch_input = V2DutchOrderInput(in_token_address, start_amount_in_wei, end_amount_in_wei)

dutch_outputs = (
    V2DutchOrderOutput(
        token=out_token_address,  # or '0x0000000000000000000000000000000000000000' for native coin
        start_amount=start_amount_in_wei,
        end_amount=end_amount_in_wei,
        recipient=recipient_address,
    ),
)
```

Encode the unsigned order and sign the Permit2 witness message:
```python
encoder = V2DutchOrderEncoder(chain_id)
encoded_order, signable_message = encoder.encode_order(order_info, dutch_input, dutch_outputs)
signed_message = your_account.sign_message(signable_message)
```

You can also retrieve the EIP-712 data and recover the swapper:
```python
permit_data = encoder.permit_data(order_info, dutch_input, dutch_outputs)
swapper = encoder.get_signer(order_info, dutch_input, dutch_outputs, signed_message.signature)
```

### How to cosign a V2 Dutch Order
The cosigner fills the auction parameters and signs them:
```python
cosigner_data = CosignerData(
    decay_start_time=decay_start_time,
    decay_end_time=decay_end_time,
    exclusive_filler=exclusive_filler_address,  # or '0x0000000000000000000000000000000000000000'
    exclusivity_override_bps=override_bps,
    input_override=input_override,  # 0 for no override
    output_overrides=(output_override,),  # one value per output, 0 for no override
)

order_hash = encoder.order_hash(order_info, dutch_input, dutch_outputs)
cosignature_hash = encoder.cosignature_hash(order_info, dutch_input, dutch_outputs, cosigner_data)
# The cosigner signs the raw 32-byte digest (no EIP-191 prefix), matching the V2 reactor.
cosignature = cosigner_account.unsafe_sign_hash(bytes.fromhex(cosignature_hash[2:])).signature

encoded_cosigned_order, _ = encoder.encode_order(
    order_info,
    dutch_input,
    dutch_outputs,
    cosigner_data,
    cosignature,
)

assert encoder.recover_cosigner(
    order_info, dutch_input, dutch_outputs, cosigner_data, cosignature
) == cosigner_address
```

### How to resolve a V2 Dutch Order
You can resolve the order locally:
```python
from uniswapx_sdk.resolver import resolve_v2_dutch_order

resolved_order = resolve_v2_dutch_order(
    dutch_input,
    dutch_outputs,
    cosigner_data,
    timestamp=block_timestamp,
    filler=filler_address,  # optional, used for the exclusivity override
)
```
`resolved_order` contains the decayed input and output amounts, with cosigner overrides and exclusivity override applied. This is a local pricing calculation only; it does not validate the order.

You can also quote the order on-chain with the OrderQuoter:
```python
from uniswapx_sdk.resolver import OrderResolver

resolver = await OrderResolver.create(rpc_endpoint="https://...")
resolved_order = await resolver.resolve(encoded_cosigned_order, signed_message.signature)
await resolver.close()
```

### How to decode a V2 Dutch Order
```python
from uniswapx_sdk.decoder import V2DutchOrderDecoder

decoder = V2DutchOrderDecoder()
decoded_order = decoder.decode(encoded_cosigned_order)
```

### How to fill a V2 Dutch Order
```python
encoded_input = V2DutchOrderEncoder.encode_execute(encoded_cosigned_order, signed_message.signature)
```
Then include `encoded_input` in the transaction you sign and send to the V2 Dutch Order Reactor (`0x00000011F84B9aa48e5f8aA8B9897600006289Be` on Ethereum mainnet).

### How to encode a V3 Dutch Order (Unichain)
First, import the V3 classes:
```python
from uniswapx_sdk.encoder import (
    V3DutchOrderEncoder,
    get_nonce,
)
from uniswapx_sdk.types import (
    NonlinearDutchDecay,
    V3CosignerData,
    V3DutchOrderInfo,
    V3DutchOrderInput,
    V3DutchOrderOutput,
)
```

Then instantiate the order:
```python
order_info = V3DutchOrderInfo(
    swapper="0x...",  # your account address
    nonce=get_nonce(),
    deadline=deadline,  # Unix timestamp after which the order won't be valid anymore.
    cosigner=cosigner_address,  # the trusted cosigner address
    starting_base_fee=starting_base_fee,  # block base fee used for the gas adjustment
    # reactor defaults to the Unichain V3 Dutch Order Reactor
)

dutch_input = V3DutchOrderInput(
    token=in_token_address,
    start_amount=start_amount_in_wei,
    curve=NonlinearDutchDecay(relative_blocks, relative_amounts),
    max_amount=max_amount_in_wei,
    adjustment_per_gwei_base_fee=adjustment_per_gwei_base_fee,
)

dutch_outputs = (
    V3DutchOrderOutput(
        token=out_token_address,  # or '0x0000000000000000000000000000000000000000' for native coin
        start_amount=start_amount_in_wei,
        curve=NonlinearDutchDecay(relative_blocks, relative_amounts),
        recipient=recipient_address,
        min_amount=min_amount_in_wei,
        adjustment_per_gwei_base_fee=adjustment_per_gwei_base_fee,
    ),
)
```
`relative_blocks` is a sequence of up to 16 block offsets (packed as uint16), and `relative_amounts` is the signed change from `start_amount` at each point. For outputs, positive relative amounts decrease the output over time; for inputs, negative relative amounts increase the input over time.

Encode the unsigned order and sign the Permit2 witness message:
```python
encoder = V3DutchOrderEncoder(chain_id)
encoded_order, signable_message = encoder.encode_order(order_info, dutch_input, dutch_outputs)
signed_message = your_account.sign_message(signable_message)
```

You can also retrieve the EIP-712 data and recover the swapper:
```python
permit_data = encoder.permit_data(order_info, dutch_input, dutch_outputs)
swapper = encoder.get_signer(order_info, dutch_input, dutch_outputs, signed_message.signature)
```

### How to cosign a V3 Dutch Order
The cosigner fills the auction parameters and signs them:
```python
cosigner_data = V3CosignerData(
    decay_start_block=decay_start_block,
    exclusive_filler=exclusive_filler_address,  # or '0x0000000000000000000000000000000000000000'
    exclusivity_override_bps=override_bps,
    input_override=input_override,  # 0 for no override
    output_overrides=(output_override,),  # one value per output, 0 for no override
)

order_hash = encoder.order_hash(order_info, dutch_input, dutch_outputs)
cosignature_hash = encoder.cosignature_hash(order_info, dutch_input, dutch_outputs, cosigner_data)
# The cosigner signs the raw 32-byte digest (no EIP-191 prefix), matching the V3 reactor.
cosignature = cosigner_account.unsafe_sign_hash(bytes.fromhex(cosignature_hash[2:])).signature

encoded_cosigned_order, _ = encoder.encode_order(
    order_info,
    dutch_input,
    dutch_outputs,
    cosigner_data,
    cosignature,
)

assert encoder.recover_cosigner(
    order_info, dutch_input, dutch_outputs, cosigner_data, cosignature
) == cosigner_address
```

### How to resolve a V3 Dutch Order
You can resolve the order locally:
```python
from uniswapx_sdk.resolver import resolve_v3_dutch_order

resolved_order = resolve_v3_dutch_order(
    order_info,
    dutch_input,
    dutch_outputs,
    cosigner_data,
    current_block=block_number,
    filler=filler_address,  # optional, used for the exclusivity override
    block_base_fee=block_base_fee,  # required if a gas adjustment is set
)
```
`resolved_order` contains the decayed input and output amounts, with cosigner overrides, gas adjustment, and exclusivity override applied. This is a local pricing calculation only; it does not validate the order.

You can also quote the order on-chain with the OrderQuoter:
```python
from uniswapx_sdk.resolver import OrderResolver

resolver = await OrderResolver.create(rpc_endpoint="https://...")
resolved_order = await resolver.resolve(encoded_cosigned_order, signed_message.signature)
await resolver.close()
```

### How to decode a V3 Dutch Order
```python
from uniswapx_sdk.decoder import V3DutchOrderDecoder

decoder = V3DutchOrderDecoder()
decoded_order = decoder.decode(encoded_cosigned_order)
```

### How to fill a V3 Dutch Order
```python
encoded_input = V3DutchOrderEncoder.encode_execute(encoded_cosigned_order, signed_message.signature)
```
Then include `encoded_input` in the transaction you sign and send to the V3 Dutch Order Reactor (`0x000000005aF66799D1a6317714D66800f9CA1406` on Unichain).

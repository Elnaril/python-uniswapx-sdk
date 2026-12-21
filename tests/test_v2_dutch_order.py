from eth_account import Account
from eth_keys import keys
from eth_utils.crypto import keccak
import pytest

from uniswapx_sdk.constants import v2_dutch_order_reactor_address
from uniswapx_sdk.decoder import V2DutchOrderDecoder
from uniswapx_sdk.encoder import V2DutchOrderEncoder
from uniswapx_sdk.resolver import (
    get_decayed_amount,
    resolve_v2_dutch_order,
)
from uniswapx_sdk.types import (
    CosignerData,
    V2DutchOrderInfo,
    V2DutchOrderInput,
    V2DutchOrderOutput,
)


SWAPPER = Account.from_key(keccak(text="moo"))
COSIGNER_KEY = keys.PrivateKey(keccak(text="cosigner"))
COSIGNER = COSIGNER_KEY.public_key.to_checksum_address()
TOKEN_IN = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
TOKEN_OUT = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"

order_info = V2DutchOrderInfo(
    swapper=SWAPPER.address,
    nonce=10,
    deadline=1704283964,
    cosigner=COSIGNER,
)
dutch_input = V2DutchOrderInput(TOKEN_IN, 1000000, 1000000)
dutch_outputs = (V2DutchOrderOutput(TOKEN_OUT, 1000000, 900000, SWAPPER.address),)
cosigner_data = CosignerData(1704283832, 1704283952, ZERO_ADDRESS, 0, 0, (0,))
expected_order_hash = "0x5e8a7f43b255e62633debf437031083bf9776da0a83a5aa8f81e9b6878eedfd9"
expected_cosignature_hash = "0x448ad6485ab9161a3af2bbba86007aba542f2f0078f1a5154928b3db8bcc0178"
expected_cosignature = bytes.fromhex(
    "850dfa2ba043125413ee23936059036c029bcfc212d5d27671185e136567eb5e"
    "6deb92232245fe1cb2e82c8127a60e408a1da39caf05e44892e271e2aefc009b01"
)


def test_v2_default_reactor():
    assert order_info.reactor == v2_dutch_order_reactor_address


def test_v2_order_hash_and_cosignature_hash():
    encoder = V2DutchOrderEncoder(1)
    assert encoder.order_hash(order_info, dutch_input, dutch_outputs) == expected_order_hash
    assert encoder.cosignature_hash(order_info, dutch_input, dutch_outputs, cosigner_data) == expected_cosignature_hash


def test_v2_encode_decode_round_trip():
    encoder = V2DutchOrderEncoder(1)
    encoded_order, _ = encoder.encode_order(
        order_info,
        dutch_input,
        dutch_outputs,
        cosigner_data,
        expected_cosignature,
    )
    decoded_order = V2DutchOrderDecoder().decode(encoded_order)
    expected_decoded_order = (
        (
            (
                "0x00000011f84b9aa48e5f8aa8b9897600006289be",
                "0xcd7328a5d376d5530f054eaf0b9d235a4fd36059",
                10,
                1704283964,
                "0x0000000000000000000000000000000000000000",
                b"",
            ),
            "0xa02238d882bd542b8f44a932e1931c794b447f05",
            ("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", 1000000, 1000000),
            (
                (
                    "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
                    1000000,
                    900000,
                    "0xcd7328a5d376d5530f054eaf0b9d235a4fd36059",
                ),
            ),
            (1704283832, 1704283952, "0x0000000000000000000000000000000000000000", 0, 0, (0,)),
            expected_cosignature,
        ),
    )
    assert decoded_order == expected_decoded_order


def test_v2_permit_data_and_encode_cosigned_order():
    encoder = V2DutchOrderEncoder(1)
    permit_data = encoder.permit_data(order_info, dutch_input, dutch_outputs)
    assert permit_data["domain"]["chainId"] == 1
    assert permit_data["values"]["witness"]["cosigner"] == COSIGNER
    encoded_order, _ = encoder.encode_order(
        order_info, dutch_input, dutch_outputs, cosigner_data, expected_cosignature
    )
    assert V2DutchOrderDecoder().decode(encoded_order)[0][5] == expected_cosignature


def test_v2_encode_unsigned_order():
    encoder = V2DutchOrderEncoder(1)
    encoded_order, _ = encoder.encode_order(order_info, dutch_input, dutch_outputs)
    decoded_order = V2DutchOrderDecoder().decode(encoded_order)
    assert decoded_order[0][4] == (0, 0, "0x0000000000000000000000000000000000000000", 0, 0, (0,))
    assert decoded_order[0][5] == b""


def test_v2_get_signer():
    encoder = V2DutchOrderEncoder(1)
    _, signable_message = encoder.encode_order(order_info, dutch_input, dutch_outputs)
    signed_message = SWAPPER.sign_message(signable_message)
    assert encoder.get_signer(order_info, dutch_input, dutch_outputs, signed_message.signature) == SWAPPER.address


def test_v2_recover_cosigner():
    encoder = V2DutchOrderEncoder(1)
    digest = bytes.fromhex(encoder.cosignature_hash(order_info, dutch_input, dutch_outputs, cosigner_data)[2:])
    cosignature = COSIGNER_KEY.sign_msg_hash(digest).to_bytes()
    assert encoder.recover_cosigner(order_info, dutch_input, dutch_outputs, cosigner_data, cosignature) == COSIGNER
    # Standard Ethereum signatures use v in {27, 28}
    cosignature_v27 = cosignature[:64] + bytes([cosignature[64] + 27])
    assert encoder.recover_cosigner(
        order_info, dutch_input, dutch_outputs, cosigner_data, cosignature_v27
    ) == COSIGNER


def test_v2_resolve():
    assert resolve_v2_dutch_order(dutch_input, dutch_outputs, cosigner_data, 1704283831) == {
        "input": {"token": TOKEN_IN, "amount": 1000000},
        "outputs": [{"token": TOKEN_OUT, "amount": 1000000}],
    }
    assert resolve_v2_dutch_order(dutch_input, dutch_outputs, cosigner_data, 1704283892) == {
        "input": {"token": TOKEN_IN, "amount": 1000000},
        "outputs": [{"token": TOKEN_OUT, "amount": 950000}],
    }
    assert resolve_v2_dutch_order(dutch_input, dutch_outputs, cosigner_data, 1704283952) == {
        "input": {"token": TOKEN_IN, "amount": 1000000},
        "outputs": [{"token": TOKEN_OUT, "amount": 900000}],
    }
    assert resolve_v2_dutch_order(dutch_input, dutch_outputs, cosigner_data, 1704283953) == {
        "input": {"token": TOKEN_IN, "amount": 1000000},
        "outputs": [{"token": TOKEN_OUT, "amount": 900000}],
    }


def test_v2_resolve_with_cosigner_overrides():
    overridden_cosigner_data = CosignerData(1704283832, 1704283952, ZERO_ADDRESS, 0, 900000, (1100000,))
    assert resolve_v2_dutch_order(dutch_input, dutch_outputs, overridden_cosigner_data, 1704283831) == {
        "input": {"token": TOKEN_IN, "amount": 900000},
        "outputs": [{"token": TOKEN_OUT, "amount": 1100000}],
    }
    assert resolve_v2_dutch_order(dutch_input, dutch_outputs, overridden_cosigner_data, 1704283892) == {
        "input": {"token": TOKEN_IN, "amount": 950000},
        "outputs": [{"token": TOKEN_OUT, "amount": 1000000}],
    }


def test_v2_resolve_with_exclusivity():
    exclusive_filler = "0x0000000000000000000000000000000000000001"
    exclusive_cosigner_data = CosignerData(1704283832, 1704283952, exclusive_filler, 100, 0, (0,))
    assert resolve_v2_dutch_order(
        dutch_input, dutch_outputs, exclusive_cosigner_data, 1704283831, filler=exclusive_filler
    ) == {
        "input": {"token": TOKEN_IN, "amount": 1000000},
        "outputs": [{"token": TOKEN_OUT, "amount": 1000000}],
    }
    assert resolve_v2_dutch_order(
        dutch_input, dutch_outputs, exclusive_cosigner_data, 1704283831, filler=SWAPPER.address
    ) == {
        "input": {"token": TOKEN_IN, "amount": 1000000},
        "outputs": [{"token": TOKEN_OUT, "amount": 1010000}],
    }
    assert resolve_v2_dutch_order(
        dutch_input, dutch_outputs, exclusive_cosigner_data, 1704283832, filler=SWAPPER.address
    ) == {
        "input": {"token": TOKEN_IN, "amount": 1000000},
        "outputs": [{"token": TOKEN_OUT, "amount": 1010000}],
    }
    assert resolve_v2_dutch_order(
        dutch_input, dutch_outputs, exclusive_cosigner_data, 1704283833, filler=SWAPPER.address
    ) == {
        "input": {"token": TOKEN_IN, "amount": 1000000},
        "outputs": [{"token": TOKEN_OUT, "amount": 999167}],
    }


def test_v2_resolve_strict_exclusivity():
    exclusive_filler = "0x0000000000000000000000000000000000000001"
    strict_cosigner_data = CosignerData(1704283832, 1704283952, exclusive_filler, 0, 0, (0,))
    with pytest.raises(ValueError, match="NoExclusiveOverride"):
        resolve_v2_dutch_order(
            dutch_input, dutch_outputs, strict_cosigner_data, 1704283831, filler=SWAPPER.address
        )


def test_v2_resolve_invalid_cosigner_overrides():
    with pytest.raises(ValueError, match="InvalidCosignerInput"):
        resolve_v2_dutch_order(
            dutch_input,
            dutch_outputs,
            CosignerData(1704283832, 1704283952, ZERO_ADDRESS, 0, 1000001, (0,)),
            1704283831,
        )
    with pytest.raises(ValueError, match="InvalidCosignerOutput"):
        resolve_v2_dutch_order(
            dutch_input,
            dutch_outputs,
            CosignerData(1704283832, 1704283952, ZERO_ADDRESS, 0, 0, (0, 0)),
            1704283831,
        )
    with pytest.raises(ValueError, match="InvalidCosignerOutput"):
        resolve_v2_dutch_order(
            dutch_input,
            dutch_outputs,
            CosignerData(1704283832, 1704283952, ZERO_ADDRESS, 0, 0, (999999,)),
            1704283831,
        )


def test_get_decayed_amount():
    assert get_decayed_amount(1000, 900, 100, 200, 99) == 1000
    assert get_decayed_amount(1000, 900, 100, 200, 100) == 1000
    assert get_decayed_amount(1000, 900, 100, 200, 150) == 950
    assert get_decayed_amount(1000, 900, 100, 200, 200) == 900
    assert get_decayed_amount(1000, 900, 100, 200, 201) == 900
    assert get_decayed_amount(900, 1000, 100, 200, 150) == 950

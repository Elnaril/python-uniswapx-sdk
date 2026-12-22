from eth_account import Account
from eth_keys import keys
from eth_utils.conversions import to_hex
from eth_utils.crypto import keccak
import pytest

from uniswapx_sdk.constants import v3_dutch_order_reactor_address
from uniswapx_sdk.decoder import V3DutchOrderDecoder
from uniswapx_sdk.encoder import (
    decode_relative_blocks,
    encode_relative_blocks,
    V3DutchOrderEncoder,
)
from uniswapx_sdk.types import (
    NonlinearDutchDecay,
    V3CosignerData,
    V3DutchOrderInfo,
    V3DutchOrderInput,
    V3DutchOrderOutput,
)


SWAPPER = Account.from_key(keccak(text="moo"))
COSIGNER_KEY = keys.PrivateKey(keccak(text="cosigner"))
COSIGNER = COSIGNER_KEY.public_key.to_checksum_address()
TOKEN_IN = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
TOKEN_OUT = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"

order_info = V3DutchOrderInfo(
    swapper=SWAPPER.address,
    nonce=21,
    deadline=1725380823,
    cosigner=COSIGNER,
    starting_base_fee=0,
)
dutch_input = V3DutchOrderInput(
    token=TOKEN_IN,
    start_amount=2121000,
    curve=NonlinearDutchDecay((1, 2, 3, 4), (-1, -2, -3, -4)),
    max_amount=2121004,
    adjustment_per_gwei_base_fee=0,
)
dutch_outputs = (
    V3DutchOrderOutput(
        token=TOKEN_OUT,
        start_amount=2121000,
        curve=NonlinearDutchDecay((1, 2, 3, 4), (1, 2, 3, 4)),
        recipient=SWAPPER.address,
        min_amount=2120996,
        adjustment_per_gwei_base_fee=0,
    ),
)
cosigner_data = V3CosignerData(20671221, ZERO_ADDRESS, 0, 0, (0,))
expected_order_hash = "0x254bfc5fcd0c9070a62f7e347e11ebaec949d00d4e6a6512b5d2a113b96a4cdc"
expected_cosignature_hash = "0x7f2ddedfe83a770ea5b5efd93d5bca02e0e1ff6651989ab0ea7fe6529642dbd0"
expected_cosignature = bytes.fromhex(
    "ef761bac60ec5ff27bc41f8dd8d8fb79afa4eb2569a68a0e8ea3ad15121e7725"
    "48f33e363134477455169500432f8ec63989aa6df91e981b9910df3275e21d4100"
)

# Real V3 Dutch order on Unichain (chainId 130)
real_v3_encoded_order = "0x000000000000000000000000000000000000000000000000000000000000002000000000000000000000000000000000000000000000000000000000000000e00000000000000000000000004449cd34d1eb1fedcf02a1be3834ffde8e6a6180000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001c000000000000000000000000000000000000000000000000000000000000002e000000000000000000000000000000000000000000000000000000000000004600000000000000000000000000000000000000000000000000000000000000540000000000000000000000000000000005af66799d1a6317714d66800f9ca1406000000000000000000000000a2b9f1bca41aa0e271e9093ac56cc6ffe83626cf843af80c5369ab5db988da4764f48a9324af7e7301009951e71c2d37ef51f901000000000000000000000000000000000000000000000000000000006b2647bb000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000000000000000000000000000000000009151434b16b9763660705744891fa906f660ecc50000000000000000000000000000000000000000000000000000000005a1606000000000000000000000000000000000000000000000000000000000000000a00000000000000000000000000000000000000000000000000000000005a1606000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000008000000000000000000000000000000000000000000000000000000000000004000000000000000000000000000000000000000000000000000000000000000010000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000000000000000000000200000000000000000000000008f187aa05619a017077f5308904739877ce9ea21000000000000000000000000000000000000000000000001255f4ecafda476c200000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000a2b9f1bca41aa0e271e9093ac56cc6ffe83626cf0000000000000000000000000000000000000000000000011e09b99f8419f3ca00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000008000000000000000000000000000000000000000000000000000000000000004000000000000000000000000000000000000000000000000000000000000000010000000000000000000000000000000000000000000000000755952b798a82f80000000000000000000000000000000000000000000000000000000003fd26d100000000000000000000000088888888ca9b6031f6e69f10712093bdfc9ebb290000000000000000000000000000000000000000000000000000000000000019000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000a0000000000000000000000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000000126033320605f78140000000000000000000000000000000000000000000000000000000000000041c4713efcbdf3a2774abe6437f09d9e889118b7f1f8089b31f73802d2ab3e0e4757553b54c3a1bda3c5461dcd23b33bb8f21b9e1427ab7d3301387e7097fe7f131b00000000000000000000000000000000000000000000000000000000000000"  # noqa
real_v3_order_hash = "0x717e86dcb29a97c647664073b5cb03d0fb43d12b1af600802ede1a96f20c4a79"
real_v3_cosigner = "0x4449Cd34d1eb1FEDCF02A1Be3834FfDe8E6A6180"


def test_v3_default_reactor():
    assert order_info.reactor == v3_dutch_order_reactor_address


def test_v3_order_hash_and_cosignature_hash():
    encoder = V3DutchOrderEncoder(130)
    assert encoder.order_hash(order_info, dutch_input, dutch_outputs) == expected_order_hash
    assert encoder.cosignature_hash(order_info, dutch_input, dutch_outputs, cosigner_data) == expected_cosignature_hash


def test_v3_encode_decode_round_trip():
    encoder = V3DutchOrderEncoder(130)
    encoded_order, _ = encoder.encode_order(
        order_info,
        dutch_input,
        dutch_outputs,
        cosigner_data,
        expected_cosignature,
    )
    decoded_order = V3DutchOrderDecoder().decode(encoded_order)
    expected_decoded_order = (
        (
            (
                "0x000000005af66799d1a6317714d66800f9ca1406",
                "0xcd7328a5d376d5530f054eaf0b9d235a4fd36059",
                21,
                1725380823,
                "0x0000000000000000000000000000000000000000",
                b"",
            ),
            "0xa02238d882bd542b8f44a932e1931c794b447f05",
            0,
            (
                "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
                2121000,
                (0x0004000300020001, (-1, -2, -3, -4)),
                2121004,
                0,
            ),
            (
                (
                    "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
                    2121000,
                    (0x0004000300020001, (1, 2, 3, 4)),
                    "0xcd7328a5d376d5530f054eaf0b9d235a4fd36059",
                    2120996,
                    0,
                ),
            ),
            (20671221, "0x0000000000000000000000000000000000000000", 0, 0, (0,)),
            expected_cosignature,
        ),
    )
    assert decoded_order == expected_decoded_order


def test_v3_permit_data_and_encode_cosigned_order():
    encoder = V3DutchOrderEncoder(130)
    permit_data = encoder.permit_data(order_info, dutch_input, dutch_outputs)
    assert permit_data["domain"]["chainId"] == 130
    assert permit_data["values"]["witness"]["cosigner"] == COSIGNER
    assert permit_data["values"]["witness"]["startingBaseFee"] == 0
    assert permit_data["values"]["witness"]["baseInput"]["curve"]["relativeBlocks"] == 0x0004000300020001
    assert permit_data["values"]["witness"]["baseOutputs"][0]["curve"]["relativeAmounts"] == [1, 2, 3, 4]
    encoded_order, _ = encoder.encode_order(
        order_info, dutch_input, dutch_outputs, cosigner_data, expected_cosignature
    )
    assert V3DutchOrderDecoder().decode(encoded_order)[0][6] == expected_cosignature


def test_v3_encode_unsigned_order():
    encoder = V3DutchOrderEncoder(130)
    encoded_order, _ = encoder.encode_order(order_info, dutch_input, dutch_outputs)
    decoded_order = V3DutchOrderDecoder().decode(encoded_order)
    assert decoded_order[0][5] == (0, "0x0000000000000000000000000000000000000000", 0, 0, (0,))
    assert decoded_order[0][6] == b""


def test_v3_get_signer():
    encoder = V3DutchOrderEncoder(130)
    _, signable_message = encoder.encode_order(order_info, dutch_input, dutch_outputs)
    signed_message = SWAPPER.sign_message(signable_message)
    assert encoder.get_signer(order_info, dutch_input, dutch_outputs, signed_message.signature) == SWAPPER.address
    assert encoder.get_signer(
        order_info, dutch_input, dutch_outputs, to_hex(signed_message.signature)
    ) == SWAPPER.address


def test_v3_recover_cosigner():
    encoder = V3DutchOrderEncoder(130)
    digest = bytes.fromhex(encoder.cosignature_hash(order_info, dutch_input, dutch_outputs, cosigner_data)[2:])
    cosignature = COSIGNER_KEY.sign_msg_hash(digest).to_bytes()
    assert encoder.recover_cosigner(order_info, dutch_input, dutch_outputs, cosigner_data, cosignature) == COSIGNER
    # Standard Ethereum signatures use v in {27, 28}
    cosignature_v27 = cosignature[:64] + bytes([cosignature[64] + 27])
    assert encoder.recover_cosigner(
        order_info, dutch_input, dutch_outputs, cosigner_data, cosignature_v27
    ) == COSIGNER


def test_v3_relative_blocks_packing():
    assert encode_relative_blocks((1, 2, 3, 4)) == 0x0004000300020001
    assert decode_relative_blocks(0x0004000300020001, 4) == (1, 2, 3, 4)
    assert encode_relative_blocks((65535,)) == 65535
    with pytest.raises(ValueError, match="out of uint16 range"):
        encode_relative_blocks((65536,))
    relative_blocks = tuple((i + 1) * 4 for i in range(16))
    packed = encode_relative_blocks(relative_blocks)
    assert decode_relative_blocks(packed, len(relative_blocks)) == relative_blocks


def decode_real_v3_order():
    decoded_order = V3DutchOrderDecoder().decode(real_v3_encoded_order)[0]
    decoded_info = decoded_order[0]
    decoded_input = decoded_order[3]
    decoded_outputs = decoded_order[4]
    decoded_cosigner_data = decoded_order[5]
    real_order_info = V3DutchOrderInfo(
        reactor=decoded_info[0],
        swapper=decoded_info[1],
        nonce=decoded_info[2],
        deadline=decoded_info[3],
        validation_callback=decoded_info[4],
        validation_data=decoded_info[5],
        cosigner=decoded_order[1],
        starting_base_fee=decoded_order[2],
    )
    real_dutch_input = V3DutchOrderInput(
        token=decoded_input[0],
        start_amount=decoded_input[1],
        curve=NonlinearDutchDecay(
            decode_relative_blocks(decoded_input[2][0], len(decoded_input[2][1])),
            decoded_input[2][1],
        ),
        max_amount=decoded_input[3],
        adjustment_per_gwei_base_fee=decoded_input[4],
    )
    real_dutch_outputs = tuple(
        V3DutchOrderOutput(
            token=output[0],
            start_amount=output[1],
            curve=NonlinearDutchDecay(
                decode_relative_blocks(output[2][0], len(output[2][1])),
                output[2][1],
            ),
            recipient=output[3],
            min_amount=output[4],
            adjustment_per_gwei_base_fee=output[5],
        )
        for output in decoded_outputs
    )
    real_cosigner_data = V3CosignerData(
        decay_start_block=decoded_cosigner_data[0],
        exclusive_filler=decoded_cosigner_data[1],
        exclusivity_override_bps=decoded_cosigner_data[2],
        input_override=decoded_cosigner_data[3],
        output_overrides=decoded_cosigner_data[4],
    )
    return real_order_info, real_dutch_input, real_dutch_outputs, real_cosigner_data, decoded_order[6]


def test_v3_real_order_hash_and_cosigner():
    real_order_info, real_dutch_input, real_dutch_outputs, real_cosigner_data, cosignature = decode_real_v3_order()
    encoder = V3DutchOrderEncoder(130)
    assert encoder.order_hash(real_order_info, real_dutch_input, real_dutch_outputs) == real_v3_order_hash
    assert encoder.recover_cosigner(
        real_order_info,
        real_dutch_input,
        real_dutch_outputs,
        real_cosigner_data,
        cosignature,
    ) == real_v3_cosigner
    assert to_hex(cosignature) == "0xc4713efcbdf3a2774abe6437f09d9e889118b7f1f8089b31f73802d2ab3e0e4757553b54c3a1bda3c5461dcd23b33bb8f21b9e1427ab7d3301387e7097fe7f131b"  # noqa

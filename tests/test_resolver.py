import os
from unittest.mock import MagicMock

from eth_typing.encoding import HexStr
from eth_utils.conversions import to_bytes
import pytest
from web3 import AsyncWeb3
from web3.exceptions import (
    ContractCustomError,
    ContractLogicError,
)

from tests.test_v1_codec import (
    decay_time_1,
    dutch_input_1,
    dutch_outputs_1,
    exclusive_filler_1,
    order_1,
    order_info_1,
)
from tests.test_v2_codec import (
    cosigner_data,
    dutch_input,
    dutch_outputs,
    SWAPPER,
    TOKEN_IN,
    TOKEN_OUT,
    ZERO_ADDRESS,
)
from tests.test_v3_codec import cosigner_data as v3_cosigner_data
from tests.test_v3_codec import decode_real_v3_order
from tests.test_v3_codec import dutch_input as v3_dutch_input
from tests.test_v3_codec import dutch_outputs as v3_dutch_outputs
from tests.test_v3_codec import order_info as v3_order_info
from uniswapx_sdk.constants import order_quoter_address
from uniswapx_sdk.exceptions import (
    ExclusivityPeriodError,
    InvalidOrderFieldsError,
    order_validation_exceptions,
    ValidationFailedError,
)
from uniswapx_sdk.resolver import (
    get_decayed_amount,
    OrderResolver,
    resolve_exclusive_dutch_order,
    resolve_v2_dutch_order,
    resolve_v3_dutch_order,
)
from uniswapx_sdk.types import (
    CosignerData,
    DecayTime,
    ExclusiveDutchOrderInfo,
    ExclusiveDutchOrderInput,
    ExclusiveDutchOrderOutput,
    ExclusiveFiller,
    NonlinearDutchDecay,
    V3CosignerData,
    V3DutchOrderInfo,
    V3DutchOrderInput,
    V3DutchOrderOutput,
)


# OrderQuoter deployed at the historical blocks used by the test vectors below.
historical_order_quoter_address = AsyncWeb3.to_checksum_address("0x54539967a06Fc0E3C3ED0ee320Eb67362D13C5fF")


# V1 Dutch order: USDT -> WETH (expired at block 18868691)
encoded_order_1 = HexStr("0x0000000000000000000000000000000000000000000000000000000000000020000000000000000000000000000000000000000000000000000000000000012000000000000000000000000000000000000000000000000000000000658809c90000000000000000000000000000000000000000000000000000000065880a050000000000000000000000002008b6c3d07b061a84f790c035c2f6dc11a0be700000000000000000000000000000000000000000000000000000000000000064000000000000000000000000dac17f958d2ee523a2206206994597c13d831ec7000000000000000000000000000000000000000000000000000000006c5274a2000000000000000000000000000000000000000000000000000000006c5274a200000000000000000000000000000000000000000000000000000000000002000000000000000000000000006000da47483062a0d734ba3dc7576ce6a0b645c4000000000000000000000000033f50fdfce0dfb6aadbca89221d002b003436dd046832f6e4287ab217c8b0c0301573edcef40afca419cc0b9902b6cea83219000000000000000000000000000000000000000000000000000000000065880a11000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000002000000000000000000000000c02aaa39b223fe8d0a0e5c4f27ead9083c756cc20000000000000000000000000000000000000000000000000af7af81daf163570000000000000000000000000000000000000000000000000ace07c1c27dfa28000000000000000000000000033f50fdfce0dfb6aadbca89221d002b003436dd000000000000000000000000c02aaa39b223fe8d0a0e5c4f27ead9083c756cc2000000000000000000000000000000000000000000000000000437c55ad5296d000000000000000000000000000000000000000000000000000427c052b845fb00000000000000000000000037a8f295612602f2774d331e562be9e61b83a327")  # noqa
signature_1 = HexStr("0x39c849e3ddfe618036330549c61cbd232dcbfac040fc734ba7903c2019bba5763f4bca563210f4c55b83ccf114a77dd880a5b5de08428e4800633bf1753216751b")  # noqa

# V1 Dutch order: WETH -> USDC (valid at block 18868690)
encoded_order_2 = HexStr("0x0000000000000000000000000000000000000000000000000000000000000020000000000000000000000000000000000000000000000000000000000000012000000000000000000000000000000000000000000000000000000000658a8f6600000000000000000000000000000000000000000000000000000000658a8fa200000000000000000000000091afe96ed862cb3a2df3a9f93d118189a06373270000000000000000000000000000000000000000000000000000000000000064000000000000000000000000c02aaa39b223fe8d0a0e5c4f27ead9083c756cc200000000000000000000000000000000000000000000000029a2241af62c000000000000000000000000000000000000000000000000000029a2241af62c000000000000000000000000000000000000000000000000000000000000000002000000000000000000000000006000da47483062a0d734ba3dc7576ce6a0b645c40000000000000000000000005b50cbaaaa89c040bd4aa114cda7dfd85f8c2528046832cd60a4376530138a7fbb7169903d3002535ecba46a9f182e695bda6a0000000000000000000000000000000000000000000000000000000000658a8fae000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000002000000000000000000000000a0b86991c6218b36c1d19d4a2e9eb0ce3606eb48000000000000000000000000000000000000000000000000000000018ebc726c000000000000000000000000000000000000000000000000000000018c16b6290000000000000000000000005b50cbaaaa89c040bd4aa114cda7dfd85f8c2528000000000000000000000000a0b86991c6218b36c1d19d4a2e9eb0ce3606eb48000000000000000000000000000000000000000000000000000000000099583d000000000000000000000000000000000000000000000000000000000098539900000000000000000000000027213e28d7fda5c57fe9e5dd923818dbccf71c47")  # noqa
signature_2 = HexStr("0xa17abf7ccdb9e23aba09e182df23cc07fe1e8fea9fe4db606fc673bfebf6e0cf4f133ca03996730dfa31a272359d267318ba424a7615972be3f62faf46df15141c")  # noqa
resolved_order_2 = (('0x6000da47483062A0D734Ba3dc7576Ce6A0B645C4', '0x5B50CBAaaa89c040bD4Aa114cdA7dfd85f8C2528', 1993354113353958521630686347068058033222319641616315893150254404554163120640, 1703579566, '0x0000000000000000000000000000000000000000', b''), ('0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2', 3000000000000000000, 3000000000000000000), [('0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48', 6756578848, '0x5B50CBAaaa89c040bD4Aa114cdA7dfd85f8C2528'), ('0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48', 10150092, '0x27213E28D7fDA5c57Fe9e5dD923818DBCcf71c47')], b'\xa1z\xbf|\xcd\xb9\xe2:\xba\t\xe1\x82\xdf#\xcc\x07\xfe\x1e\x8f\xea\x9f\xe4\xdb`o\xc6s\xbf\xeb\xf6\xe0\xcfO\x13<\xa09\x96s\r\xfa1\xa2r5\x9d&s\x18\xbaBJv\x15\x97+\xe3\xf6/\xafF\xdf\x15\x14\x1c', b'\xaddX\xd6`Q\n;C}`\x90\x92\xc4WHX\x16\xb2mP\xf5\xac\x9c\xad\x04\xfb}1\xca\xe9\xc5')  # noqa

# V1 Dutch order: LINK -> USDT (swapper does not have enough approved LINK)
encoded_order_3 = HexStr("0x0000000000000000000000000000000000000000000000000000000000000020000000000000000000000000000000000000000000000000000000000000012000000000000000000000000000000000000000000000000000000000658af6a700000000000000000000000000000000000000000000000000000000658af6e3000000000000000000000000d198fbe60c49d4789525fc54567447518c7d2a110000000000000000000000000000000000000000000000000000000000000064000000000000000000000000514910771af9ca656af840dff83e8264ecf986ca0000000000000000000000000000000000000000000000062030a54ce32400000000000000000000000000000000000000000000000000062030a54ce324000000000000000000000000000000000000000000000000000000000000000002000000000000000000000000006000da47483062a0d734ba3dc7576ce6a0b645c40000000000000000000000000d457fa1f10c51add527b1eff15613789dbb61dd0468328f46ed604513a2bd00587ef15775617978976265018ada7c9dbbb0d20000000000000000000000000000000000000000000000000000000000658af6ef000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001000000000000000000000000dac17f958d2ee523a2206206994597c13d831ec700000000000000000000000000000000000000000000000000000000656a53d80000000000000000000000000000000000000000000000000000000063eac4360000000000000000000000000d457fa1f10c51add527b1eff15613789dbb61dd")  # noqa
signature_3 = HexStr("0x3491fd41f0f3b23b2036e57941b1aef9bfaa8a6d550a4bb14860325db7f21cf6746b1c4fee79e87d46b9b30fa03a6d011250db7543bda9f7c321bcebc838190e1b")  # noqa


# V1 Dutch order: USDC -> ETH (invalid signature)
encoded_order_4 = HexStr("0x000000000000000000000000000000000000000000000000000000000000002000000000000000000000000000000000000000000000000000000000000001200000000000000000000000000000000000000000000000000000000065954eb80000000000000000000000000000000000000000000000000000000065954f3000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000a0b86991c6218b36c1d19d4a2e9eb0ce3606eb4800000000000000000000000000000000000000000000000000000002ae49b28000000000000000000000000000000000000000000000000000000002ae49b28000000000000000000000000000000000000000000000000000000000000002000000000000000000000000006000da47483062a0d734ba3dc7576ce6a0b645c4000000000000000000000000cd7328a5d376d5530f054eaf0b9d235a4fd3605925aed6b1e8ad5304461149a8fff2764d1fde8b464674e1906c7c54465a94d7ef0000000000000000000000000000000000000000000000000000000065954f3c000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000200000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000004a58db7954ee462e000000000000000000000000000000000000000000000000472fd5af056923a0000000000000000000000000e7f525dd1bc6d748ae4d7f21d31e54741e05e1100000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001c9798bb28feb2000000000000000000000000000000000000000000000000001b607718e09f6500000000000000000000000037a8f295612602f2774d331e562be9e61b83a327")  # noqa
signature_4 = HexStr("0x04ff6b7dffc473ab3ad0d8635d1ce8fda152e3ef1786d66683edc84d49b5d0d072336c06dd04e17abd978a8737b78fbd7699694012c2378e8ffacad9b3ddde011c")  # noqa


# V2 Dutch order (filled at block 26664868). At block 26664867 the order is still open and the
# quoter is not the exclusive filler, so the resolved output includes the 1% exclusivity override.
encoded_order_v2 = HexStr("0x000000000000000000000000000000000000000000000000000000000000002000000000000000000000000000000000000000000000000000000000000001000000000000000000000000004449cd34d1eb1fedcf02a1be3834ffde8e6a6180000000000000000000000000a0b86991c6218b36c1d19d4a2e9eb0ce3606eb4800000000000000000000000000000000000000000000000000000002540be40000000000000000000000000000000000000000000000000000000002540be40000000000000000000000000000000000000000000000000000000000000001e00000000000000000000000000000000000000000000000000000000000000280000000000000000000000000000000000000000000000000000000000000038000000000000000000000000000000011f84b9aa48e5f8aa8b9897600006289be000000000000000000000000431537c0a477447ae3666569d59e5b57b0b22242550eb4aea256acc0a57eec4513f8b79888e75a70e52c56730aab3cc4eb8b3102000000000000000000000000000000000000000000000000000000006b268f07000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000010000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000589da7b9453c5ff9000000000000000000000000000000000000000000000000582c3a15c8bacb03000000000000000000000000431537c0a477447ae3666569d59e5b57b0b22242000000000000000000000000000000000000000000000000000000006b268e0b000000000000000000000000000000000000000000000000000000006b268e47000000000000000000000000225a38bc71102999dd13478bfabd7c4d53f2dc170000000000000000000000000000000000000000000000000000000000000064000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000000058d21fdec55cf8000000000000000000000000000000000000000000000000000000000000000041559ecf8a63dd92f924a90ccb7478f196c2b1e2d08c995303586a2f0f3e2b9445390a8ac22f36572ebb094ea31833bb663964c55912b5ade71cebc570a9a1b8a91b00000000000000000000000000000000000000000000000000000000000000")  # noqa
signature_v2 = HexStr("0xfecf2b68242cee4e6146948f1250f67ab39f4ac3c147f4a6d798500911232faa3d5fad44ddf12e867dfe2313b3153c135d97b5061d4dd754055286d1e83590881c")  # noqa
resolved_order_v2 = (('0x00000011F84B9aa48e5f8aA8B9897600006289Be', '0x431537c0a477447ae3666569d59E5b57b0b22242', 38472575010953929978933543254142111789152583566768026819091754025658243297538, 1797689095, '0x0000000000000000000000000000000000000000', b''), ('0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48', 10000000000, 10000000000), [('0x0000000000000000000000000000000000000000', 6464215192722314261, '0x431537c0a477447ae3666569d59E5b57b0b22242')], b'\xfe\xcf+h$,\xeeNaF\x94\x8f\x12P\xf6z\xb3\x9fJ\xc3\xc1G\xf4\xa6\xd7\x98P\t\x11#/\xaa=_\xadD\xdd\xf1.\x86}\xfe#\x13\xb3\x15<\x13]\x97\xb5\x06\x1dM\xd7T\x05R\x86\xd1\xe85\x90\x88\x1c', b'Y\xda\x1e\xa4\xea\x8f\xe9C\x8a\xd351|N\xab<<~\x9b0$zl\x81T\x1d\x07\xe9\x92|d]')  # noqa

# Same V2 order with a corrupted cosignature: the reactor reverts with InvalidCosignature().
encoded_order_v2_bad_cosignature = HexStr("0x000000000000000000000000000000000000000000000000000000000000002000000000000000000000000000000000000000000000000000000000000001000000000000000000000000004449cd34d1eb1fedcf02a1be3834ffde8e6a6180000000000000000000000000a0b86991c6218b36c1d19d4a2e9eb0ce3606eb4800000000000000000000000000000000000000000000000000000002540be40000000000000000000000000000000000000000000000000000000002540be40000000000000000000000000000000000000000000000000000000000000001e00000000000000000000000000000000000000000000000000000000000000280000000000000000000000000000000000000000000000000000000000000038000000000000000000000000000000011f84b9aa48e5f8aa8b9897600006289be000000000000000000000000431537c0a477447ae3666569d59e5b57b0b22242550eb4aea256acc0a57eec4513f8b79888e75a70e52c56730aab3cc4eb8b3102000000000000000000000000000000000000000000000000000000006b268f07000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000010000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000589da7b9453c5ff9000000000000000000000000000000000000000000000000582c3a15c8bacb03000000000000000000000000431537c0a477447ae3666569d59e5b57b0b22242000000000000000000000000000000000000000000000000000000006b268e0b000000000000000000000000000000000000000000000000000000006b268e47000000000000000000000000225a38bc71102999dd13478bfabd7c4d53f2dc170000000000000000000000000000000000000000000000000000000000000064000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000000058d21fdec55cf8000000000000000000000000000000000000000000000000000000000000000041aa9ecf8a63dd92f924a90ccb7478f196c2b1e2d08c995303586a2f0f3e2b9445390a8ac22f36572ebb094ea31833bb663964c55912b5ade71cebc570a9a1b8a91b00000000000000000000000000000000000000000000000000000000000000")  # noqa

# V2 Dutch order that expired without being filled (deadline 1797757812).
encoded_order_v2_expired = HexStr("0x000000000000000000000000000000000000000000000000000000000000002000000000000000000000000000000000000000000000000000000000000001000000000000000000000000004449cd34d1eb1fedcf02a1be3834ffde8e6a61800000000000000000000000006b175474e89094c44da98b954eedeac495271d0f000000000000000000000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000d3c21bcecceda100000000000000000000000000000000000000000000000000000000000000000001e00000000000000000000000000000000000000000000000000000000000000280000000000000000000000000000000000000000000000000000000000000038000000000000000000000000000000011f84b9aa48e5f8aa8b9897600006289be0000000000000000000000001b4695e45c9b9dab0bcbbcb459b08919d02c3235e1ee5b2d997fa1df3e3371caa53fcc215a2ddfe96b50cf58720c6bd7a8c67a73000000000000000000000000000000000000000000000000000000006b279b74000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000010000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000002386f26fc10000000000000000000000000000000000000000000000000000002386f26fc1000000000000000000000000000091e6ec79b60f42247c2a7057c3a2efdcd1d047e2000000000000000000000000000000000000000000000000000000006b279ac7000000000000000000000000000000000000000000000000000000006b279b0300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000064000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000041fb225643136bd73082533ca24a46b09ad40df95b3b2afb85dd00273d249f1c793e6815081a54493458bd347b24a386e8f9b1d6b7171ba7db4d261874271d4f711b00000000000000000000000000000000000000000000000000000000000000")  # noqa
signature_v2_expired = HexStr("0x426b342b792238fda76c3fd8620618f584f48b377083ec4185216f6a4b8afe49247f510fa053958788e81df35e57fc0b7e58db138a65893fb041d5c36de0dc871c")  # noqa


@pytest.mark.asyncio(loop_scope="session")
@pytest.mark.parametrize(
    "encoded_order, signature, block_number, expected_resolved_order, expected_exception_cause, quoter_address",
    (
        (encoded_order_1, signature_1, 18868691, None, "0x70f65caa", historical_order_quoter_address),
        (encoded_order_2, signature_2, 18868690, resolved_order_2, None, historical_order_quoter_address),
        (
            to_bytes(hexstr=encoded_order_2),
            to_bytes(hexstr=signature_2),
            18868690,
            resolved_order_2,
            None,
            historical_order_quoter_address,
        ),
        (encoded_order_2, signature_2, 18868691, resolved_order_2, "0x756688fe", historical_order_quoter_address),
        (
            encoded_order_3,
            signature_3,
            18870876,
            None,
            "TRANSFER_FROM_FAILED",
            historical_order_quoter_address,
        ),
        (encoded_order_4, signature_4, 18926739, None, "0x8baa579f", historical_order_quoter_address),
        (encoded_order_v2, signature_v2, 26664867, resolved_order_v2, None, order_quoter_address),
        (
            to_bytes(hexstr=encoded_order_v2),
            to_bytes(hexstr=signature_v2),
            26664867,
            resolved_order_v2,
            None,
            order_quoter_address,
        ),
        (encoded_order_v2, signature_v2, 26664868, None, "0x756688fe", order_quoter_address),
        (encoded_order_v2_bad_cosignature, signature_v2, 26664867, None, "0xd7815be1", order_quoter_address),
        (encoded_order_v2_expired, signature_v2_expired, 26670605, None, "0xcd21db4f", order_quoter_address),
    )
)
async def test_resolver(
        encoded_order,
        signature,
        block_number,
        expected_resolved_order,
        expected_exception_cause,
        quoter_address):
    resolver = await OrderResolver.create(
        rpc_endpoint=os.environ["RPC_ENDPOINT"],
        quoter_address=quoter_address,
    )
    try:
        if expected_exception_cause:
            with pytest.raises(order_validation_exceptions[expected_exception_cause]):
                _ = await resolver.resolve(encoded_order, signature, block_number)
        else:
            resolved_order = await resolver.resolve(encoded_order, signature, block_number)
            assert expected_resolved_order == resolved_order
    finally:
        await resolver.close()


@pytest.mark.asyncio(loop_scope="session")
async def test_order_resolver_creation():
    resolver_1 = await OrderResolver.create(rpc_endpoint=os.environ["RPC_ENDPOINT"])
    resolver_2 = await OrderResolver.create(w3=AsyncWeb3(AsyncWeb3.AsyncHTTPProvider(os.environ["RPC_ENDPOINT"])))
    resolver_3 = await OrderResolver.create(
        rpc_endpoint=os.environ["RPC_ENDPOINT"],
        quoter_address=historical_order_quoter_address,
    )
    try:
        assert resolver_1._chain_id == 1
        assert resolver_1._quoter.address == order_quoter_address
        assert resolver_2._chain_id == 1
        assert resolver_3._quoter.address == historical_order_quoter_address

        with pytest.raises(ValueError):
            _ = await OrderResolver.create()
    finally:
        await resolver_1.close()
        await resolver_2.close()
        await resolver_3.close()


def test_exclusive_dutch_order_resolve():
    # Before decay start: exclusivity override applies (1% rounded down)
    assert resolve_exclusive_dutch_order(*order_1, timestamp=1704283831) == {
        "input": {"token": dutch_input_1.token, "amount": 11514000000},
        "outputs": [
            {"token": "0x0000000000000000000000000000000000000000", "amount": 5410845801628828754},
            {"token": "0x0000000000000000000000000000000000000000", "amount": 8128461394535045},
        ],
    }
    # At decay start: still in the exclusivity window
    assert resolve_exclusive_dutch_order(*order_1, timestamp=1704283832) == {
        "input": {"token": dutch_input_1.token, "amount": 11514000000},
        "outputs": [
            {"token": "0x0000000000000000000000000000000000000000", "amount": 5410845801628828754},
            {"token": "0x0000000000000000000000000000000000000000", "amount": 8128461394535045},
        ],
    }
    # Mid decay: no exclusivity override
    assert resolve_exclusive_dutch_order(*order_1, timestamp=1704283892) == {
        "input": {"token": dutch_input_1.token, "amount": 11514000000},
        "outputs": [
            {"token": "0x0000000000000000000000000000000000000000", "amount": 5243413259602343143},
            {"token": "0x0000000000000000000000000000000000000000", "amount": 7876935292342028},
        ],
    }
    # At and after decay end
    assert resolve_exclusive_dutch_order(*order_1, timestamp=1704283952) == {
        "input": {"token": dutch_input_1.token, "amount": 11514000000},
        "outputs": [
            {"token": "0x0000000000000000000000000000000000000000", "amount": 5129553448285053856},
            {"token": "0x0000000000000000000000000000000000000000", "amount": 7705889005936485},
        ],
    }
    assert resolve_exclusive_dutch_order(*order_1, timestamp=1704283953) == {
        "input": {"token": dutch_input_1.token, "amount": 11514000000},
        "outputs": [
            {"token": "0x0000000000000000000000000000000000000000", "amount": 5129553448285053856},
            {"token": "0x0000000000000000000000000000000000000000", "amount": 7705889005936485},
        ],
    }


def test_exclusive_dutch_order_resolve_exclusive_filler():
    # The exclusive filler gets the undecayed start amounts during the exclusivity window
    assert resolve_exclusive_dutch_order(*order_1, timestamp=1704283831, filler=exclusive_filler_1.filler) == {
        "input": {"token": dutch_input_1.token, "amount": 11514000000},
        "outputs": [
            {"token": "0x0000000000000000000000000000000000000000", "amount": 5357273070919632430},
            {"token": "0x0000000000000000000000000000000000000000", "amount": 8047981578747570},
        ],
    }
    # Strict exclusivity: a non-exclusive filler cannot fill during the exclusivity window
    strict_exclusive_filler = ExclusiveFiller(exclusive_filler_1.filler, 0)
    with pytest.raises(ValueError, match="NoExclusiveOverride"):
        resolve_exclusive_dutch_order(
            order_info_1,
            decay_time_1,
            dutch_input_1,
            dutch_outputs_1,
            strict_exclusive_filler,
            timestamp=1704283831,
        )


def test_exclusive_dutch_order_resolve_validation():
    # Deadline before decay end
    short_deadline_order_info = ExclusiveDutchOrderInfo(
        swapper=order_info_1.swapper,
        nonce=order_info_1.nonce,
        deadline=decay_time_1.decay_end_time - 1,
    )
    with pytest.raises(ValueError, match="DeadlineBeforeEndTime"):
        resolve_exclusive_dutch_order(
            short_deadline_order_info,
            decay_time_1,
            dutch_input_1,
            dutch_outputs_1,
            exclusive_filler_1,
            timestamp=1704283831,
        )
    # Input and output decay
    decaying_input = ExclusiveDutchOrderInput(dutch_input_1.token, 1000, 2000)
    with pytest.raises(ValueError, match="InputAndOutputDecay"):
        resolve_exclusive_dutch_order(
            order_info_1,
            decay_time_1,
            decaying_input,
            dutch_outputs_1,
            exclusive_filler_1,
            timestamp=1704283831,
        )
    # Incorrect input amounts (input start > end), with non-decaying outputs
    non_decaying_output = ExclusiveDutchOrderOutput(
        "0x0000000000000000000000000000000000000000", 1000, 1000, order_info_1.swapper
    )
    with pytest.raises(ValueError, match="IncorrectAmounts"):
        resolve_exclusive_dutch_order(
            order_info_1,
            decay_time_1,
            ExclusiveDutchOrderInput(dutch_input_1.token, 2000, 1000),
            (non_decaying_output,),
            exclusive_filler_1,
            timestamp=1704283831,
        )
    # Incorrect output amounts (output start < end)
    with pytest.raises(ValueError, match="IncorrectAmounts"):
        resolve_exclusive_dutch_order(
            order_info_1,
            decay_time_1,
            dutch_input_1,
            (ExclusiveDutchOrderOutput(
                "0x0000000000000000000000000000000000000000", 1000, 2000, order_info_1.swapper
            ),),
            exclusive_filler_1,
            timestamp=1704283831,
        )
    # End time before start time
    with pytest.raises(ValueError, match="OrderEndTimeBeforeStartTime"):
        resolve_exclusive_dutch_order(
            order_info_1,
            DecayTime(decay_time_1.decay_end_time, decay_time_1.decay_start_time),
            dutch_input_1,
            dutch_outputs_1,
            exclusive_filler_1,
            timestamp=1704283831,
        )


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
    with pytest.raises(ValueError, match="EndTimeBeforeStartTime"):
        get_decayed_amount(1000, 900, 200, 100, 150)


def test_v3_resolve():
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, v3_cosigner_data, 20671220
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121000},
        "outputs": [{"token": TOKEN_OUT, "amount": 2121000}],
    }
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, v3_cosigner_data, 20671221
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121000},
        "outputs": [{"token": TOKEN_OUT, "amount": 2121000}],
    }
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, v3_cosigner_data, 20671223
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121002},
        "outputs": [{"token": TOKEN_OUT, "amount": 2120998}],
    }
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, v3_cosigner_data, 20671230
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121004},
        "outputs": [{"token": TOKEN_OUT, "amount": 2120996}],
    }


def test_v3_resolve_with_cosigner_overrides():
    overrides = V3CosignerData(20671221, ZERO_ADDRESS, 0, 2121000, (2163420,))
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, overrides, 20671220
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121000},
        "outputs": [{"token": TOKEN_OUT, "amount": 2163420}],
    }
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, overrides, 20671223
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121002},
        "outputs": [{"token": TOKEN_OUT, "amount": 2163418}],
    }


def test_v3_resolve_with_exclusivity():
    exclusive_filler = "0x0000000000000000000000000000000000000001"
    exclusive_cosigner_data = V3CosignerData(20671221, exclusive_filler, 100, 0, (0,))
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, exclusive_cosigner_data, 20671220, filler=exclusive_filler
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121000},
        "outputs": [{"token": TOKEN_OUT, "amount": 2121000}],
    }
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, exclusive_cosigner_data, 20671220, filler=SWAPPER.address
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121000},
        "outputs": [{"token": TOKEN_OUT, "amount": 2142210}],
    }
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, exclusive_cosigner_data, 20671222, filler=SWAPPER.address
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121001},
        "outputs": [{"token": TOKEN_OUT, "amount": 2120999}],
    }
    assert resolve_v3_dutch_order(
        v3_order_info, v3_dutch_input, v3_dutch_outputs, exclusive_cosigner_data, 20671220
    ) == {
        "input": {"token": TOKEN_IN, "amount": 2121000},
        "outputs": [{"token": TOKEN_OUT, "amount": 2142210}],
    }
    strict_cosigner_data = V3CosignerData(20671221, exclusive_filler, 0, 0, (0,))
    with pytest.raises(ValueError, match="NoExclusiveOverride"):
        resolve_v3_dutch_order(
            v3_order_info, v3_dutch_input, v3_dutch_outputs, strict_cosigner_data, 20671220, filler=SWAPPER.address
        )


def test_v3_resolve_invalid_cosigner_overrides():
    with pytest.raises(ValueError, match="InvalidCosignerInput"):
        resolve_v3_dutch_order(
            v3_order_info,
            v3_dutch_input,
            v3_dutch_outputs,
            V3CosignerData(20671221, ZERO_ADDRESS, 0, 2121001, (0,)),
            20671220,
        )
    with pytest.raises(ValueError, match="InvalidCosignerOutput"):
        resolve_v3_dutch_order(
            v3_order_info,
            v3_dutch_input,
            v3_dutch_outputs,
            V3CosignerData(20671221, ZERO_ADDRESS, 0, 0, (0, 0)),
            20671220,
        )
    with pytest.raises(ValueError, match="InvalidCosignerOutput"):
        resolve_v3_dutch_order(
            v3_order_info,
            v3_dutch_input,
            v3_dutch_outputs,
            V3CosignerData(20671221, ZERO_ADDRESS, 0, 0, (2120999,)),
            20671220,
        )


def test_v3_resolve_gas_adjustment():
    one_gwei = 10**9
    drain_amount = 1_000_000
    gas_order_info = V3DutchOrderInfo(
        swapper=v3_order_info.swapper,
        nonce=v3_order_info.nonce,
        deadline=v3_order_info.deadline,
        cosigner=v3_order_info.cosigner,
        starting_base_fee=2 * one_gwei,
    )
    gas_input = V3DutchOrderInput(TOKEN_IN, 1, NonlinearDutchDecay((), ()), 1, 0)
    gas_outputs = (
        V3DutchOrderOutput(TOKEN_OUT, 1, NonlinearDutchDecay((), ()), SWAPPER.address, 1, drain_amount - 1),
    )
    gas_cosigner_data = V3CosignerData(20671221, ZERO_ADDRESS, 0, 0, (0,))
    assert resolve_v3_dutch_order(
        gas_order_info,
        gas_input,
        gas_outputs,
        gas_cosigner_data,
        20671222,
        block_base_fee=one_gwei,
    ) == {
        "input": {"token": TOKEN_IN, "amount": 1},
        "outputs": [{"token": TOKEN_OUT, "amount": drain_amount}],
    }

    with pytest.raises(ValueError, match="block_base_fee"):
        resolve_v3_dutch_order(
            gas_order_info, gas_input, gas_outputs, gas_cosigner_data, 20671221
        )

    int256_max = 2**255 - 1
    overflow_order_info = V3DutchOrderInfo(
        swapper=v3_order_info.swapper,
        nonce=v3_order_info.nonce,
        deadline=v3_order_info.deadline,
        cosigner=v3_order_info.cosigner,
        starting_base_fee=int256_max + 2,
    )
    no_adjustment_outputs = (
        V3DutchOrderOutput(TOKEN_OUT, 1, NonlinearDutchDecay((), ()), SWAPPER.address, 1, 0),
    )
    with pytest.raises(ValueError, match="SafeCast: int256 overflow"):
        resolve_v3_dutch_order(
            overflow_order_info, gas_input, no_adjustment_outputs, gas_cosigner_data, 20671221, block_base_fee=1
        )
    assert resolve_v3_dutch_order(
        overflow_order_info, gas_input, no_adjustment_outputs, gas_cosigner_data, 20671221, block_base_fee=2
    ) == {
        "input": {"token": TOKEN_IN, "amount": 1},
        "outputs": [{"token": TOKEN_OUT, "amount": 1}],
    }
    assert resolve_v3_dutch_order(
        overflow_order_info, gas_input, no_adjustment_outputs, gas_cosigner_data, 20671221
    ) == {
        "input": {"token": TOKEN_IN, "amount": 1},
        "outputs": [{"token": TOKEN_OUT, "amount": 1}],
    }


def test_v3_resolve_invalid_decay_curve():
    too_many_points = NonlinearDutchDecay(tuple(range(1, 18)), tuple(range(1, 18)))
    invalid_input = V3DutchOrderInput(TOKEN_IN, 1000, too_many_points, 1000, 0)
    with pytest.raises(ValueError, match="InvalidDecayCurve"):
        resolve_v3_dutch_order(
            v3_order_info, invalid_input, v3_dutch_outputs, v3_cosigner_data, 20671220
        )
    mismatched_curve = NonlinearDutchDecay((1, 2), (1,))
    invalid_input = V3DutchOrderInput(TOKEN_IN, 1000, mismatched_curve, 1000, 0)
    with pytest.raises(ValueError, match="InvalidDecayCurve"):
        resolve_v3_dutch_order(
            v3_order_info, invalid_input, v3_dutch_outputs, v3_cosigner_data, 20671220
        )


def test_v3_resolve_real_order():
    real_order_info, real_dutch_input, real_dutch_outputs, real_cosigner_data, _ = decode_real_v3_order()
    assert resolve_v3_dutch_order(
        real_order_info,
        real_dutch_input,
        real_dutch_outputs,
        real_cosigner_data,
        66922191,
        filler=real_cosigner_data.exclusive_filler,
    ) == {
        "input": {"token": "0x9151434b16b9763660705744891fA906F660EcC5", "amount": 94462048},
        "outputs": [{"token": "0x8f187aA05619a017077f5308904739877ce9eA21", "amount": 21185833286229784596}],
    }
    assert resolve_v3_dutch_order(
        real_order_info,
        real_dutch_input,
        real_dutch_outputs,
        real_cosigner_data,
        66922191,
        filler=SWAPPER.address,
    )["outputs"][0]["amount"] == 21238797869445359058


def test_v3_resolve_linear_decay():
    cosigner_data = V3CosignerData(100, ZERO_ADDRESS, 0, 0, (0,))
    # Input curve with a negative relative amount: input increases over time.
    dutch_input = V3DutchOrderInput(TOKEN_IN, 1000, NonlinearDutchDecay((10,), (-10,)), 2000, 0)
    # Output curve with a positive relative amount: output decreases over time.
    dutch_outputs = (
        V3DutchOrderOutput(TOKEN_OUT, 1000, NonlinearDutchDecay((10,), (10,)), SWAPPER.address, 0, 0),
    )
    assert resolve_v3_dutch_order(
        v3_order_info, dutch_input, dutch_outputs, cosigner_data, 105
    ) == {
        "input": {"token": TOKEN_IN, "amount": 1005},
        "outputs": [{"token": TOKEN_OUT, "amount": 995}],
    }
    # Input curve with a positive relative amount: input decreases over time.
    dutch_input = V3DutchOrderInput(TOKEN_IN, 1000, NonlinearDutchDecay((10,), (10,)), 2000, 0)
    # Output curve with a negative relative amount: output increases over time.
    dutch_outputs = (
        V3DutchOrderOutput(TOKEN_OUT, 1000, NonlinearDutchDecay((10,), (-10,)), SWAPPER.address, 0, 0),
    )
    assert resolve_v3_dutch_order(
        v3_order_info, dutch_input, dutch_outputs, cosigner_data, 105
    ) == {
        "input": {"token": TOKEN_IN, "amount": 995},
        "outputs": [{"token": TOKEN_OUT, "amount": 1005}],
    }
    # Output decay larger than the start amount: bounded by min_amount.
    dutch_outputs = (
        V3DutchOrderOutput(TOKEN_OUT, 1, NonlinearDutchDecay((10,), (10,)), SWAPPER.address, 0, 0),
    )
    assert resolve_v3_dutch_order(
        v3_order_info, dutch_input, dutch_outputs, cosigner_data, 105
    )["outputs"][0]["amount"] == 0
    # Output decay with a negative relative amount that would overflow uint256: bounded by max.
    uint256_max = 2**256 - 1
    dutch_outputs = (
        V3DutchOrderOutput(TOKEN_OUT, uint256_max, NonlinearDutchDecay((10,), (-10,)), SWAPPER.address, 0, 0),
    )
    assert resolve_v3_dutch_order(
        v3_order_info, dutch_input, dutch_outputs, cosigner_data, 105
    )["outputs"][0]["amount"] == uint256_max


def test_v3_resolve_positive_gas_adjustment():
    one_gwei = 10**9
    order_info = V3DutchOrderInfo(
        swapper=v3_order_info.swapper,
        nonce=v3_order_info.nonce,
        deadline=v3_order_info.deadline,
        cosigner=v3_order_info.cosigner,
        starting_base_fee=2 * one_gwei,
    )
    dutch_input = V3DutchOrderInput(TOKEN_IN, 1000, NonlinearDutchDecay((), ()), 2000, 1)
    dutch_outputs = (
        V3DutchOrderOutput(TOKEN_OUT, 2000, NonlinearDutchDecay((), ()), SWAPPER.address, 0, 1),
    )
    cosigner_data = V3CosignerData(100, ZERO_ADDRESS, 0, 0, (0,))
    assert resolve_v3_dutch_order(
        order_info,
        dutch_input,
        dutch_outputs,
        cosigner_data,
        105,
        block_base_fee=3 * one_gwei,
    ) == {
        "input": {"token": TOKEN_IN, "amount": 1001},
        "outputs": [{"token": TOKEN_OUT, "amount": 1999}],
    }
    int256_max = 2**255 - 1
    overflow_order_info = V3DutchOrderInfo(
        swapper=v3_order_info.swapper,
        nonce=v3_order_info.nonce,
        deadline=v3_order_info.deadline,
        cosigner=v3_order_info.cosigner,
        starting_base_fee=0,
    )
    with pytest.raises(ValueError, match="SafeCast: int256 overflow"):
        resolve_v3_dutch_order(
            overflow_order_info,
            dutch_input,
            dutch_outputs,
            cosigner_data,
            105,
            block_base_fee=int256_max + 2,
        )


@pytest.mark.asyncio
async def test_order_resolver_contract_logic_error():
    resolver = OrderResolver(MagicMock(), 1)

    class FakeCall:
        async def call(self, block_identifier="latest"):
            raise ContractLogicError("some error")

    class FakeQuote:
        def __call__(self, *args, **kwargs):
            return FakeCall()

    class FakeFunctions:
        quote = FakeQuote()

    class FakeQuoter:
        functions = FakeFunctions()

    resolver._quoter = FakeQuoter()
    with pytest.raises(ContractLogicError, match="some error"):
        await resolver.resolve(HexStr("0x"), HexStr("0x"))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "selector, expected_exception, expected_info",
    (
        ("0x302e5b7c", InvalidOrderFieldsError, "Invalid Order Fields"),
        ("0x0a0b0d79", ValidationFailedError, "Validation Failed"),
        ("0xb9ec1e96", ExclusivityPeriodError, "Exclusivity Period"),
    ),
)
async def test_order_resolver_custom_error(selector, expected_exception, expected_info):
    resolver = OrderResolver(MagicMock(), 1)

    class FakeCall:
        async def call(self, block_identifier="latest"):
            raise ContractCustomError(selector, data=selector)

    class FakeQuote:
        def __call__(self, *args, **kwargs):
            return FakeCall()

    class FakeFunctions:
        quote = FakeQuote()

    class FakeQuoter:
        functions = FakeFunctions()

    resolver._quoter = FakeQuoter()
    with pytest.raises(expected_exception) as exc_info:
        await resolver.resolve(HexStr("0x"), HexStr("0x"))
    assert exc_info.value.info == expected_info
    assert exc_info.value.message == selector
    assert exc_info.value.data == selector

from collections.abc import Sequence
from typing import Any

from eth_abi.abi import decode
from eth_typing.encoding import HexStr
from eth_utils.conversions import to_bytes
from hexbytes import HexBytes

from uniswapx_sdk.constants import (
    exclusive_dutch_order_abi,
    v2_dutch_order_abi,
    v3_dutch_order_abi,
)


class Decoder:
    def __init__(self, abi: Sequence[str]) -> None:
        self.abi = abi

    def decode(self, encoded_order: HexStr | HexBytes | bytes) -> tuple[Any, ...]:
        """
        Decode UniswapX orders
        :param encoded_order: A UniswapX encoded order
        :return: The decoded order
        """
        order = encoded_order.hex() if isinstance(encoded_order, bytes) else encoded_order
        data = to_bytes(hexstr=order)
        return decode(self.abi, data)


class ExclusiveDutchOrderDecoder(Decoder):
    def __init__(self, abi: Sequence[str] = exclusive_dutch_order_abi) -> None:
        super().__init__(abi)


class V2DutchOrderDecoder(Decoder):
    def __init__(self, abi: Sequence[str] = v2_dutch_order_abi) -> None:
        super().__init__(abi)


class V3DutchOrderDecoder(Decoder):
    def __init__(self, abi: Sequence[str] = v3_dutch_order_abi) -> None:
        super().__init__(abi)

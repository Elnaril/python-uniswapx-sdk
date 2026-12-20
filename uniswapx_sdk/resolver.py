from collections.abc import Sequence
from typing import Any

from eth_typing import ChecksumAddress
from eth_typing.encoding import HexStr
from hexbytes import HexBytes
from web3 import (
    AsyncHTTPProvider,
    AsyncWeb3,
)
from web3.exceptions import (
    ContractCustomError,
    ContractLogicError,
)
from web3.types import BlockIdentifier

from uniswapx_sdk.constants import order_quoter_abi
from uniswapx_sdk.constants import order_quoter_address as default_order_quoter_address
from uniswapx_sdk.exceptions import (
    order_validation_exceptions,
    OrderValidationError,
)


class OrderResolver:
    def __init__(
            self,
            w3: AsyncWeb3[Any],
            chain_id: int,
            quoter_address: ChecksumAddress | HexStr | str = default_order_quoter_address,
            quoter_abi: str | Sequence[dict[str, Any]] = order_quoter_abi) -> None:
        self._w3 = w3
        self._chain_id = chain_id
        self._quoter = self._w3.eth.contract(
            address=AsyncWeb3.to_checksum_address(quoter_address),
            abi=quoter_abi,
        )

    @classmethod
    async def create(
            cls,
            w3: AsyncWeb3[Any] | None = None,
            rpc_endpoint: str | None = None,
            quoter_address: ChecksumAddress | HexStr | str = default_order_quoter_address,
            quoter_abi: str | Sequence[dict[str, Any]] = order_quoter_abi) -> "OrderResolver":
        """
        Create an OrderResolver instance which is used to validate and quote UniswapX signed orders.

        :param w3: a valid AsyncWeb3 instance (if no rpc endpoint is given)
        :param rpc_endpoint: an rpc endpoint address (if no w3 instance is given)
        :param quoter_address: optional. The OrderQuoter address. Defaults to the Ethereum mainnet OrderQuoter.
        :param quoter_abi: optional. The OrderQuoter ABI. Defaults to the UniswapX OrderQuoter ABI.
        :return: an OrderResolver instance
        """
        _w3 = cls._get_w3(rpc_endpoint, w3)
        chain_id = await _w3.eth.chain_id
        return cls(_w3, chain_id, quoter_address, quoter_abi)

    async def close(self) -> None:
        """Disconnect the underlying web3 provider."""
        await self._w3.provider.disconnect()

    @staticmethod
    def _get_w3(rpc_endpoint: str | None, w3: AsyncWeb3[Any] | None) -> AsyncWeb3[Any]:
        if w3:
            return w3
        elif rpc_endpoint:
            return AsyncWeb3(AsyncHTTPProvider(rpc_endpoint))
        else:
            raise ValueError("Invalid parameters. Must provide either an AsyncWeb3 instance or a valid rpc address")

    async def resolve(
            self,
            encoded_order: HexStr | HexBytes,
            signature: HexStr | HexBytes,
            block_identifier: BlockIdentifier = "latest") -> tuple[Any, ...]:
        """
        Return the resolved order or raise an OrderValidationError
        :param encoded_order: the first parameter of a signed order sent to a reactor's execution function
        :param signature: the second parameter of a signed order sent to a reactor's execution function
        :param block_identifier: Optional block number or string identifier. Default to 'latest'.
        :return: the resolved order
        """
        try:
            resolved_order: tuple[Any, ...] = (
                await self._quoter.functions.quote(encoded_order, signature).call(block_identifier=block_identifier)
            )
            return resolved_order
        except ContractCustomError as e:
            selector = e.message[:10] if e.message else None
            ExceptionClass = order_validation_exceptions.get(selector, OrderValidationError)
            raise ExceptionClass(message=e.message, data=e.data)
        except ContractLogicError as e:
            if e.message and "TRANSFER_FROM_FAILED" in e.message:
                ExceptionClass = order_validation_exceptions.get("TRANSFER_FROM_FAILED", OrderValidationError)
                raise ExceptionClass(message=e.message, data=e.data)
            else:
                raise

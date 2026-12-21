from collections.abc import Sequence
from typing import Any

from eth_typing import ChecksumAddress
from eth_typing.encoding import HexStr
from hexbytes import HexBytes
from web3 import (
    AsyncHTTPProvider,
    AsyncWeb3,
    Web3,
)
from web3.exceptions import (
    ContractCustomError,
    ContractLogicError,
)
from web3.types import BlockIdentifier

from uniswapx_sdk.constants import order_quoter_abi
from uniswapx_sdk.constants import order_quoter_address as default_order_quoter_address
from uniswapx_sdk.constants import zero_address
from uniswapx_sdk.exceptions import (
    order_validation_exceptions,
    OrderValidationError,
)
from uniswapx_sdk.types import (
    CosignerData,
    DecayTime,
    ExclusiveDutchOrderInfo,
    ExclusiveDutchOrderInput,
    ExclusiveDutchOrderOutput,
    ExclusiveFiller,
    V2DutchOrderInput,
    V2DutchOrderOutput,
)


def get_decayed_amount(
        start_amount: int,
        end_amount: int,
        decay_start_time: int,
        decay_end_time: int,
        at_time: int) -> int:
    """
    Compute the linearly decayed amount at a given time.
    """
    if start_amount == end_amount:
        return start_amount
    if decay_end_time < decay_start_time:
        raise ValueError("EndTimeBeforeStartTime")
    if decay_end_time <= at_time:
        return end_amount
    if decay_start_time >= at_time:
        return start_amount
    duration = decay_end_time - decay_start_time
    elapsed = at_time - decay_start_time
    if start_amount > end_amount:
        decay = (start_amount - end_amount) * elapsed // duration
        return start_amount - decay
    else:
        decay = (end_amount - start_amount) * elapsed // duration
        return start_amount + decay


def resolve_exclusive_dutch_order(
        order_info: ExclusiveDutchOrderInfo,
        decay_time: DecayTime,
        dutch_input: ExclusiveDutchOrderInput,
        dutch_outputs: tuple[ExclusiveDutchOrderOutput, ...],
        exclusive_filler: ExclusiveFiller,
        timestamp: int,
        filler: ChecksumAddress | HexStr | str | None = None) -> dict[str, Any]:
    """
    Resolve the order amounts locally at a given timestamp.
    Applies linear decay and the exclusivity override, matching the reactor's resolution behavior.
    :param order_info: a valid instance of ExclusiveDutchOrderInfo
    :param decay_time: a valid instance of DecayTime
    :param dutch_input: a valid instance of ExclusiveDutchOrderInput
    :param dutch_outputs: a valid instance of tuple[ExclusiveDutchOrderOutput, ...]
    :param exclusive_filler: a valid instance of ExclusiveFiller
    :param timestamp: the timestamp at which to resolve the order
    :param filler: optional filler address, used for the exclusivity override
    :return: a dict with the resolved input and outputs
    """
    if order_info.deadline < decay_time.decay_end_time:
        raise ValueError("DeadlineBeforeEndTime")
    if decay_time.decay_end_time < decay_time.decay_start_time:
        raise ValueError("OrderEndTimeBeforeStartTime")
    if dutch_input.start_amount != dutch_input.end_amount:
        for output in dutch_outputs:
            if output.start_amount != output.end_amount:
                raise ValueError("InputAndOutputDecay")
    if dutch_input.start_amount > dutch_input.end_amount:
        raise ValueError("IncorrectAmounts")

    input_amount = get_decayed_amount(
        dutch_input.start_amount,
        dutch_input.end_amount,
        decay_time.decay_start_time,
        decay_time.decay_end_time,
        timestamp,
    )
    outputs: list[dict[str, Any]] = []
    for output in dutch_outputs:
        if output.start_amount < output.end_amount:
            raise ValueError("IncorrectAmounts")
        amount = get_decayed_amount(
            output.start_amount,
            output.end_amount,
            decay_time.decay_start_time,
            decay_time.decay_end_time,
            timestamp,
        )
        outputs.append({"token": output.token, "amount": amount})

    exclusive_filler_address = exclusive_filler.filler
    if exclusive_filler_address != zero_address and timestamp <= decay_time.decay_start_time:
        filler_address = Web3.to_checksum_address(filler) if filler is not None else None
        if filler_address != exclusive_filler_address:
            if exclusive_filler.override_bps == 0:
                raise ValueError("NoExclusiveOverride")
            for resolved_output in outputs:
                resolved_output["amount"] = (
                    resolved_output["amount"] * (10000 + exclusive_filler.override_bps)
                ) // 10000

    return {
        "input": {"token": dutch_input.token, "amount": input_amount},
        "outputs": outputs,
    }


def resolve_v2_dutch_order(
        dutch_input: V2DutchOrderInput,
        dutch_outputs: tuple[V2DutchOrderOutput, ...],
        cosigner_data: CosignerData,
        timestamp: int,
        filler: ChecksumAddress | HexStr | str | None = None) -> dict[str, Any]:
    """
    Resolve the order amounts locally at a given timestamp.
    Applies cosigner overrides, linear decay, and the exclusivity override.
    This is a local pricing calculation only; it does not validate the order.
    :param dutch_input: a valid instance of V2DutchOrderInput
    :param dutch_outputs: a valid instance of tuple[V2DutchOrderOutput, ...]
    :param cosigner_data: the cosigner data to apply
    :param timestamp: the timestamp at which to resolve the order
    :param filler: optional filler address, used for the exclusivity override
    :return: a dict with the resolved input and outputs
    """
    if cosigner_data.input_override != 0 and cosigner_data.input_override > dutch_input.start_amount:
        raise ValueError("InvalidCosignerInput")
    if len(cosigner_data.output_overrides) != len(dutch_outputs):
        raise ValueError("InvalidCosignerOutput")
    for output, override in zip(dutch_outputs, cosigner_data.output_overrides):
        if override != 0 and override < output.start_amount:
            raise ValueError("InvalidCosignerOutput")

    input_start = cosigner_data.input_override or dutch_input.start_amount
    input_amount = get_decayed_amount(
        input_start,
        dutch_input.end_amount,
        cosigner_data.decay_start_time,
        cosigner_data.decay_end_time,
        timestamp,
    )

    outputs: list[dict[str, Any]] = []
    for output, override in zip(dutch_outputs, cosigner_data.output_overrides):
        start_amount = override or output.start_amount
        amount = get_decayed_amount(
            start_amount,
            output.end_amount,
            cosigner_data.decay_start_time,
            cosigner_data.decay_end_time,
            timestamp,
        )
        outputs.append({"token": output.token, "amount": amount})

    exclusive_filler = cosigner_data.exclusive_filler
    if exclusive_filler != zero_address and timestamp <= cosigner_data.decay_start_time:
        filler_address = Web3.to_checksum_address(filler) if filler is not None else None
        if filler_address != exclusive_filler:
            if cosigner_data.exclusivity_override_bps == 0:
                raise ValueError("NoExclusiveOverride")
            for resolved_output in outputs:
                resolved_output["amount"] = (
                    resolved_output["amount"] * (10000 + cosigner_data.exclusivity_override_bps) + 9999
                ) // 10000

    return {
        "input": {"token": dutch_input.token, "amount": input_amount},
        "outputs": outputs,
    }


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

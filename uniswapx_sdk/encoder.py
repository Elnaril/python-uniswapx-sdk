from collections.abc import Sequence
from dataclasses import (
    asdict,
    astuple,
    dataclass,
)
from random import randint
import time
from typing import (
    Any,
    cast,
)

from eth_abi.abi import encode
from eth_account import Account
from eth_account.messages import (
    encode_typed_data,
    SignableMessage,
)
from eth_keys import keys
from eth_typing import ChecksumAddress
from eth_typing.encoding import HexStr
from eth_utils.conversions import to_bytes
from eth_utils.crypto import keccak
from hexbytes import HexBytes
from web3 import Web3

from uniswapx_sdk.constants import (
    _execute_function_selector,
    cosigner_data_abi,
    exclusive_dutch_order_abi,
    exclusive_dutch_order_reactor_address,
    exclusive_dutch_order_types,
)
from uniswapx_sdk.constants import permit2_address as default_permit2_address
from uniswapx_sdk.constants import (
    permit2_domain_data,
    v2_dutch_order_abi,
    v2_dutch_order_info_type_hash,
    v2_dutch_order_output_type_hash,
    v2_dutch_order_reactor_address,
    v2_dutch_order_type_hash,
    v2_dutch_order_types,
    zero_address,
)


@dataclass
class ExclusiveDutchOrderInfo:
    swapper: ChecksumAddress | HexStr | str | bytes
    nonce: int
    deadline: int
    reactor: ChecksumAddress | HexStr | str | bytes = exclusive_dutch_order_reactor_address
    validation_callback: HexStr | ChecksumAddress | str = zero_address
    validation_data: bytes = b""

    def __post_init__(self) -> None:
        self.reactor = Web3.to_checksum_address(self.reactor)
        self.swapper = Web3.to_checksum_address(self.swapper)
        self.validation_callback = Web3.to_checksum_address(self.validation_callback)


@dataclass
class ExclusiveDutchOrderInput:
    token: ChecksumAddress | HexStr | str | bytes
    start_amount: int
    end_amount: int

    def __post_init__(self) -> None:
        self.token = Web3.to_checksum_address(self.token)


@dataclass
class ExclusiveDutchOrderOutput(ExclusiveDutchOrderInput):
    recipient: ChecksumAddress | HexStr | str | bytes

    def __post_init__(self) -> None:
        super().__post_init__()
        self.recipient = Web3.to_checksum_address(self.recipient)


@dataclass(frozen=True)
class DecayTime:
    decay_start_time: int
    decay_end_time: int


@dataclass
class ExclusiveFiller:
    filler: ChecksumAddress | HexStr | str | bytes = zero_address
    override_bps: int = 0

    def __post_init__(self) -> None:
        self.filler = Web3.to_checksum_address(self.filler)


def get_deadline(duration: int = 10 * 60) -> int:
    """
    get deadline or expiration. Default is 10mn
    :param duration: The number of seconds before reaching the deadline/expiration
    :return: Unix timestamp corresponding to now + duration
    """
    return int(time.time() + duration)


def get_nonce() -> int:
    """
    :return: nonce used to build orders
    """
    return time.time_ns() * 10**58 + randint(10**57, 10**58-1)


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


class Encoder:
    def __init__(
            self,
            chain_id: int,
            order_abi: Sequence[str],
            permit2_address: ChecksumAddress | HexStr | str = default_permit2_address) -> None:
        self.chain_id = chain_id
        self.order_abi = order_abi
        self.permit2_address = Web3.to_checksum_address(permit2_address)

    def encode(self, args: Sequence[Any]) -> bytes:
        return encode(self.order_abi, args)

    def create_signable_message(self, message_types: dict[str, Any], message_data: dict[str, Any]) -> SignableMessage:
        domain_data = dict(permit2_domain_data)
        domain_data["chainId"] = self.chain_id
        domain_data["verifyingContract"] = self.permit2_address
        return encode_typed_data(
            domain_data=domain_data,
            message_types=message_types,
            message_data=message_data
        )

    @staticmethod
    def encode_execute(order: bytes, sig: bytes) -> HexStr:
        """
        Encode the input data to include in the transactions sent to the reactors.
        :param order: the encoded order
        :param sig: the signature (so the SignableMessage after being signed)
        :return: The encoded input data
        """
        return HexStr(_execute_function_selector + encode(('(bytes,bytes)', ), ((order, sig), )).hex())


class ExclusiveDutchOrderEncoder(Encoder):
    def __init__(
            self,
            chain_id: int,
            order_abi: Sequence[str] = exclusive_dutch_order_abi,
            permit2_address: ChecksumAddress | HexStr | str = default_permit2_address) -> None:
        super().__init__(chain_id, order_abi, permit2_address)

    @staticmethod
    def _create_args(
            order_info: ExclusiveDutchOrderInfo,
            decay_time: DecayTime,
            dutch_input: ExclusiveDutchOrderInput,
            dutch_outputs: tuple[ExclusiveDutchOrderOutput, ...],
            exclusive_filler: ExclusiveFiller) -> tuple[Any, ...]:
        args: list[tuple[Any, ...]] = [(
            order_info.reactor,
            order_info.swapper,
            order_info.nonce,
            order_info.deadline,
            order_info.validation_callback,
            order_info.validation_data,
        )]
        args.extend(astuple(decay_time))
        args.extend(astuple(exclusive_filler))
        args.append(astuple(dutch_input))
        args.append(tuple(map(lambda dutch_output: astuple(dutch_output), dutch_outputs)))
        return tuple(args)

    def encode_order(
            self,
            order_info: ExclusiveDutchOrderInfo,
            decay_time: DecayTime,
            dutch_input: ExclusiveDutchOrderInput,
            dutch_outputs: tuple[ExclusiveDutchOrderOutput, ...],
            exclusive_filler: ExclusiveFiller = ExclusiveFiller()) -> tuple[bytes, SignableMessage]:
        """
        Encode the order and create the signable message to be signed.
        :param order_info: a valid instance of ExclusiveDutchOrderInfo
        :param decay_time: a valid instance of DecayTime
        :param dutch_input: a valid instance of ExclusiveDutchOrderInput
        :param dutch_outputs: a valid instance of tuple[ExclusiveDutchOrderOutput, ...]
        :param exclusive_filler: a valid instance of ExclusiveFiller
        :return: the encoded order as bytes and a SignableMessage ready to be signed
        """
        args = self._create_args(order_info, decay_time, dutch_input, dutch_outputs, exclusive_filler)
        encoded_order = self.encode([args, ])
        message = self._create_signable_message(order_info, decay_time, dutch_input, dutch_outputs, exclusive_filler)
        return encoded_order, message

    @staticmethod
    def _create_message_data(
            order_info: ExclusiveDutchOrderInfo,
            decay_time: DecayTime,
            dutch_input: ExclusiveDutchOrderInput,
            dutch_outputs: tuple[ExclusiveDutchOrderOutput, ...],
            exclusive_filler: ExclusiveFiller) -> dict[str, Any]:

        order_info_data = asdict(order_info)
        order_info_data["additionalValidationContract"] = order_info_data.pop("validation_callback")
        order_info_data["additionalValidationData"] = order_info_data.pop("validation_data")

        outputs = []
        for output in dutch_outputs:
            output_data = asdict(output)
            output_data["startAmount"] = output_data.pop("start_amount")
            output_data["endAmount"] = output_data.pop("end_amount")
            outputs.append(output_data)

        return {
            "info": order_info_data,
            "decayStartTime": decay_time.decay_start_time,
            "decayEndTime": decay_time.decay_end_time,
            "exclusiveFiller": exclusive_filler.filler,
            "exclusivityOverrideBps": exclusive_filler.override_bps,
            "inputToken": dutch_input.token,
            "inputStartAmount": dutch_input.start_amount,
            "inputEndAmount": dutch_input.end_amount,
            "outputs": outputs,
        }

    def _create_signable_message(
            self,
            order_info: ExclusiveDutchOrderInfo,
            decay_time: DecayTime,
            dutch_input: ExclusiveDutchOrderInput,
            dutch_outputs: tuple[ExclusiveDutchOrderOutput, ...],
            exclusive_filler: ExclusiveFiller = ExclusiveFiller()) -> SignableMessage:
        witness_data = self._create_message_data(order_info, decay_time, dutch_input, dutch_outputs, exclusive_filler)
        message_data = {
            "permitted": {
                'token': dutch_input.token,
                'amount': dutch_input.end_amount,
            },
            "spender": order_info.reactor,
            "nonce": order_info.nonce,
            "deadline": order_info.deadline,
            "witness": witness_data
        }
        return self.create_signable_message(exclusive_dutch_order_types, message_data)

    def resolve(
            self,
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


@dataclass
class V2DutchOrderInfo:
    """
    Generic V2 Dutch order information, including the trusted cosigner address.
    """
    swapper: ChecksumAddress | HexStr | str | bytes
    nonce: int
    deadline: int
    cosigner: ChecksumAddress | HexStr | str | bytes
    reactor: ChecksumAddress | HexStr | str | bytes = v2_dutch_order_reactor_address
    validation_callback: HexStr | ChecksumAddress | str = zero_address
    validation_data: bytes = b""

    def __post_init__(self) -> None:
        self.reactor = Web3.to_checksum_address(self.reactor)
        self.swapper = Web3.to_checksum_address(self.swapper)
        self.cosigner = Web3.to_checksum_address(self.cosigner)
        self.validation_callback = Web3.to_checksum_address(self.validation_callback)


@dataclass
class V2DutchOrderInput:
    """
    V2 Dutch order input token and its start/end decay amounts.
    """
    token: ChecksumAddress | HexStr | str | bytes
    start_amount: int
    end_amount: int

    def __post_init__(self) -> None:
        self.token = Web3.to_checksum_address(self.token)


@dataclass
class V2DutchOrderOutput(V2DutchOrderInput):
    """
    V2 Dutch order output token, its start/end decay amounts, and its recipient.
    """
    recipient: ChecksumAddress | HexStr | str | bytes

    def __post_init__(self) -> None:
        super().__post_init__()
        self.recipient = Web3.to_checksum_address(self.recipient)


@dataclass
class CosignerData:
    """
    Auction parameters signed by the cosigner for a V2 Dutch order.
    """
    decay_start_time: int
    decay_end_time: int
    exclusive_filler: ChecksumAddress | HexStr | str | bytes = zero_address
    exclusivity_override_bps: int = 0
    input_override: int = 0
    output_overrides: tuple[int, ...] = (0,)

    def __post_init__(self) -> None:
        self.exclusive_filler = Web3.to_checksum_address(self.exclusive_filler)
        self.output_overrides = tuple(self.output_overrides)


def _to_bytes(value: bytes | HexStr | HexBytes) -> bytes:
    if isinstance(value, bytes):
        return value
    return to_bytes(hexstr=value)


class V2DutchOrderEncoder(Encoder):
    def __init__(
            self,
            chain_id: int,
            order_abi: Sequence[str] = v2_dutch_order_abi,
            permit2_address: ChecksumAddress | HexStr | str = default_permit2_address) -> None:
        super().__init__(chain_id, order_abi, permit2_address)

    @staticmethod
    def _create_args(
            order_info: V2DutchOrderInfo,
            dutch_input: V2DutchOrderInput,
            dutch_outputs: tuple[V2DutchOrderOutput, ...],
            cosigner_data: CosignerData = CosignerData(0, 0),
            cosignature: bytes | HexStr | HexBytes = b"") -> tuple[Any, ...]:
        args = [(
            order_info.reactor,
            order_info.swapper,
            order_info.nonce,
            order_info.deadline,
            order_info.validation_callback,
            order_info.validation_data,
        ), order_info.cosigner, (
            dutch_input.token,
            dutch_input.start_amount,
            dutch_input.end_amount,
        ), tuple(
            (output.token, output.start_amount, output.end_amount, output.recipient)
            for output in dutch_outputs
        ), (
            cosigner_data.decay_start_time,
            cosigner_data.decay_end_time,
            cosigner_data.exclusive_filler,
            cosigner_data.exclusivity_override_bps,
            cosigner_data.input_override,
            tuple(cosigner_data.output_overrides),
        ), _to_bytes(cosignature)]
        return tuple(args)

    def encode_order(
            self,
            order_info: V2DutchOrderInfo,
            dutch_input: V2DutchOrderInput,
            dutch_outputs: tuple[V2DutchOrderOutput, ...],
            cosigner_data: CosignerData = CosignerData(0, 0),
            cosignature: bytes | HexStr | HexBytes = b"") -> tuple[bytes, SignableMessage]:
        """
        Encode a V2 Dutch order (unsigned or cosigned) and build the swapper's Permit2 signable message.
        :param order_info: a valid instance of V2DutchOrderInfo
        :param dutch_input: a valid instance of V2DutchOrderInput
        :param dutch_outputs: a valid instance of tuple[V2DutchOrderOutput, ...]
        :param cosigner_data: optional cosigner data; defaults to zero values
        :param cosignature: optional cosigner signature; empty for an unsigned order
        :return: the encoded order as bytes and the swapper's SignableMessage
        """
        args = self._create_args(order_info, dutch_input, dutch_outputs, cosigner_data, cosignature)
        encoded_order = self.encode([args, ])
        message = self._create_signable_message(order_info, dutch_input, dutch_outputs)
        return encoded_order, message

    @staticmethod
    def _create_message_data(
            order_info: V2DutchOrderInfo,
            dutch_input: V2DutchOrderInput,
            dutch_outputs: tuple[V2DutchOrderOutput, ...]) -> dict[str, Any]:
        order_info_data = asdict(order_info)
        cosigner = order_info_data.pop("cosigner")
        order_info_data["additionalValidationContract"] = order_info_data.pop("validation_callback")
        order_info_data["additionalValidationData"] = order_info_data.pop("validation_data")

        outputs = []
        for output in dutch_outputs:
            output_data = asdict(output)
            output_data["startAmount"] = output_data.pop("start_amount")
            output_data["endAmount"] = output_data.pop("end_amount")
            outputs.append(output_data)

        return {
            "info": order_info_data,
            "cosigner": cosigner,
            "baseInputToken": dutch_input.token,
            "baseInputStartAmount": dutch_input.start_amount,
            "baseInputEndAmount": dutch_input.end_amount,
            "baseOutputs": outputs,
        }

    def permit_data(
            self,
            order_info: V2DutchOrderInfo,
            dutch_input: V2DutchOrderInput,
            dutch_outputs: tuple[V2DutchOrderOutput, ...]) -> dict[str, Any]:
        domain_data = dict(permit2_domain_data)
        domain_data["chainId"] = self.chain_id
        domain_data["verifyingContract"] = self.permit2_address
        witness_data = self._create_message_data(order_info, dutch_input, dutch_outputs)
        message_data = {
            "permitted": {
                "token": dutch_input.token,
                "amount": dutch_input.end_amount,
            },
            "spender": order_info.reactor,
            "nonce": order_info.nonce,
            "deadline": order_info.deadline,
            "witness": witness_data,
        }
        return {
            "domain": domain_data,
            "types": v2_dutch_order_types,
            "values": message_data,
        }

    def _create_signable_message(
            self,
            order_info: V2DutchOrderInfo,
            dutch_input: V2DutchOrderInput,
            dutch_outputs: tuple[V2DutchOrderOutput, ...]) -> SignableMessage:
        permit_data = self.permit_data(order_info, dutch_input, dutch_outputs)
        return self.create_signable_message(permit_data["types"], permit_data["values"])

    def get_signer(
            self,
            order_info: V2DutchOrderInfo,
            dutch_input: V2DutchOrderInput,
            dutch_outputs: tuple[V2DutchOrderOutput, ...],
            signature: bytes | HexStr | HexBytes) -> ChecksumAddress:
        """
        Recover the swapper address from the swapper's Permit2 witness signature.
        :param order_info: a valid instance of V2DutchOrderInfo
        :param dutch_input: a valid instance of V2DutchOrderInput
        :param dutch_outputs: a valid instance of tuple[V2DutchOrderOutput, ...]
        :param signature: the swapper's signature over the signable message
        :return: the recovered swapper address
        """
        signable_message = self._create_signable_message(order_info, dutch_input, dutch_outputs)
        return cast(ChecksumAddress, Account.recover_message(signable_message, signature=_to_bytes(signature)))

    def order_hash(
            self,
            order_info: V2DutchOrderInfo,
            dutch_input: V2DutchOrderInput,
            dutch_outputs: tuple[V2DutchOrderOutput, ...]) -> HexStr:
        order_info_hash = keccak(encode(
            ['bytes32', 'address', 'address', 'uint256', 'uint256', 'address', 'bytes32'],
            [
                v2_dutch_order_info_type_hash,
                order_info.reactor,
                order_info.swapper,
                order_info.nonce,
                order_info.deadline,
                order_info.validation_callback,
                keccak(order_info.validation_data),
            ],
        ))
        output_hashes = b"".join(
            keccak(encode(
                ['bytes32', 'address', 'uint256', 'uint256', 'address'],
                [
                    v2_dutch_order_output_type_hash,
                    output.token,
                    output.start_amount,
                    output.end_amount,
                    output.recipient,
                ],
            ))
            for output in dutch_outputs
        )
        outputs_hash = keccak(output_hashes)
        order_hash = keccak(encode(
            ['bytes32', 'bytes32', 'address', 'address', 'uint256', 'uint256', 'bytes32'],
            [
                v2_dutch_order_type_hash,
                order_info_hash,
                order_info.cosigner,
                dutch_input.token,
                dutch_input.start_amount,
                dutch_input.end_amount,
                outputs_hash,
            ],
        ))
        return HexStr("0x" + order_hash.hex())

    def cosignature_hash(
            self,
            order_info: V2DutchOrderInfo,
            dutch_input: V2DutchOrderInput,
            dutch_outputs: tuple[V2DutchOrderOutput, ...],
            cosigner_data: CosignerData) -> HexStr:
        order_hash = bytes.fromhex(self.order_hash(order_info, dutch_input, dutch_outputs)[2:])
        cosigner_data_encoded = encode(
            cosigner_data_abi,
            [(
                cosigner_data.decay_start_time,
                cosigner_data.decay_end_time,
                cosigner_data.exclusive_filler,
                cosigner_data.exclusivity_override_bps,
                cosigner_data.input_override,
                tuple(cosigner_data.output_overrides),
            )],
        )
        digest = keccak(order_hash + cosigner_data_encoded)
        return HexStr("0x" + digest.hex())

    def recover_cosigner(
            self,
            order_info: V2DutchOrderInfo,
            dutch_input: V2DutchOrderInput,
            dutch_outputs: tuple[V2DutchOrderOutput, ...],
            cosigner_data: CosignerData,
            cosignature: bytes | HexStr | HexBytes) -> ChecksumAddress:
        """
        Recover the cosigner address from the cosignature over the cosigner data.
        :param order_info: a valid instance of V2DutchOrderInfo
        :param dutch_input: a valid instance of V2DutchOrderInput
        :param dutch_outputs: a valid instance of tuple[V2DutchOrderOutput, ...]
        :param cosigner_data: the cosigner data that was signed
        :param cosignature: the cosigner's signature over the cosignature hash
        :return: the recovered cosigner address
        """
        digest = bytes.fromhex(self.cosignature_hash(order_info, dutch_input, dutch_outputs, cosigner_data)[2:])
        cosignature_bytes = _to_bytes(cosignature)
        if len(cosignature_bytes) == 65 and cosignature_bytes[64] >= 27:
            cosignature_bytes = cosignature_bytes[:64] + bytes([cosignature_bytes[64] - 27])
        signature = keys.Signature(cosignature_bytes)
        public_key = signature.recover_public_key_from_msg_hash(digest)
        return public_key.to_checksum_address()

    def resolve(
            self,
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

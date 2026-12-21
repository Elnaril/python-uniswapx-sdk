import asyncio
import os
import subprocess
import time

from eth_keys import keys
from eth_utils import keccak
from uniswap_universal_router_decoder import (
    FunctionRecipient,
    RouterCodec,
)
from web3 import (
    Account,
    Web3,
)
from web3.types import Wei

from uniswapx_sdk.constants import (
    order_quoter_address,
    v2_dutch_order_reactor_address,
)
from uniswapx_sdk.decoder import V2DutchOrderDecoder
from uniswapx_sdk.encoder import (
    get_deadline,
    get_nonce,
    V2DutchOrderEncoder,
)
from uniswapx_sdk.resolver import (
    OrderResolver,
    resolve_v2_dutch_order,
)
from uniswapx_sdk.types import (
    CosignerData,
    V2DutchOrderInfo,
    V2DutchOrderInput,
    V2DutchOrderOutput,
)


web3_provider = os.environ['WEB3_HTTP_PROVIDER_URL_ETHEREUM_MAINNET']
anvil_endpoint = "http://127.0.0.1:8545"
w3 = Web3(Web3.HTTPProvider(anvil_endpoint))
chain_id = 1
block_number = 26642130
gas_limit = 800_000

alice_account = Account.from_key(keccak(text="moo"))
assert alice_account.address == "0xcd7328a5D376D5530f054EAF0B9D235a4Fd36059"

bob_account = Account.from_key(keccak(text="baa"))
assert bob_account.address == "0xdb45Eb8B663084225ec9bB814b827F5946Ca3665"

cosigner_key = keys.PrivateKey(keccak(text="cosigner"))
cosigner_address = cosigner_key.public_key.to_checksum_address()

init_amount = 100 * 10**18

erc20_abi = '[{"constant":true,"inputs":[],"name":"name","outputs":[{"name":"","type":"string"}],"payable":false,"stateMutability":"view","type":"function"},{"constant":false,"inputs":[{"name":"_spender","type":"address"},{"name":"_value","type":"uint256"}],"name":"approve","outputs":[{"name":"","type":"bool"}],"payable":false,"stateMutability":"nonpayable","type":"function"},{"constant":true,"inputs":[],"name":"totalSupply","outputs":[{"name":"","type":"uint256"}],"payable":false,"stateMutability":"view","type":"function"},{"constant":false,"inputs":[{"name":"_from","type":"address"},{"name":"_to","type":"address"},{"name":"_value","type":"uint256"}],"name":"transferFrom","outputs":[{"name":"","type":"bool"}],"payable":false,"stateMutability":"nonpayable","type":"function"},{"constant":true,"inputs":[],"name":"decimals","outputs":[{"name":"","type":"uint8"}],"payable":false,"stateMutability":"view","type":"function"},{"constant":true,"inputs":[{"name":"_owner","type":"address"}],"name":"balanceOf","outputs":[{"name":"","type":"uint256"}],"payable":false,"stateMutability":"view","type":"function"},{"constant":true,"inputs":[],"name":"symbol","outputs":[{"name":"","type":"string"}],"payable":false,"stateMutability":"view","type":"function"},{"constant":false,"inputs":[{"name":"_to","type":"address"},{"name":"_value","type":"uint256"}],"name":"transfer","outputs":[{"name":"","type":"bool"}],"payable":false,"stateMutability":"nonpayable","type":"function"},{"constant":true,"inputs":[{"name":"_owner","type":"address"},{"name":"_spender","type":"address"}],"name":"allowance","outputs":[{"name":"","type":"uint256"}],"payable":false,"stateMutability":"view","type":"function"},{"anonymous":false,"inputs":[{"indexed":true,"name":"_from","type":"address"},{"indexed":true,"name":"_to","type":"address"},{"indexed":false,"name":"_value","type":"uint256"}],"name":"Transfer","type":"event"},{"anonymous":false,"inputs":[{"indexed":true,"name":"_owner","type":"address"},{"indexed":true,"name":"_spender","type":"address"},{"indexed":false,"name":"_value","type":"uint256"}],"name":"Approval","type":"event"}]'  # noqa

weth_address = Web3.to_checksum_address("0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2")
usdc_address = Web3.to_checksum_address("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48")
usdc_contract = w3.eth.contract(address=usdc_address, abi=erc20_abi)

ur_address = Web3.to_checksum_address("0xEf1c6E67703c7BD7107eed8303Fbe6EC2554BF6B")
reactor_address = v2_dutch_order_reactor_address
permit2_address = Web3.to_checksum_address("0x000000000022D473030F116dDEE9F6B43aC78BA3")
quoter_address = order_quoter_address

start_amount, end_amount = int(0.52 * 10**18), int(0.51 * 10**18)


def launch_anvil():
    anvil_process = subprocess.Popen(
        " ".join([
            "anvil",
            f"--fork-url {web3_provider}",
            f"--fork-block-number {block_number}",
            f"--chain-id {chain_id}",
            "--mnemonic-seed-unsafe 8721345628937456298",
        ]),
        shell=True,
    )
    time.sleep(3)
    parent_id = anvil_process.pid
    return parent_id


def kill_processes(parent_id):
    processes = [str(parent_id), ]
    pgrep_process = subprocess.run(
        f"pgrep -P {parent_id}", shell=True, text=True, capture_output=True
    ).stdout.strip("\n")
    children_ids = pgrep_process.split("\n") if len(pgrep_process) > 0 else []
    processes.extend(children_ids)
    subprocess.run(f"kill {' '.join(processes)}", shell=True, text=True, capture_output=True)


def fund_accounts():
    for account in (alice_account, bob_account):
        w3.provider.make_request("anvil_setBalance", [account.address, hex(init_amount)])


def check_initialization():
    assert w3.eth.chain_id == chain_id
    assert w3.eth.block_number == block_number
    assert w3.eth.get_balance(alice_account.address) == init_amount == w3.eth.get_balance(bob_account.address)
    assert usdc_contract.functions.balanceOf(alice_account.address).call() == 0
    assert usdc_contract.functions.balanceOf(bob_account.address).call() == 0
    print(" => Initialization: OK")


def send_transaction(from_account, to_address, value, encoded_data):
    trx_params = {
        "from": from_account.address,
        "to": to_address,
        "gas": gas_limit,
        "maxPriorityFeePerGas": w3.eth.max_priority_fee,
        "maxFeePerGas": Wei(int(w3.eth.gas_price * 2) + w3.eth.max_priority_fee),
        "type": '0x2',
        "chainId": chain_id,
        "value": value,
        "nonce": w3.eth.get_transaction_count(from_account.address),
        "data": encoded_data,
    }
    raw_transaction = w3.eth.account.sign_transaction(trx_params, from_account.key).raw_transaction
    trx_hash = w3.eth.send_raw_transaction(raw_transaction)
    return trx_hash


def alice_buys_usdc():
    codec = RouterCodec()
    v3_path = [weth_address, 500, usdc_address]
    v3_out_amount = 1000 * 10**6
    v3_amount_in_max = 1 * 10**18
    alice_eth_balance_before = w3.eth.get_balance(alice_account.address)
    encoded_input = (
        codec
        .encode
        .chain()
        .wrap_eth(FunctionRecipient.ROUTER, v3_amount_in_max)
        .v3_swap_exact_out(FunctionRecipient.SENDER, v3_out_amount, v3_amount_in_max, v3_path, payer_is_sender=False)
        .unwrap_weth(FunctionRecipient.SENDER, 0)
        .build(codec.get_default_deadline())
    )
    trx_hash = send_transaction(alice_account, ur_address, v3_amount_in_max, encoded_input)

    receipt = w3.eth.wait_for_transaction_receipt(trx_hash)
    assert receipt["status"] == 1  # trx success
    assert usdc_contract.functions.balanceOf(alice_account.address).call() == 1000 * 10**6
    alice_eth_balance_after = w3.eth.get_balance(alice_account.address)
    assert alice_eth_balance_before - v3_amount_in_max - 10**17 < alice_eth_balance_after < alice_eth_balance_before
    print(" => BUY USDC: OK")


def alice_approves_permit2_for_usdc():
    contract_function = usdc_contract.functions.approve(permit2_address, 2**256 - 1)
    trx_params = contract_function.build_transaction(
        {
            "from": alice_account.address,
            "gas": gas_limit,
            "maxPriorityFeePerGas": w3.eth.max_priority_fee,
            "maxFeePerGas": Wei(int(w3.eth.gas_price * 2) + w3.eth.max_priority_fee),
            "type": '0x2',
            "chainId": chain_id,
            "value": 0,
            "nonce": w3.eth.get_transaction_count(alice_account.address),
        }
    )
    raw_transaction = w3.eth.account.sign_transaction(trx_params, alice_account.key).raw_transaction
    trx_hash = w3.eth.send_raw_transaction(raw_transaction)

    receipt = w3.eth.wait_for_transaction_receipt(trx_hash)
    assert receipt["status"] == 1, f'receipt["status"] is actually {receipt["status"]}'  # trx success
    print(" => APPROVE PERMIT2 FOR USDC: OK")


def alice_creates_dutch_order():
    deadline = get_deadline()
    order_info = V2DutchOrderInfo(
        reactor=reactor_address,
        swapper=alice_account.address,
        nonce=get_nonce(),
        deadline=deadline,
        cosigner=cosigner_address,
    )
    dutch_input = V2DutchOrderInput(usdc_address, 1000 * 10**6, 1000 * 10**6)

    dutch_outputs = (
        V2DutchOrderOutput(
            token='0x0000000000000000000000000000000000000000',
            start_amount=start_amount,
            end_amount=end_amount,
            recipient=alice_account.address,
        ),
    )
    cosigner_data = CosignerData(
        decay_start_time=w3.eth.get_block("latest")["timestamp"] - 1,
        decay_end_time=deadline,
        exclusive_filler='0x0000000000000000000000000000000000000000',
        exclusivity_override_bps=0,
        input_override=0,
        output_overrides=(0,),
    )

    encoder = V2DutchOrderEncoder(1)
    _, signable_message = encoder.encode_order(order_info, dutch_input, dutch_outputs)
    signed_message = alice_account.sign_message(signable_message)
    assert encoder.get_signer(
        order_info,
        dutch_input,
        dutch_outputs,
        signed_message.signature,
    ) == alice_account.address
    cosignature_hash = encoder.cosignature_hash(order_info, dutch_input, dutch_outputs, cosigner_data)
    cosignature = cosigner_key.sign_msg_hash(bytes.fromhex(cosignature_hash[2:])).to_bytes()
    # eth_keys returns v in {0, 1}; the reactor's ecrecover expects v in {27, 28}
    cosignature = cosignature[:64] + bytes([cosignature[64] + 27])
    assert encoder.recover_cosigner(
        order_info,
        dutch_input,
        dutch_outputs,
        cosigner_data,
        cosignature,
    ) == cosigner_address
    encoded_order, _ = encoder.encode_order(
        order_info,
        dutch_input,
        dutch_outputs,
        cosigner_data,
        cosignature,
    )

    decoded_order = V2DutchOrderDecoder().decode(encoded_order)
    decoded_info = decoded_order[0][0]
    assert Web3.to_checksum_address(decoded_info[0]) == reactor_address
    assert Web3.to_checksum_address(decoded_info[1]) == alice_account.address
    assert decoded_info[2] == order_info.nonce
    assert decoded_info[3] == deadline
    assert Web3.to_checksum_address(decoded_order[0][1]) == cosigner_address
    decoded_input = decoded_order[0][2]
    assert Web3.to_checksum_address(decoded_input[0]) == usdc_address
    assert decoded_input[1] == 1000 * 10**6
    assert decoded_input[2] == 1000 * 10**6
    decoded_output = decoded_order[0][3][0]
    assert Web3.to_checksum_address(decoded_output[0]) == '0x0000000000000000000000000000000000000000'
    assert decoded_output[1] == start_amount
    assert decoded_output[2] == end_amount
    assert Web3.to_checksum_address(decoded_output[3]) == alice_account.address
    decoded_cosigner_data = decoded_order[0][4]
    assert decoded_cosigner_data[0] == cosigner_data.decay_start_time
    assert decoded_cosigner_data[1] == cosigner_data.decay_end_time
    assert Web3.to_checksum_address(decoded_cosigner_data[2]) == cosigner_data.exclusive_filler
    assert decoded_cosigner_data[3] == cosigner_data.exclusivity_override_bps
    assert decoded_cosigner_data[4] == cosigner_data.input_override
    assert decoded_cosigner_data[5] == cosigner_data.output_overrides
    assert decoded_order[0][5] == cosignature

    print(" => CREATE V2 DUTCH ORDER: OK")
    print(" => GET SIGNER: OK")
    print(" => RECOVER COSIGNER: OK")
    print(" => DECODE V2 DUTCH ORDER: OK")
    return encoded_order, signed_message.signature


def bob_resolves_order(order, sig):
    decoded_order = V2DutchOrderDecoder().decode(order)[0]
    decoded_input = decoded_order[2]
    dutch_input = V2DutchOrderInput(decoded_input[0], decoded_input[1], decoded_input[2])
    dutch_outputs = tuple(
        V2DutchOrderOutput(output[0], output[1], output[2], output[3])
        for output in decoded_order[3]
    )
    decoded_cosigner_data = decoded_order[4]
    cosigner_data = CosignerData(
        decay_start_time=decoded_cosigner_data[0],
        decay_end_time=decoded_cosigner_data[1],
        exclusive_filler=decoded_cosigner_data[2],
        exclusivity_override_bps=decoded_cosigner_data[3],
        input_override=decoded_cosigner_data[4],
        output_overrides=decoded_cosigner_data[5],
    )

    async def _resolve():
        resolver = await OrderResolver.create(rpc_endpoint=anvil_endpoint, quoter_address=quoter_address)
        try:
            return await resolver.resolve(order, sig)
        finally:
            await resolver.close()

    resolved_order = asyncio.run(_resolve())
    outputs = resolved_order[2]
    assert len(outputs) == 1
    output_token_address = outputs[0][0]
    assert output_token_address == '0x0000000000000000000000000000000000000000'
    output_amount = outputs[0][1]
    assert start_amount > output_amount > end_amount
    output_recipient = outputs[0][2]
    assert output_recipient == alice_account.address

    block_timestamp = w3.eth.get_block("latest")["timestamp"]
    local_resolved_order = resolve_v2_dutch_order(
        dutch_input,
        dutch_outputs,
        cosigner_data,
        timestamp=block_timestamp,
        filler=bob_account.address,
    )
    assert (
        Web3.to_checksum_address(local_resolved_order["input"]["token"])
        == Web3.to_checksum_address(resolved_order[1][0])
    )
    assert local_resolved_order["input"]["amount"] == resolved_order[1][1]
    assert (
        Web3.to_checksum_address(local_resolved_order["outputs"][0]["token"])
        == Web3.to_checksum_address(outputs[0][0])
    )
    assert local_resolved_order["outputs"][0]["amount"] == output_amount

    print(" => RESOLVE ORDER: OK")
    print(" => LOCAL RESOLVE MATCHES ON-CHAIN RESOLVE: OK")
    return resolved_order


def bob_executes_order(order, sig, resolved_order):
    alice_eth_balance_before = w3.eth.get_balance(alice_account.address)
    encoded_input = V2DutchOrderEncoder.encode_execute(order, sig)
    trx_hash = send_transaction(bob_account, reactor_address, resolved_order[2][0][1], encoded_input)

    receipt = w3.eth.wait_for_transaction_receipt(trx_hash)
    assert receipt["status"] == 1  # trx success
    assert usdc_contract.functions.balanceOf(alice_account.address).call() == 0
    assert usdc_contract.functions.balanceOf(bob_account.address).call() == 1000 * 10 ** 6
    alice_eth_balance_after = w3.eth.get_balance(alice_account.address)
    assert end_amount <= alice_eth_balance_after - alice_eth_balance_before <= start_amount
    print(" => EXECUTE ORDER: OK")


def launch_integration_tests():
    print("------------------------------------------")
    print("| Launching integration tests            |")
    print("------------------------------------------")
    fund_accounts()
    check_initialization()
    alice_buys_usdc()
    alice_approves_permit2_for_usdc()
    order, sig = alice_creates_dutch_order()
    resolved_order = bob_resolves_order(order, sig)
    bob_executes_order(order, sig, resolved_order)


def print_success_message():
    print("------------------------------------------")
    print("| Integration tests are successful !! :) |")
    print("------------------------------------------")


def main():
    anvil_pid = launch_anvil()
    try:
        launch_integration_tests()
        print_success_message()
    finally:
        kill_processes(anvil_pid)


if __name__ == "__main__":
    main()

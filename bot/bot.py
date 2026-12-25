# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
import logging
from dataclasses import dataclass

import websockets
from apm import Many, match

from bot.definitions import DefinitionDictionary
from protocol.client import DSCRClient
from protocol.request import ReceivedMessageRequest

logger = logging.getLogger("dscr_bot.bot")

@dataclass
class BotCommand:
    req: ReceivedMessageRequest
    signals: list[int]
    is_from_bot_channel: bool


class Bot:
    def __init__(self, client: DSCRClient, defs: DefinitionDictionary, channel: int = 42, prefix: list[int] | None = None):
        if prefix is None:
            prefix = [-258, 42, -2]
        self.client = client
        self.defs = defs
        self.channel = channel
        self.prefix: list = prefix

    async def inf_process(self):
        async with self.client.session():
            await self._send_ignore_disconnect([-65535, self.channel, -258, 42, -100, -521, -119, -121])

            async for req in self.client.event_live_stream():
                match req:
                    case ReceivedMessageRequest():
                        await self._process_new_message(req)

    async def _process_new_message(self, req: ReceivedMessageRequest):
        logger.info(f" {req.transmit_number:03} : {req.callsign:04o} {req.raw_signals}")

        if self._is_self_callsign(req.callsign):
            return

        if command := self._try_extract_command_else_none(req):
            await self._process_new_command(command)


    async def _process_new_command(self, command: BotCommand):
        req = command.req
        signals = command.signals
        callsign_oct = self._callsign_oct(req.callsign)

        answer_prefix = [-65535, req.channel] if req.channel else []

        match signals:
            case [-244, *tail] if tail in ([], [-85]):  # hello
                await self._send_ignore_disconnect([*answer_prefix, req.transmit_number, -2, -86, callsign_oct, -244, -85])
            case [42]:  # 42 confetti
                await self._send_ignore_disconnect([*answer_prefix, 42, -702])
            case signals if m := match(signals, [Many(callsign_oct, at_most=1) >> "callsign", Many(-86, at_most=1) >> "at", Many(at_least=1, at_most=1) >> "word", -100, -124, Many(-2, at_most=2)]):
                word = m["word"][0]
                answer = self._get_answer_definition(req, word)
                await self._send_ignore_disconnect([*answer_prefix, *answer])
            # case [word, -100, -124, *tail] if tail in ([], [-2], [-2, -2]):  # definitions!
            #     definition = self.defs.definitions.get(word)
            #     if definition:
            #         await self._send([*answer_prefix, *definition])
            case [-110, -42]:
                answer = self._get_answer_all_words(req)
                await self._send_ignore_disconnect([*answer_prefix, *answer])
            case [-521, -130]:
                compiled_callsigns = self._compile_callsign_list(self.client.online_callsigns)
                await self._send_ignore_disconnect([*answer_prefix, req.transmit_number, -2, -110, -521, -130, -4, *compiled_callsigns])

    async def _send_ignore_disconnect(self, signals: list[int]) -> None:
        try:
            await self.client.send_message(signals)
        except websockets.ConnectionClosed:
            logger.warning("Message is not sent: %s", signals)


    def _try_extract_command_else_none(self, req: ReceivedMessageRequest) -> BotCommand | None:
        prefix_len = len(self.prefix)
        if req.channel == self.channel:
            return BotCommand(req, req.signals, True)
        if len(req.signals) >= prefix_len and req.signals[:prefix_len] == self.prefix:
            return BotCommand(req, req.signals[prefix_len:], True)
        return None

    def _is_self_callsign(self, callsign: int):
        return callsign in self.client.config.callsigns

    def _get_answer_definition(self, req: ReceivedMessageRequest, word: int) -> list[int]:
        definition = self.defs.definitions.get(word)
        if definition:
            return [req.transmit_number, -2, -2, *definition]
        else:
            return [req.transmit_number, -2, -2, -258, 42, -86, word, -100, -124, -2, -532]

    def _get_answer_all_words(self, req: ReceivedMessageRequest) -> list[int]:
        answer = [req.transmit_number, -2]

        ranges = self.defs.get_all_ranges()
        compiled_ranges = self._compile_ranges_to_signals(ranges)
        answer.extend([-258, 42, -110, -42, -2, -2, *compiled_ranges])

        answer.extend([-2, -2])

        abs_ranges = list(map(lambda x: (abs(x[0]), abs(x[1])), ranges))
        compiled_abs_ranges = self._compile_ranges_to_signals(abs_ranges)
        answer.extend([-258, 42, -110, -42, -2, -2, *compiled_abs_ranges])

        return answer

    @staticmethod
    def _compile_ranges_to_signals(ranges: list[tuple[int, int]]) -> list[int]:
        signals = []
        for range in ranges:
            if range[0] == range[1]:
                signals.extend([range[0], -3])
            else:
                signals.extend([-14, range[0], -25, range[1], -15, -3])
        signals.pop()  # remove last -3
        return signals

    @staticmethod
    def _compile_callsign_list(callsigns: list[int]):
        signals = []
        for callsign in callsigns:
            callsign_oct = Bot._callsign_oct(callsign)
            signals.extend([callsign_oct, -3])
        signals.pop()
        return signals

    @staticmethod
    def _callsign_oct(callsign: int) -> int:
        return int(f"{callsign:o}")
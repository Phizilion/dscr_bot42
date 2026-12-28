# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
import logging

import websockets

from bot.commands import BotCommand, CommandContext
from bot.transmits import DefinitionDict, GameTxDict
from dscr_client.client import DSCRClient
from dscr_client.request import ReceivedMessageRequest

logger = logging.getLogger("dscr_bot.bot")


class Bot:
    def __init__(self, client: DSCRClient, defs: DefinitionDict, channel: int = 42, prefixes: list[list[int]] | None = None, game_txs: GameTxDict | None = None):
        if prefixes is None:  # todo: maybe delete
            prefixes = [[-258, 42, -2], [-4200]]
        self.client = client
        self.defs = defs
        self.channel = channel
        self.prefixes: list[list[int]] = prefixes
        self.game_txs = game_txs

    async def inf_process(self):
        async with self.client.session():
            await self._send_ignore_disconnect([-65535, self.channel, -258, 42, -100, -521, -119, -121])

            async for req in self.client.event_live_stream():
                try:
                    match req:
                        case ReceivedMessageRequest():
                            await self._process_new_message(req)
                except Exception as e:
                    # if error happened, do not kill entire bot
                    logging.exception("error during event process", exc_info=e)

    async def _process_new_message(self, req: ReceivedMessageRequest):
        logger.info(f"MSG #{req.transmit_number:03} {req.callsign:04o}: {req.raw_signals}")

        if self._is_self_callsign(req.callsign):
            return

        if command := BotCommand.parse_command(CommandContext(req, self)):
            await self._process_new_command(command)

    async def _process_new_command(self, command: BotCommand):
        reply = command.get_reply()
        await self._send_ignore_disconnect(reply)

    async def _send_ignore_disconnect(self, signals: list[int]) -> None:
        try:
            await self.client.send_message(signals)
        except websockets.ConnectionClosed:
            logger.warning("Message is not sent: %s", signals)

    def _is_self_callsign(self, callsign: int):
        return callsign in self.client.config.callsigns

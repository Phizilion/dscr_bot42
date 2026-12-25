# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Self

from websockets import ClientConnection
from websockets.asyncio.client import connect

from protocol.request import ServerRequest, SetCallsignRequest, CallsignOKRequest, CallSignInUseRequest, \
    ReceivedMessageRequest, BroadcastMessageRequest, CallSignsUpdateRequest


@dataclass(frozen=True)
class DSCRConfig:
    ws_url: str
    callsigns: list[int]


class CallsignAlreadyOccupiedError(RuntimeError):
    pass


class DSCRClient:
    def __init__(self, config: DSCRConfig):
        if len(config.callsigns) == 0:
            raise ValueError("callsigns list must be at least 1 item long")

        self.config = config
        self.ws: ClientConnection | None = None
        self._in_use = False
        self._current_callsign: int | None = None

        self.online_callsigns: list[int] = []
        self.historic_messages: list[ReceivedMessageRequest] = []

    @property
    def current_callsign(self) -> int:
        return self._require_current_callsign()

    def _require_current_callsign(self) -> int:
        if self._current_callsign is None:
            raise RuntimeError("Client is not connected: callsign not set")
        return self._current_callsign

    def _reset_current_callsign(self) -> None:
        self._current_callsign = None

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[Self]:
        self._ensure_not_in_use()
        self._in_use = True
        try:
            async with connect(self.config.ws_url) as ws:
                self.ws = ws
                await self._dscr_connection()
                yield self
        finally:
            self._reset_in_use_state()

    def _ensure_not_in_use(self):
        if self._in_use:
            raise RuntimeError("Client already in use")

    def _ensure_connected(self):
        if not self._in_use or self._current_callsign is None:
            raise RuntimeError("Client is not connected")


    def _reset_in_use_state(self):
        self.ws = None
        self._in_use = False

    async def _dscr_connection(self):
        await self._occupy_first_free_callsign()
        await self._save_historic_messages()

    async def _occupy_first_free_callsign(self):
        for callsign in self.config.callsigns:
            try:
                await self._occupy_callsign(callsign)
                return
            except CallsignAlreadyOccupiedError:
                pass  # ok, try another
        raise CallsignAlreadyOccupiedError("All given callsigns occupied")

    async def _occupy_callsign(self, callsign: int):
        await self.ws.send(SetCallsignRequest(callsign=callsign).to_str())
        req = await self._get_next_req_from_server()

        self._process_set_callsign_response(req, callsign)
        self._current_callsign = callsign

    @staticmethod
    def _process_set_callsign_response(request: ServerRequest, callsign: int) -> None:
        if isinstance(request, CallsignOKRequest) or isinstance(request, CallSignInUseRequest):
            if request.callsign != callsign:
                raise RuntimeError("Received callsign does not match sent callsign")

        if isinstance(request, CallsignOKRequest):
            return
        elif isinstance(request, CallSignInUseRequest):
            raise CallsignAlreadyOccupiedError()
        else:
            raise RuntimeError("Unexpected request from server during connection")

    async def _save_historic_messages(self):
        historic_message_count = 10
        i = 0
        while i < historic_message_count:
            req = await self._get_next_req_from_server()
            if isinstance(req, ReceivedMessageRequest):
                self.historic_messages.append(req)
                i+=1
            else:
                self._process_new_req(req)


    async def event_live_stream(self) -> AsyncGenerator[ServerRequest]:
        self._ensure_connected()

        while True:
            req = await self._get_next_req_from_server()
            self._process_new_req(req)
            yield req


    def _process_new_req(self, request: ServerRequest):
        if isinstance(request, CallSignsUpdateRequest):
            self.online_callsigns = request.callsigns
            return

    async def _get_next_req_from_server(self) -> ServerRequest:
        data = await self.ws.recv(decode=True)  # todo handle websockets.exceptions.ConnectionClosedError
        return ServerRequest.from_str(data)

    async def send_message(self, signals):
        self._ensure_connected()

        req = BroadcastMessageRequest(signals=signals)
        await self.ws.send(req.to_str())


async def main():
    config = DSCRConfig("wss://dscr-relay.dixonary.co.uk", [int("42", base=8), int("4242", base=8), int("4200", base=8)])
    client = DSCRClient(config)
    async with client.session():
        await client.send_message([-65535, 5545, -258, 42, -100, -521, -119, -121])
        async for request in client.event_live_stream():
            if isinstance(request, ReceivedMessageRequest):
                print(f" {request.transmit_number:03} : {request.callsign:04o} {request.raw_signals}")
                callsign_oct = int(f"{request.callsign:o}")
                match request.raw_signals:
                    case [-65535, 5545, -244]:
                        await client.send_message([-65535, 5545, -86, callsign_oct, -244, -85])
                    case [-65535, 5545, 42]:
                        await client.send_message([-65535, 5545, 42, -702])

if __name__ == "__main__":
    asyncio.run(main())

# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Self

import websockets
from websockets import ClientConnection
from websockets.asyncio.client import connect

from dscr_client.request import ServerRequest, SetCallsignRequest, CallsignOKRequest, CallSignInUseRequest, \
    ReceivedMessageRequest, BroadcastMessageRequest, CallSignsUpdateRequest, ReconnectOKRequest

logger = logging.getLogger("dscr.client")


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
        self._ws: ClientConnection | None = None
        self._in_use = False
        self._handshaked = asyncio.Event()
        self._current_callsign: int | None = None

        self.online_callsigns: list[int] = []
        self.historic_messages: list[ReceivedMessageRequest] = []

        self._disconnect_time: datetime | None = None
        self._disconnect_callsign: int | None = None

    @property
    def current_callsign(self) -> int:
        if self._current_callsign is None:
            raise RuntimeError("Client is not connected: callsign not set")
        return self._current_callsign

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[Self]:
        self._ensure_not_in_use()
        self._in_use = True
        try:
            async with asyncio.TaskGroup() as group:
                runner = group.create_task(self._run_ws())
                await self._handshaked.wait()
                try:
                    yield self
                finally:
                    runner.cancel()
        finally:
            self._in_use = False


    async def run(self):
        self._ensure_not_in_use()
        self._in_use = True
        try:
            await self._run_ws()
        finally:
            self._in_use = False


    async def _run_ws(self):
        async for ws in connect(self.config.ws_url):
            self._ws = ws
            try:
                await self._handshake()
                await ws.wait_closed()
            except websockets.ConnectionClosed:
                pass  # disconnect during handshake, retry
            finally:
                self._save_disconnect_state()

    def _save_disconnect_callsign_and_time(self):
        self._disconnect_callsign = self._current_callsign
        self._disconnect_time = datetime.now()

    def _ensure_not_in_use(self):
        if self._in_use:
            raise RuntimeError("Client already in use")

    def _ensure_in_use(self):
        if not self._in_use:
            raise RuntimeError("Client is not in use. Use .run()")

    def _save_disconnect_state(self):
        self._ws = None
        self._handshaked.clear()
        self._save_disconnect_callsign_and_time()
        self._current_callsign = None


    async def _handshake(self):
        self._handshake_is_reconnect = False
        await self._occupy_first_free_callsign()
        if not self._handshake_is_reconnect:  # dscr server does not send historic messages if it's reconnect
            await self._process_historic_messages()
        self._handshaked.set()
        logger.debug("Successful handshake. Is reconnect: %s", self._handshake_is_reconnect)


    async def _occupy_first_free_callsign(self):
        for callsign in self.config.callsigns:
            try:
                await self._occupy_callsign(callsign)
                return
            except CallsignAlreadyOccupiedError:
                pass  # ok, try another
        raise CallsignAlreadyOccupiedError("All given callsigns occupied")

    async def _occupy_callsign(self, callsign: int):
        self._handshake_is_reconnect = self._is_reconnect_attempt(callsign)
        await self._send_request(SetCallsignRequest(callsign=callsign, is_reconnect=self._handshake_is_reconnect))
        req = await self._get_next_req_from_server()

        self._process_set_callsign_response(req, callsign)
        self._current_callsign = callsign
        logger.info("Got callsign: %s", f"{callsign:04o}")

    def _is_reconnect_attempt(self, callsign: int):
        if self._disconnect_time is None or self._disconnect_callsign is None:
            return False
        return callsign == self._disconnect_callsign and (datetime.now() - self._disconnect_time).seconds < 30

    @staticmethod
    def _process_set_callsign_response(request: ServerRequest, callsign: int) -> None:
        if isinstance(request, CallsignOKRequest | CallSignInUseRequest) and request.callsign != callsign:
            raise RuntimeError("Received callsign does not match with sent callsign")

        match request:
            case CallsignOKRequest() | ReconnectOKRequest():
                return  # success
            case CallSignInUseRequest():
                raise CallsignAlreadyOccupiedError()
            case _:
                raise RuntimeError("Unexpected request from server during connection")

    async def _process_historic_messages(self):
        self.historic_messages.clear()
        historic_message_count = 10
        i = 0
        while i < historic_message_count:
            req = await self._get_next_req_from_server()
            if isinstance(req, ReceivedMessageRequest):
                self.historic_messages.append(req)
                i += 1
            else:
                self._process_new_req(req)


    # todo: via queue realization
    async def event_live_stream(self) -> AsyncGenerator[ServerRequest]:
        while True:
            await self._handshaked.wait()
            try:
                req = await self._get_next_req_from_server()
            except websockets.ConnectionClosed:
                continue  # ok, let's go to next message
            self._process_new_req(req)
            yield req


    def _process_new_req(self, request: ServerRequest):
        if isinstance(request, CallSignsUpdateRequest):
            self.online_callsigns = request.callsigns
            return

    async def _get_next_req_from_server(self) -> ServerRequest:
        self._ensure_in_use()
        if self._ws is None:
            raise RuntimeError("Wrong state, attempt of use _get_next_req_from_server without ws")

        ws = self._ws
        try:
            data = await self._ws.recv(decode=True)
            received_time = datetime.now()
        except websockets.ConnectionClosed:
            if self._ws is ws:  # prevent potential race. if object the same, reconnect didn't happen yet
                self._handshaked.clear()
            raise

        req = ServerRequest.from_str(data)
        req.received_time = received_time
        logger.debug("Received str data: %s; Received req: %s", data, req)
        return req

    async def _send_request(self, req):
        self._ensure_in_use()
        if self._ws is None:
            raise RuntimeError("Wrong state, attempt of use _get_next_req_from_server without ws")

        ws = self._ws

        try:
            str_data = req.to_str()
            logger.debug("To send req: %s; To send str data: %s", self, str_data)
            await self._ws.send(str_data)
        except websockets.ConnectionClosed:
            if self._ws is ws:  # prevent potential race. if object the same, reconnect didn't happen yet
                self._handshaked.clear()
            raise

    # todo: send queue
    async def send_message(self, signals):
        await self._handshaked.wait()

        req = BroadcastMessageRequest(signals=signals)
        await self._send_request(req)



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

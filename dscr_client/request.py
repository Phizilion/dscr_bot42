# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar

logger = logging.getLogger("dscr.request")

class CallsignOutOfRange(ValueError):
    pass

@dataclass
class Request:
    # called "Message" in 23-12-2026 documentation of dscr server
    # renamed here, unless it would be mixed with chat messages
    SIGNIFIER: ClassVar[str]


### Client To Server messages ###

class ClientRequest(Request, ABC):
    @abstractmethod
    def _payload_to_str(self) -> str:
        pass

    def to_str(self) -> str:
        payload_ws_data = self._payload_to_str()
        if len(payload_ws_data) > 0:
            str_data = self.SIGNIFIER + "," + payload_ws_data
        else:
            str_data = self.SIGNIFIER
        return str_data


@dataclass
class SetCallsignRequest(ClientRequest):
    SIGNIFIER = "S"
    callsign: int
    """ int [0, 4095]"""
    is_reconnect: bool = False

    def __post_init__(self):
        self._ensure_callsign_in_range()

    def _payload_to_str(self) -> str:
        # todo: bad but for cases when callsign is overwritten. fixme
        self._ensure_callsign_in_range()
        return str(self.callsign) +(",0" if self.is_reconnect else "")

    def _ensure_callsign_in_range(self):
        if not ( 0 <= self.callsign <= 0o7777):
            raise CallsignOutOfRange()

@dataclass
class BroadcastMessageRequest(ClientRequest):
    SIGNIFIER = "M"
    signals: list[int]

    def _payload_to_str(self) -> str:
        if len(self.signals) > 3000:
            return ",".join(str(signal) for signal in self.signals)
        else:
            raise ValueError("Max len of message exceeded")


### Server To Client messages ###

@dataclass
class ServerRequest(Request, ABC):
    received_time: datetime = field(init=False)

    @classmethod
    @abstractmethod
    def _from_payload_str(cls, payload: str):
        pass


    @classmethod
    def from_str(cls, data: str) -> ServerRequest:
        signifier, _, payload = data.partition(",")
        specific_req = SERVER_REQUEST_TYPES.get(signifier)
        if specific_req is None:
            raise ValueError(f"Unknown signifier: {signifier}")

        obj = specific_req._from_payload_str(payload)
        return obj

    @staticmethod
    def _parse_comma_separated_ints(data: str) -> list[int]:
        return list(map(int, data.split(",")))


@dataclass
class ReceivedMessageRequest(ServerRequest):
    SIGNIFIER = "R"
    callsign: int
    transmit_number: int
    raw_signals: list[int]

    signals: list[int] = field(init=False)
    channel: int | None = field(init=False, default=None)

    def __post_init__(self):
        self._extract_channel()

    @classmethod
    def _from_payload_str(cls, payload: str):
        parsed = super()._parse_comma_separated_ints(payload)
        callsign = parsed[0]
        transmit_number = parsed[1]
        raw_signals = parsed[2:]
        return cls(callsign=callsign, transmit_number=transmit_number, raw_signals=raw_signals)

    def _extract_channel(self) -> None:
        if len(self.raw_signals) >= 3 and self.raw_signals[0] == -65535:
            self.signals = self.raw_signals[2:]
            self.channel = self.raw_signals[1]
        else:
            self.signals = self.raw_signals.copy()


@dataclass
class CallsignOKRequest(ServerRequest):
    SIGNIFIER = "K"
    callsign: int

    @classmethod
    def _from_payload_str(cls, payload: str):
        callsign = int(payload)
        return cls(callsign=callsign)

class ReconnectOKRequest(ServerRequest):
    SIGNIFIER = "E"

    @classmethod
    def _from_payload_str(cls, payload: str):
        return cls()

@dataclass
class CallSignInUseRequest(ServerRequest):
    SIGNIFIER = "U"
    callsign: int

    @classmethod
    def _from_payload_str(cls, payload: str):
        callsign = int(payload)
        return cls(callsign=callsign)

@dataclass
class CallSignsUpdateRequest(ServerRequest):
    SIGNIFIER = "C"
    callsigns: list[int]

    @classmethod
    def _from_payload_str(cls, payload: str):
        callsigns = super()._parse_comma_separated_ints(payload)
        return cls(callsigns=callsigns)

SERVER_REQUEST_TYPES = {
    cls.SIGNIFIER: cls
    for cls in ServerRequest.__subclasses__()
}
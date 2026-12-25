# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
import logging
import os

from dotenv import load_dotenv

import asyncio

from bot.bot import Bot
from bot.definitions import DefinitionDictionary
from protocol.client import DSCRClient, DSCRConfig

load_dotenv()

async def main():
    logging.basicConfig(level=logging.INFO)

    ws_url = os.getenv("DSCR_WS_URL")
    callsigns = os.getenv("DSCR_CALLSIGNS")
    defs_file_name = os.getenv("DSCR_DEFS_PATH")
    channel = os.getenv("DSCR_CHANNEL")

    if ws_url is None or callsigns is None or defs_file_name is None or channel is None:
        raise ValueError("Wrong config")

    callsigns_dec = list(map(lambda x: int(x, base=8), callsigns.split(",")))

    config = DSCRConfig(ws_url, callsigns_dec)
    client = DSCRClient(config)
    defs = DefinitionDictionary.from_file(defs_file_name)
    bot = Bot(client, defs, channel=int(channel))

    await bot.inf_process()

if __name__ == "__main__":
    asyncio.run(main())

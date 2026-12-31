# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
import json
import logging
import os
import sys

from dotenv import load_dotenv

import asyncio

from bot.bot import Bot
from bot.transmits import DefinitionDict, GameTxDict
from dscr_client.client import DSCRClient, DSCRConfig

load_dotenv()


def configure_logging():
    dscr = logging.getLogger("dscr")
    bot = logging.getLogger("bot42")

    formatter = logging.Formatter("%(levelname)s [%(name)s] %(message)s")

    console_handler = logging.StreamHandler(sys.stdout)

    file_handler = logging.FileHandler(filename=".local/dscr_bot42.log")

    for handler in console_handler, file_handler:
        handler.setLevel(logging.INFO)
        handler.setFormatter(formatter)

    for logger in dscr, bot:
        logger.setLevel(logging.INFO)
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)



async def main():
    configure_logging()

    # todo function for config
    ws_url = os.getenv("DSCR_WS_URL")
    callsigns = os.getenv("DSCR_CALLSIGNS")
    channel = os.getenv("DSCR_CHANNEL")

    if ws_url is None or callsigns is None or channel is None:
        raise ValueError("Wrong config")
    callsigns_dec = list(map(lambda x: int(x, base=8), callsigns.split(",")))

    defs_filename = os.getenv("DSCR_DEFS_PATH")
    aster_client_library_filename = os.getenv("DSCR_ASTERCLIENT_LIBRARY_PATH")
    aster_client_library_directories = os.getenv("DSCR_ASTERCLIENT_LIBRARY_DIRS")
    game_txs_filename = os.getenv("DSCR_GAME_TXS_PATH")


    config = DSCRConfig(ws_url, callsigns_dec)
    client = DSCRClient(config)
    if game_txs_filename:
        game_txs = GameTxDict()
        game_txs.parse_from_custom_json(game_txs_filename)
    else:
        game_txs = None

    defs = DefinitionDict()
    if aster_client_library_filename and aster_client_library_directories:
        for directory in aster_client_library_directories.split(","):
            defs.export_from_asterclient_library(aster_client_library_filename, directory)
    if defs_filename:
        defs.export_from_custom_file(defs_filename)

    bot = Bot(client, defs, prefixes=[[-258, 42, -2], [-4200]], channel=int(channel), game_txs=game_txs)

    await bot.inf_process()

if __name__ == "__main__":
    asyncio.run(main())

import asyncio

from bot.bot import Bot
from bot.definitions import DefinitionDictionary
from protocol.client import DSCRClient, DSCRConfig

async def main():
    config = DSCRConfig("wss://dscr-relay.dixonary.co.uk", [int("42", base=8), int("4242", base=8), int("4200", base=8)])
    client = DSCRClient(config)
    defs = DefinitionDictionary.from_file(".local/definitions.json")
    bot = Bot(client, defs, channel=42)

    await bot.inf_process()

if __name__ == "__main__":
    asyncio.run(main())

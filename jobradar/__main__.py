import asyncio
from jobradar.db.init import init_db
from jobradar.config import settings
from jobradar.services.ingest import ingest_all

def main():
    init_db(); print(asyncio.run(ingest_all()))
    if settings.telegram_bot_token:
        from jobradar.bot.telegram import build_app
        build_app().run_polling()

if __name__ == "__main__": main()

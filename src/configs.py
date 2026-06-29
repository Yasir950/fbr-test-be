from os import environ as env
from dotenv import load_dotenv, find_dotenv
import inspect
import logging

logging.basicConfig(level=logging.WARNING, format=f"%(asctime)s [%(name)s] [%(levelname)s] [%(filename)s] [%(lineno)d] [%(funcName)s] [%(message)s]")
logger = logging.getLogger("API")
logger.setLevel(logging.DEBUG)

ENV_FILE = find_dotenv()
if ENV_FILE:
    load_dotenv(ENV_FILE)

DISABLE_REQUEST_LOGS = env.get("DISABLE_REQUEST_LOGS", None)


class MongoDbConfig:
    HOST = env.get("MONGODB_HOST", "127.0.0.1")
    PORT = int(env.get("MONGODB_PORT", "27017"))
    CONNECTION_STRING = f"mongodb://{HOST}:{PORT}"
    DATABASE = env.get("DATABASE", "di_db")
    LOGS_DATABASE = env.get("LOGS_DATABASE", "di_logs")


if __name__ == '__main__':
    for member in inspect.getmembers(MongoDbConfig):
        if not member[0].startswith('_'):
            print(f"MONGODB_{member[0]}: {member[1]}")

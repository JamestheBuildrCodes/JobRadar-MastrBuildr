from .ats import ATSConnector
from .base import Connector, ConnectorUnavailable, RawItem, TransientError
from .rss import RSSConnector
from .telegram import TelegramConnector
from .website import UrlListConnector, WebsiteConnector

REGISTRY = {"rss": RSSConnector, "website": WebsiteConnector, "ats": ATSConnector, "telegram": TelegramConnector, "url": UrlListConnector}

def get_connector(kind: str) -> Connector:
    return REGISTRY[kind]()

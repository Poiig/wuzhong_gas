"""吴中燃气 HTTP 客户端：按 CustomerGuid 拉个人信息与缴费记录 HTML。"""
from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from const import DEFAULT_BASE_URL


class WuzhongGasClient:
    """薄封装：无登录 Cookie，GUID 即查询钥匙（与微信端缴费/个人信息页一致）。"""

    def __init__(
        self,
        customer_guid: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 20.0,
        user_agent: str = (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 "
            "MicroMessenger/8.0.0"
        ),
    ):
        self.customer_guid = customer_guid.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.user_agent = user_agent

    def _get(self, path: str, params: Optional[dict] = None) -> str:
        query = urlencode(params or {}, doseq=True)
        url = f"{self.base_url}/{path.lstrip('/')}"
        if query:
            url = f"{url}?{query}"
        req = Request(url, headers={"User-Agent": self.user_agent, "Accept": "text/html"})
        with urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
        text = raw.decode(charset, errors="replace")
        logging.debug("GET %s -> %d bytes", url, len(text))
        return text

    def fetch_charge_list_html(self) -> str:
        return self._get(
            "ResCopyChargeList.aspx",
            {"CustomerGuid": self.customer_guid, "SearchType": ""},
        )

    def fetch_my_detail_html(self) -> str:
        return self._get("MyDetail.aspx", {"CustomerGuid": self.customer_guid})

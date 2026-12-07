"""Lee páginas con el Edge de la sesión (Crawl4AI conectado por CDP)."""
from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig

from app import config
from app.core.edge_browser import launch_edge


class CrawlError(Exception):
    pass


class EdgeCrawler:
    def __init__(self):
        self.profile = config.EDGE_REAL_USER_DATA if config.BROWSER_MODE == "real" else config.EDGE_DEDICATED_PROFILE
        self.port = config.EDGE_DEBUG_PORT
        self._cm = None
        self._crawler = None
        self._run_cfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, wait_until="domcontentloaded",
                                         delay_before_return_html=2.0, page_timeout=60000)

    async def __aenter__(self):
        launch_edge(self.profile, self.port)
        cfg = BrowserConfig(cdp_url=f"http://127.0.0.1:{self.port}", headless=False, verbose=False)
        self._cm = AsyncWebCrawler(config=cfg)
        self._crawler = await self._cm.__aenter__()
        return self

    async def __aexit__(self, *exc):
        await self._cm.__aexit__(*exc)

    async def get_html(self, url: str) -> str:
        r = await self._crawler.arun(url=url, config=self._run_cfg)
        if not r.success:
            raise CrawlError(f"No se pudo leer {url}: {r.error_message}")
        return r.html or ""

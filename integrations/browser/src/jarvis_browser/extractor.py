from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse

from jarvis_browser_contracts.models import (
    FragmentType,
    WebBlock,
    WebDocument,
    WebHeading,
    WebLink,
    WebPageRef,
    utc_now,
)

# Fixed backend-owned extraction script. Do not accept caller-supplied JS.
EXTRACT_DOCUMENT_JS = r"""
() => {
  const SKIP_TAGS = new Set([
    "SCRIPT", "STYLE", "NOSCRIPT", "NAV", "FOOTER", "TEMPLATE", "SVG", "IFRAME"
  ]);
  const SKIP_RE = /(cookie|consent|banner|advert|adsbygoogle|promo|newsletter|sidebar)/i;

  function isHidden(el) {
    if (!el || el.nodeType !== 1) return true;
    const st = window.getComputedStyle(el);
    if (!st) return false;
    if (st.display === "none" || st.visibility === "hidden" || st.opacity === "0") return true;
    if (el.getAttribute("aria-hidden") === "true") return true;
    if (el.hasAttribute("hidden")) return true;
    return false;
  }

  function shouldSkip(el) {
    if (!el || el.nodeType !== 1) return true;
    if (SKIP_TAGS.has(el.tagName)) return true;
    const id = el.id || "";
    const cls = (typeof el.className === "string" ? el.className : "") || "";
    const role = el.getAttribute("role") || "";
    if (SKIP_RE.test(id) || SKIP_RE.test(cls) || SKIP_RE.test(role)) return true;
    if (isHidden(el)) return true;
    return false;
  }

  function root() {
    return (
      document.querySelector("main") ||
      document.querySelector("article") ||
      document.querySelector("[role='main']") ||
      document.body
    );
  }

  const title = (document.title || "").trim();
  const lang = (document.documentElement && document.documentElement.lang) || null;
  const headings = [];
  const blocks = [];
  const links = [];
  const seenLinks = new Set();

  if (title) {
    blocks.push({ fragment_type: "title", text: title });
  }

  const scope = root();
  if (!scope) {
    return { title, headings, blocks, links, language: lang };
  }

  const walker = document.createTreeWalker(scope, NodeFilter.SHOW_ELEMENT, {
    acceptNode(node) {
      if (shouldSkip(node)) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    }
  });

  let node = scope;
  while (node) {
    if (!shouldSkip(node)) {
      const tag = node.tagName;
      const text = (node.innerText || node.textContent || "").replace(/\s+/g, " ").trim();
      if (/^H[1-6]$/.test(tag) && text) {
        const level = parseInt(tag.slice(1), 10);
        headings.push({ level, text });
        blocks.push({ fragment_type: "heading", text });
      } else if (tag === "P" && text) {
        blocks.push({ fragment_type: "paragraph", text });
      } else if ((tag === "LI") && text) {
        blocks.push({ fragment_type: "list_item", text });
      } else if ((tag === "PRE" || tag === "CODE") && text) {
        blocks.push({ fragment_type: "code_block", text });
      } else if (tag === "TD" || tag === "TH") {
        if (text) blocks.push({ fragment_type: "table_text", text });
      } else if (tag === "A") {
        const href = node.href || node.getAttribute("href") || "";
        const ltext = text || href;
        if (href && !seenLinks.has(href)) {
          seenLinks.add(href);
          links.push({ href, text: ltext });
          if (ltext) blocks.push({ fragment_type: "link", text: ltext });
        }
      }
    }
    node = walker.nextNode();
  }

  return { title, headings, blocks, links, language: lang };
}
"""


_SKIP_TAGS = frozenset(
    {"script", "style", "noscript", "nav", "footer", "template", "svg", "iframe"}
)
_SKIP_RE = re.compile(
    r"(cookie|consent|banner|advert|adsbygoogle|promo|newsletter|sidebar)",
    re.I,
)


class _DocumentHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.language: str | None = None
        self.headings: list[WebHeading] = []
        self.blocks: list[WebBlock] = []
        self.links: list[tuple[str, str]] = []
        self._capture_title = False
        self._skip_depth = 0
        self._in_mainish = False
        self._mainish_depth = 0
        self._text_buf: list[str] = []
        self._current_tag: str | None = None
        self._current_href: str | None = None
        self._prefer_main = False
        self._saw_main = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attr = {k.lower(): (v or "") for k, v in attrs}
        if tag_l == "html" and attr.get("lang"):
            self.language = attr["lang"]
        if self._skip_depth:
            self._skip_depth += 1
            return
        id_cls = f"{attr.get('id', '')} {attr.get('class', '')} {attr.get('role', '')}"
        if tag_l in _SKIP_TAGS or _SKIP_RE.search(id_cls):
            self._skip_depth = 1
            return
        if tag_l in {"main", "article"} or attr.get("role") == "main":
            self._saw_main = True
            self._in_mainish = True
            self._mainish_depth = 1
            self._prefer_main = True
            return
        if self._in_mainish:
            self._mainish_depth += 1
        if tag_l == "title":
            self._capture_title = True
            self._text_buf = []
            return
        if tag_l in {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "pre", "code", "td", "th", "a"}:
            self._current_tag = tag_l
            self._current_href = attr.get("href") if tag_l == "a" else None
            self._text_buf = []

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if self._skip_depth:
            self._skip_depth -= 1
            return
        if self._in_mainish:
            self._mainish_depth -= 1
            if self._mainish_depth <= 0:
                self._in_mainish = False
                self._mainish_depth = 0
        if tag_l == "title" and self._capture_title:
            self.title_parts.append("".join(self._text_buf).strip())
            self._capture_title = False
            self._text_buf = []
            return
        if self._current_tag == tag_l:
            text = re.sub(r"\s+", " ", "".join(self._text_buf)).strip()
            if self._should_accept() and text:
                self._emit(tag_l, text, self._current_href)
            self._current_tag = None
            self._current_href = None
            self._text_buf = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._capture_title or self._current_tag:
            self._text_buf.append(data)

    def _should_accept(self) -> bool:
        if not self._prefer_main:
            return True
        # If a main/article existed, only keep content collected while inside it
        # (plus title which is handled separately).
        return self._in_mainish or self._mainish_depth > 0 or not self._saw_main

    def _emit(self, tag: str, text: str, href: str | None) -> None:
        if tag.startswith("h") and len(tag) == 2 and tag[1].isdigit():
            level = int(tag[1])
            self.headings.append(WebHeading(level=level, text=text))
            self.blocks.append(WebBlock(fragment_type=FragmentType.HEADING, text=text))
        elif tag == "p":
            self.blocks.append(WebBlock(fragment_type=FragmentType.PARAGRAPH, text=text))
        elif tag == "li":
            self.blocks.append(WebBlock(fragment_type=FragmentType.LIST_ITEM, text=text))
        elif tag in {"pre", "code"}:
            self.blocks.append(WebBlock(fragment_type=FragmentType.CODE_BLOCK, text=text))
        elif tag in {"td", "th"}:
            self.blocks.append(WebBlock(fragment_type=FragmentType.TABLE_TEXT, text=text))
        elif tag == "a" and href:
            self.links.append((href, text))
            self.blocks.append(WebBlock(fragment_type=FragmentType.LINK, text=text or href))


def extract_from_html(
    html: str,
    *,
    url: str = "about:blank",
    status_code: int | None = 200,
    redirect_count: int = 0,
) -> WebDocument:
    parser = _DocumentHTMLParser()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:
        # Best-effort fallback for malformed HTML.
        title_m = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.I | re.S)
        title = re.sub(r"\s+", " ", title_m.group(1)).strip() if title_m else ""
        page = _page_ref(url, title=title, status_code=status_code, redirect_count=redirect_count)
        return WebDocument(page=page, title=title, language=None)

    title = " ".join(t for t in parser.title_parts if t).strip()
    if title:
        parser.blocks.insert(0, WebBlock(fragment_type=FragmentType.TITLE, text=title))

    origin = _origin(url)
    links = [
        WebLink(href=urljoin(url, href), text=text, origin=_origin(urljoin(url, href)) or origin)
        for href, text in parser.links
    ]
    page = _page_ref(url, title=title, status_code=status_code, redirect_count=redirect_count)
    return WebDocument(
        page=page,
        title=title,
        headings=parser.headings,
        blocks=parser.blocks,
        links=links,
        language=parser.language,
        extracted_at=utc_now(),
        metadata={"extractor": "stdlib_html_parser"},
    )


def document_from_extract_payload(
    payload: dict[str, Any],
    *,
    url: str,
    final_url: str | None = None,
    status_code: int | None = 200,
    redirect_count: int = 0,
) -> WebDocument:
    final = final_url or url
    title = str(payload.get("title") or "")
    language = payload.get("language")
    language_s = str(language) if language else None
    headings = [
        WebHeading(level=int(h.get("level", 1)), text=str(h.get("text") or ""))
        for h in (payload.get("headings") or [])
        if isinstance(h, dict) and str(h.get("text") or "").strip()
    ]
    blocks: list[WebBlock] = []
    for b in payload.get("blocks") or []:
        if not isinstance(b, dict):
            continue
        text = str(b.get("text") or "").strip()
        if not text:
            continue
        ft_raw = str(b.get("fragment_type") or "paragraph")
        try:
            ft = FragmentType(ft_raw)
        except ValueError:
            ft = FragmentType.PARAGRAPH
        blocks.append(WebBlock(fragment_type=ft, text=text))
    origin = _origin(final)
    links = [
        WebLink(
            href=str(link.get("href") or ""),
            text=str(link.get("text") or ""),
            origin=_origin(str(link.get("href") or "")) or origin,
        )
        for link in (payload.get("links") or [])
        if isinstance(link, dict) and str(link.get("href") or "").strip()
    ]
    page = _page_ref(url, title=title, status_code=status_code, redirect_count=redirect_count, final_url=final)
    return WebDocument(
        page=page,
        title=title,
        headings=headings,
        blocks=blocks,
        links=links,
        language=language_s,
        extracted_at=utc_now(),
        metadata={"extractor": "playwright_evaluate"},
    )


def _origin(url: str) -> str:
    try:
        p = urlparse(url)
        if p.scheme and p.netloc:
            return f"{p.scheme}://{p.netloc}"
    except Exception:
        return ""
    return ""


def _page_ref(
    url: str,
    *,
    title: str = "",
    status_code: int | None = None,
    redirect_count: int = 0,
    final_url: str | None = None,
) -> WebPageRef:
    final = final_url or url
    return WebPageRef(
        url=url,
        normalized_url=final,
        origin=_origin(final),
        title=title,
        status_code=status_code,
        mime_type="text/html",
        final_url=final,
        redirect_count=redirect_count,
        url_hash="",
        loaded_at=utc_now(),
    )

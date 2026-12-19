import time
import re
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional

from bs4 import BeautifulSoup
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
import pandas as pd

from src.session_manager import SessionManager


# ─── Data Structures ─────────────────────────────────────────────────

@dataclass
class RawPost:
    raw_html: str
    post_url: str
    scraped_at: datetime = field(default_factory=datetime.now)


@dataclass
class Movie:
    title: Optional[str]
    year: Optional[int]
    imdb_score: Optional[float]
    genre: Optional[str]
    post_url: str
    scraped_at: datetime
    cluster_label: Optional[int] = None
    cluster_name: Optional[str] = None


# ─── Main Crawler Class ──────────────────────────────────────────────

class RubikaCrawler:

    def __init__(
        self,
        session: SessionManager,
        channel_urls: list,
        max_posts: int = 200,
        scroll_pause: float = 2.5,
    ):
        self.session = session
        self.driver = session.driver
        self.wait = WebDriverWait(self.driver, 15)
        self.channel_urls = channel_urls
        self.max_posts = max_posts
        self.scroll_pause = scroll_pause
        self._raw_posts: list = []

        # Data Health Tracking
        self.stats = {
            "scanned": 0,
            "defective": 0,
            "duplicates": 0,
            "valid": 0,
        }

    # ─── Main Execution ──────────────────────────────────────────────

    def scroll_and_collect(self) -> None:
        for url in self.channel_urls:
            channel_name = url.rstrip("/").split("/")[-1]
            print(f"\n📡 Crawling channel: {channel_name}")

            if not self._search_channel(channel_name):
                print(f"  ⚠ Channel {channel_name} not found.")
                continue

            if not self._click_channel(channel_name):
                print("  ⚠ Could not enter the channel.")
                continue

            self._scroll_and_collect_posts()

    # ─── Navigation ──────────────────────────────────────────────────

    def _go_to_messenger(self) -> None:
        try:
            iframe = self.driver.find_element(By.TAG_NAME, "iframe")
            self.driver.switch_to.frame(iframe)
            already = self.driver.find_elements(
                By.CSS_SELECTOR, "input[placeholder*='جستجو']"
            )
            self.driver.switch_to.default_content()
            if already:
                return
        except Exception:
            self.driver.switch_to.default_content()

        try:
            btns = self.driver.find_elements(
                By.XPATH,
                "//*[contains(@aria-label,'پیام رسان')]",
            )
            if btns:
                self.driver.execute_script("arguments[0].click();", btns[0])
                time.sleep(2)
        except Exception:
            pass

    def _search_channel(self, channel_name: str) -> bool:
        try:
            try:
                iframe = self.wait.until(
                    EC.presence_of_element_located((By.TAG_NAME, "iframe"))
                )
                self.driver.switch_to.frame(iframe)
                time.sleep(2)
                print("  ✔ Entered iframe.")
            except Exception:
                print("  ⚠ No iframe found.")

            search = self.wait.until(
                EC.element_to_be_clickable(
                    (By.CSS_SELECTOR, "input[placeholder*='جستجو']")
                )
            )
            self.driver.execute_script("arguments[0].click();", search)
            search.send_keys(channel_name)
            time.sleep(3)
            print(f"  ✔ Searched for: {channel_name}")
            return True

        except Exception as e:
            print(f"  ⚠ Search failed: {e}")
            return False

    def _click_channel(self, channel_name: str) -> bool:
        try:
            time.sleep(2)
            self.driver.switch_to.default_content()

            try:
                iframe = self.driver.find_element(By.TAG_NAME, "iframe")
                self.driver.switch_to.frame(iframe)
            except Exception:
                pass

            search = self.driver.find_element(
                By.CSS_SELECTOR, "input[placeholder*='جستجو']"
            )
            search_location = search.location
            search_size = search.size

            self.driver.switch_to.default_content()
            actions = ActionChains(self.driver)

            iframe = self.driver.find_element(By.TAG_NAME, "iframe")
            iframe_location = iframe.location

            click_x = iframe_location["x"] + search_location["x"] + search_size["width"] / 2
            click_y = iframe_location["y"] + search_location["y"] + 160

            actions.move_by_offset(click_x, click_y).click().perform()
            time.sleep(4)

            self.driver.switch_to.frame(iframe)
            posts = self.driver.find_elements(
                By.CSS_SELECTOR, "div.bubbles-group, div.bubble"
            )

            return len(posts) > 0

        except Exception as e:
            print(f"  ⚠ Click failed: {e}")
            return False

    # ─── Scrolling & Collection ──────────────────────────────────────

    def _find_scroll_container(self):
        try:
            el = self.driver.execute_script("""
                const post = document.querySelector(
                    'div.bubbles-group, div[data-msg-id]'
                );
                if (!post) return null;

                let node = post.parentElement;
                while (node && node !== document.body) {
                    const style = window.getComputedStyle(node);
                    const ov = style.overflowY;
                    if ((ov === 'scroll' || ov === 'auto') &&
                        node.scrollHeight > node.clientHeight + 20) {
                        return node;
                    }
                    node = node.parentElement;
                }
                return null;
            """)
            if el:
                return el
        except Exception:
            pass

        try:
            candidates = self.driver.find_elements(
                By.CSS_SELECTOR, ".scrollable-y, .scrollable"
            )
            for c in candidates:
                inner_posts = c.find_elements(
                    By.CSS_SELECTOR, "div.bubbles-group, div[data-msg-id]"
                )
                if inner_posts:
                    return c
        except Exception:
            pass

        return None

    def _scroll_up(self, container, step: int = 800) -> None:
        if container:
            self.driver.execute_script(
                "arguments[0].scrollTop = Math.max(0, arguments[0].scrollTop - arguments[1]);",
                container,
                step,
            )
        else:
            self.driver.execute_script(
                "window.scrollBy(0, -arguments[0]);", step
            )

    def _collect_visible_posts(self, seen_ids: set, seen_titles: set) -> int:
        """Collects posts while ensuring both the ID and the Movie Title are unique."""
        new_valid_found = 0
        posts = self.driver.find_elements(
            By.CSS_SELECTOR, "div.bubbles-group, div[data-msg-id]"
        )
        for post in posts:
            if len(self._raw_posts) >= self.max_posts:
                break

            try:
                msg_id = post.get_attribute("data-msg-id") or ""

                if not msg_id or msg_id in seen_ids:
                    continue

                seen_ids.add(msg_id)
                self.stats["scanned"] += 1

                html = post.get_attribute("outerHTML")
                if not html or len(html) < 50:
                    self.stats["defective"] += 1
                    continue

                parsed = self.parse_caption(html)

                if not parsed["title"] or (not parsed["year"] and not parsed["imdb_score"]):
                    self.stats["defective"] += 1
                    continue

                normalized_title = parsed["title"].strip().lower()
                if normalized_title in seen_titles:
                    self.stats["duplicates"] += 1
                    continue

                seen_titles.add(normalized_title)

                url = self._extract_post_url(post)
                self._raw_posts.append(RawPost(raw_html=html, post_url=url))
                self.stats["valid"] += 1
                new_valid_found += 1

            except Exception:
                self.stats["defective"] += 1
                continue

        return new_valid_found

    def _scroll_and_collect_posts(self) -> None:
        try:
            iframe = self.driver.find_element(By.TAG_NAME, "iframe")
            self.driver.switch_to.frame(iframe)
        except Exception:
            pass

        container = self._find_scroll_container()
        seen_ids: set = set()
        seen_titles: set = set()
        no_new_count = 0
        MAX_NO_NEW = 5

        # Heavy scrolling is about to bloat the page DOM — remember that so
        # the broadcaster knows a full refresh is actually worth doing later.
        self.session.dom_dirty = True

        print(f"\n  🎬 Starting collection (Target: {self.max_posts} valid, unique movies)...")

        self._collect_visible_posts(seen_ids, seen_titles)

        while len(self._raw_posts) < self.max_posts:
            posts = self.driver.find_elements(
                By.CSS_SELECTOR, "div.bubbles-group, div[data-msg-id]"
            )

            if not posts:
                print("  ⚠ No posts found in the channel.")
                break

            top_post = posts[0]

            try:
                self.driver.execute_script("arguments[0].scrollIntoView(true);", top_post)

                if container:
                    container.send_keys(Keys.PAGE_UP)

                time.sleep(self.scroll_pause)

            except Exception:
                self._scroll_up(container, 800)
                time.sleep(self.scroll_pause)

            new_valid_found = self._collect_visible_posts(seen_ids, seen_titles)

            if new_valid_found > 0:
                no_new_count = 0
                print(
                    f"\r  📊 Extracted unique movies: {len(self._raw_posts)}/{self.max_posts}",
                    end="",
                    flush=True,
                )
            else:
                current_seen = len(seen_ids)
                time.sleep(0.5)

                if len(seen_ids) == current_seen:
                    no_new_count += 1
                else:
                    no_new_count = 0

                if no_new_count >= MAX_NO_NEW:
                    print("\n  ↑ Reached the top of the history or no new posts loaded.")
                    break

        print(f"\n  ✔ Successfully extracted {len(self._raw_posts)} movies.")
        self.driver.switch_to.default_content()

    def _extract_post_url(self, post_element) -> str:
        try:
            link = post_element.find_element(By.TAG_NAME, "a")
            return link.get_attribute("href") or ""
        except Exception:
            return ""

    # ─── Parsing ─────────────────────────────────────────────────────

    def parse_caption(self, html: str) -> dict:
        soup = BeautifulSoup(html, "html.parser")
        raw_caption = soup.get_text(separator="\n", strip=True)

        soup_clean = BeautifulSoup(html, "html.parser")
        for tag in soup_clean.find_all(["svg", "img"]):
            tag.decompose()
        clean_caption = soup_clean.get_text(separator="\n", strip=True)

        bad_keywords = [
            "tv:",
            "performing_arts",
            "performing_a",
            "calendar",
            "calenda",
            "cloc",
            "clock",
        ]
        lines = clean_caption.split("\n")
        clean_lines = []
        for line in lines:
            line_stripped = line.strip()
            if not line_stripped:
                continue
            if any(kw in line_stripped for kw in bad_keywords):
                continue
            clean_lines.append(line_stripped)
        clean_caption = "\n".join(clean_lines)

        return {
            "title": self._extract_title(clean_caption),
            "year": self._extract_year(raw_caption),
            "imdb_score": self._extract_score(raw_caption),
            "genre": self._extract_genre(raw_caption),
        }

    def _extract_title(self, text: str) -> Optional[str]:
        lines = text.strip().split("\n")
        for line in lines:
            clean = re.sub(r"[^\w\s\-:،,.()/]", "", line).strip()
            clean = re.sub(r"\s+", " ", clean).strip()
            if len(clean) >= 2 and not clean.isdigit():
                return clean[:80]
        return None

    def _extract_year(self, text: str) -> Optional[int]:
        match = re.search(r"\b(19[5-9]\d|20[0-2]\d)\b", text)
        return int(match.group()) if match else None

    def _extract_score(self, text: str) -> Optional[float]:
        match = re.search(
            r"(?:imdb|امتیاز)[^\d]*(\d+(?:[.,]\d+)?)",
            text,
            re.IGNORECASE,
        )
        if match:
            raw = match.group(1).replace(",", ".")
            try:
                score = float(raw)
                return round(score / 10, 1) if score > 10 else score
            except Exception:
                return None
        return None

    def _extract_genre(self, text: str) -> Optional[str]:
        match = re.search(r"ژانر[:\s]*(.+?)(?:\n|محصول|مدت|$)", text)
        if match:
            genre_text = match.group(1).strip()
            first_genre = re.split(r"[،,،]", genre_text)[0].strip()
            first_genre = re.sub(r"[^\w\s\-]", "", first_genre).strip()
            return first_genre if len(first_genre) > 1 else None
        return None

    def to_dataframe(self) -> pd.DataFrame:
        if not self._raw_posts:
            return pd.DataFrame(
                columns=["title", "year", "imdb_score", "genre", "post_url", "scraped_at"]
            )

        rows = []
        for raw in self._raw_posts:
            parsed = self.parse_caption(raw.raw_html)
            rows.append({
                **parsed,
                "post_url": raw.post_url,
                "scraped_at": raw.scraped_at.isoformat(),
            })

        df = pd.DataFrame(rows)
        df["imdb_score"] = pd.to_numeric(df["imdb_score"], errors="coerce")
        df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")

        # Clean empty titles and drop duplicates one final time for safety
        df.dropna(subset=["title"], inplace=True)
        df.drop_duplicates(subset=["title"], keep="first", inplace=True)

        return df.reset_index(drop=True)

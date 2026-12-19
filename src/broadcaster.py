import time
import csv
import re
from datetime import datetime
from dataclasses import dataclass

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains

from src.config import SEND_LOG_PATH
from src.session_manager import SessionManager


@dataclass
class SendLog:
    recipient_id: str
    movie_title: str
    sent_at: str
    status: str
    mode: str


class Broadcaster:

    def __init__(self, session: SessionManager, send_delay: float = 3.0):
        self.session = session
        self.driver = session.driver
        self.wait = WebDriverWait(self.driver, 15)
        self.send_delay = send_delay
        self._logs: list = []

    # ─── Environment Reset ───────────────────────────────────────────

    def _reset_environment(self, force: bool = False) -> None:
        """Refreshes the page to clear memory bloat after heavy crawling.

        If the session's DOM was never bloated (e.g. we just opened a fresh
        browser or loaded offline CSV data, with no crawling this session),
        a full refresh is pointless and just causes a redundant extra
        home -> messenger navigation. In that case we only make sure we're
        on the messenger tab. Pass force=True for genuine recovery attempts
        (e.g. after a click/UI failure) where a refresh is actually needed
        regardless of the dirty flag.
        """
        if not force and not getattr(self.session, "dom_dirty", False):
            self.session.go_to_messenger(silent=True)
            return

        print("  🔄 Refreshing page to clear memory and reset DOM state...")
        self.driver.refresh()
        time.sleep(5)
        self.session.go_to_messenger(silent=True)
        time.sleep(2)
        self.session.dom_dirty = False

    # ─── Persian Message Builder ─────────────────────────────────────

    def build_bulk_message(self, movies: list) -> str:
        """Builds a single Persian text message containing a dynamic list of masterpieces."""
        lines = [
            "سلام! 🌟",
            "یه لیست از بهترین فیلم‌های سینمایی (شاهکارها) برات آماده کردم که حتماً باید ببینی:\n",
        ]

        for i, movie in enumerate(movies, 1):
            clean_title = str(movie.title).strip() if movie.title else "فیلم"
            year_text = ""

            if movie.year:
                en_year = str(int(movie.year))
                fa_year = en_year.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

                temp_title = clean_title.replace(en_year, "").replace(fa_year, "")
                temp_title = re.sub(r"[\(\)\[\]\-]", " ", temp_title)
                temp_title = re.sub(r"\s+", " ", temp_title).strip()

                if len(temp_title) >= 1:
                    clean_title = temp_title

                year_text = f" ({fa_year})"

            lines.append(f"{i}. 🎬 {clean_title}{year_text}")

        lines.append("\n🍿 پیشنهاد می‌کنم حتماً وقت بذاری و این فیلم‌های فوق‌العاده رو تماشا کنی!")
        return "\n".join(lines)

    # ─── ID List Broadcaster ─────────────────────────────────────────

    def send_to_list(self, target_ids: list, movies: list) -> None:
        """Searches for IDs and sends the Persian recommendation list."""
        print(f"\n📨 Initializing broadcast to {len(target_ids)} contacts...")
        self._reset_environment()

        message = self.build_bulk_message(movies)

        for i, contact_id in enumerate(target_ids, 1):
            print(f"\r  [{i}/{len(target_ids)}] Sending message to {contact_id}...", end="", flush=True)

            status = self._search_and_send(contact_id, message)
            self._log(contact_id, "Bulk Recommendation List", status, mode="list")

            time.sleep(self.send_delay)

        print("\n✔ List broadcast completed.")

    # ─── Bulk Broadcaster (Name-Targeting Loop) ──────────────────────

    def _get_valid_contact_names(self, exclude_texts: list = None) -> list:
        """Does a dry-run scroll to read and record the exact names of real contacts.

        exclude_texts: optional list of strings (e.g. the broadcast message itself)
        whose starting text should never be mistaken for a contact name — this is
        what filters out the self/echo chat that shows the just-sent message as its
        preview line.
        """
        print("  ⏳ Scanning contact list to identify real people...")

        exclude_texts = [t.strip() for t in (exclude_texts or []) if t and t.strip()]
        seen_names = []
        try:
            self.driver.switch_to.default_content()
            try:
                iframe = self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "iframe")))
                self.driver.switch_to.frame(iframe)
            except Exception:
                pass

            if not self._click_pencil_fab():
                return []
            time.sleep(1.5)

            if not self._click_new_chat_menu_item():
                self._click_back_button()
                return []
            time.sleep(2.5)

            last_scroll_pos = -1

            while True:
                contact_elements = self.driver.find_elements(By.XPATH, "//div[contains(@class, 'c-ripple')]/..")
                for c in contact_elements:
                    try:
                        size = c.size
                        if 60 <= size["height"] <= 85:
                            text = c.text.strip()

                            # Aggressive filter to exclude stray buttons and system accounts
                            bad_words = [
                                "جدید", "ایجاد", "دعوت", "جستجو", "گروه", "کانال", "پیام", "افزودن", "مخفی",
                                "ذخیره", "ربات", "bot", "پشتیبانی",
                                # official Rubika login-notification chat
                                "کاربر گرامی", "ورود به حساب", "تاریخ ورود", "اطلاع رسانی", "اطلاع‌رسانی",
                            ]

                            if not text or any(w in text.lower() for w in bad_words):
                                continue

                            name = text.split("\n")[0].strip()

                            # Reject rows whose "name" is actually a message preview
                            if not name or len(name) <= 1:
                                continue
                            if len(name) > 25:
                                continue
                            if ":" in name or any(ch.isdigit() for ch in name):
                                continue
                            if re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", name):
                                continue
                            if any(name.startswith(ex) for ex in exclude_texts):
                                continue

                            if name not in seen_names:
                                seen_names.append(name)
                    except Exception:
                        continue

                new_scroll_pos = self._scroll_contacts_down()
                time.sleep(1.0)

                if new_scroll_pos == last_scroll_pos or new_scroll_pos == -1:
                    break
                last_scroll_pos = new_scroll_pos

            self._click_back_button()
            time.sleep(0.5)
            self._click_back_button()
            time.sleep(1)

            return seen_names

        except Exception as e:
            print(f"  ⚠ Error during preflight scan: {e}")
            self._click_back_button()
            return []
        finally:
            self.driver.switch_to.default_content()

    def send_to_all_contacts(self, movies: list) -> None:
        """Sends the recommendation list by specifically targeting recorded names."""
        print("\n📋 Preparing bulk broadcast via Contacts Menu...")
        self._reset_environment()

        message = self.build_bulk_message(movies)
        first_line = message.split("\n")[0].strip()

        target_names = self._get_valid_contact_names(exclude_texts=[first_line])
        if not target_names:
            print("⚠ No valid contacts found or could not read the contact list.")
            return

        print(f"✔ Found {len(target_names)} valid contacts: {', '.join(target_names)}")
        print("🚀 Starting broadcast...")

        total_sent = 0

        for i, target_name in enumerate(target_names, 1):
            try:
                self.driver.switch_to.default_content()
                try:
                    iframe = self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "iframe")))
                    self.driver.switch_to.frame(iframe)
                except Exception:
                    pass

                if not self._click_pencil_fab():
                    self._reset_environment(force=True)
                    continue
                time.sleep(1.5)

                if not self._click_new_chat_menu_item():
                    self._click_back_button()
                    continue
                time.sleep(2.5)

                found = False
                target_contact = None
                last_scroll_pos = -1

                for _ in range(30):
                    contact_elements = self.driver.find_elements(By.XPATH, "//div[contains(@class, 'c-ripple')]/..")

                    for c in contact_elements:
                        try:
                            size = c.size
                            if 60 <= size["height"] <= 85:
                                text = c.text.strip()
                                if text:
                                    name = text.split("\n")[0].strip()
                                    if name == target_name:
                                        found = True
                                        target_contact = c
                                        break
                        except Exception:
                            continue

                    if found:
                        break

                    new_scroll = self._scroll_contacts_down()
                    time.sleep(1.5)

                    if new_scroll == last_scroll_pos or new_scroll == -1:
                        break
                    last_scroll_pos = new_scroll

                if not found:
                    print(f"\n  ⚠ Could not locate '{target_name}' on screen. Skipping.")
                    self._click_back_button()
                    time.sleep(0.5)
                    self._click_back_button()
                    continue

                print(f"\r  [{i}/{len(target_names)}] Sending to {target_name}...", end="", flush=True)

                self.driver.execute_script(
                    "arguments[0].scrollIntoView({behavior: 'auto', block: 'center'});",
                    target_contact,
                )
                time.sleep(0.5)

                try:
                    ripple = target_contact.find_element(By.CSS_SELECTOR, "div.c-ripple")
                except Exception:
                    ripple = target_contact

                chat_opened = False
                for _ in range(3):
                    try:
                        actions = ActionChains(self.driver)
                        actions.move_to_element(ripple).click().perform()
                    except Exception:
                        pass

                    self.driver.execute_script("""
                        let r = arguments[0];
                        ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(e => {
                            r.dispatchEvent(new MouseEvent(e, {bubbles: true, cancelable: true, view: window}));
                        });
                    """, ripple)

                    time.sleep(1.5)

                    try:
                        if not target_contact.is_displayed():
                            chat_opened = True
                            break
                    except Exception:
                        chat_opened = True
                        break

                if not chat_opened:
                    print(f"\n  ⚠ Click failed for '{target_name}'. Target blocked by UI. Skipping.")
                    self._click_back_button()
                    time.sleep(0.5)
                    self._click_back_button()
                    self._log(target_name, "Bulk Recommendation List", "failed", mode="bulk")
                    continue

                self._type_and_send(message)
                self._log(target_name, "Bulk Recommendation List", "sent", mode="bulk")

                total_sent += 1
                time.sleep(self.send_delay)

                self._click_back_button()
                time.sleep(0.5)

            except Exception as e:
                print(f"\n  ⚠ Failed to process '{target_name}': {e}")
                self._log(target_name, "Bulk Recommendation List", "failed", mode="bulk")

                try:
                    self._click_back_button()
                    time.sleep(1)
                    self._click_back_button()
                except Exception:
                    self._reset_environment(force=True)

                time.sleep(2)

        print(f"\n✔ Broadcast completed. Successfully sent to {total_sent} out of {len(target_names)} contacts.")

    # ─── Structural JavaScript Helpers (c-ripple based) ──────────────

    def _click_pencil_fab(self) -> bool:
        return self.driver.execute_script("""
            let ripples = document.querySelectorAll('div.c-ripple');
            for (let r of ripples) {
                let p = r.parentElement;
                let rect = p.getBoundingClientRect();
                if (Math.abs(rect.width - rect.height) <= 10 && rect.width > 45 && rect.width < 70) {
                    p.click();
                    return true;
                }
            }
            return false;
        """)

    def _click_new_chat_menu_item(self) -> bool:
        return self.driver.execute_script("""
            let ripples = document.querySelectorAll('div.c-ripple');
            let candidates = [];
            for (let r of ripples) {
                let p = r.parentElement;
                let rect = p.getBoundingClientRect();
                if (rect.height > 45 && rect.height < 70 && rect.width > 120) {
                    candidates.push(p);
                }
            }
            if (candidates.length > 0) {
                candidates[0].click();
                return true;
            }
            return false;
        """)

    def _scroll_contacts_down(self) -> int:
        return self.driver.execute_script("""
            let nodes = document.querySelectorAll('div.c-ripple');
            for (let n of nodes) {
                let p = n.parentElement;
                let rect = p.getBoundingClientRect();
                if (rect.height >= 60 && rect.height <= 85) {
                    let parent = p.parentElement;
                    while (parent && parent !== document.body) {
                        let style = window.getComputedStyle(parent);
                        if (style.overflowY === 'auto' || style.overflowY === 'scroll') {
                            parent.scrollTop += 600;
                            return Math.round(parent.scrollTop);
                        }
                        parent = parent.parentElement;
                    }
                }
            }
            return -1;
        """)

    def _click_back_button(self):
        try:
            body = self.driver.find_element(By.TAG_NAME, "body")
            body.send_keys(Keys.ESCAPE)
            time.sleep(0.5)

            back_xpaths = [
                "//*[contains(@aria-label, 'Back')]",
                "//*[contains(@class, 'back')]",
                "//*[@aria-label='بازگشت']",
                "//button[@title='بازگشت']",
            ]
            for xpath in back_xpaths:
                back_btns = self.driver.find_elements(By.XPATH, xpath)
                for btn in back_btns:
                    if btn.is_displayed():
                        self.driver.execute_script("arguments[0].click();", btn)
                        time.sleep(1)
                        return
        except Exception:
            pass

    # ─── Shared Sending Logic (ID Search) ────────────────────────────

    def _search_and_send(self, contact_id: str, message: str) -> str:
        try:
            self.driver.switch_to.default_content()
            try:
                iframe = self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "iframe")))
                self.driver.switch_to.frame(iframe)
            except Exception:
                pass

            search_box = self.wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "input[placeholder*='جستجو']"))
            )
            self.driver.execute_script("arguments[0].click(); arguments[0].focus();", search_box)
            time.sleep(0.5)

            self.driver.execute_script("""
                let input = arguments[0];
                let setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                if (setter) setter.call(input, '');
                else input.value = '';
                input.dispatchEvent(new Event('input', { bubbles: true }));
            """, search_box)

            search_box.send_keys(Keys.CONTROL + "a")
            search_box.send_keys(Keys.BACKSPACE)
            time.sleep(0.5)

            search_box.send_keys(contact_id)
            time.sleep(3.5)

            search_location = search_box.location
            search_size = search_box.size

            self.driver.switch_to.default_content()
            iframe = self.driver.find_element(By.TAG_NAME, "iframe")
            iframe_location = iframe.location

            click_x = int(iframe_location["x"] + search_location["x"] + (search_size["width"] / 2))
            click_y = int(iframe_location["y"] + search_location["y"] + 180)

            actions = ActionChains(self.driver)
            actions.w3c_actions.pointer_action.move_to_location(click_x, click_y)
            actions.w3c_actions.pointer_action.click()
            actions.perform()

            time.sleep(2)

            self.driver.switch_to.frame(iframe)
            self._type_and_send(message)
            time.sleep(1)

            self._click_back_button()

            return "sent"

        except Exception as e:
            print(f"\n  ⚠ Error sending to {contact_id}: {e}")
            self._reset_environment(force=True)
            return "failed"
        finally:
            self.driver.switch_to.default_content()

    # ─── Keyboard Control (Double Enter to Send) ─────────────────────

    def _type_and_send(self, message: str) -> None:
        time.sleep(1)

        msg_box = self.wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "div[contenteditable='true'], textarea"))
        )
        self.driver.execute_script("arguments[0].click(); arguments[0].focus();", msg_box)
        time.sleep(0.5)

        self.driver.execute_script("""
            if (!document.execCommand('insertText', false, arguments[0])) {
                arguments[1].innerText = arguments[0];
                arguments[1].dispatchEvent(new Event('input', { bubbles: true }));
            }
        """, message, msg_box)

        time.sleep(1.5)

        try:
            msg_box.send_keys(Keys.ENTER)
            time.sleep(0.5)
            msg_box.send_keys(Keys.ENTER)
            time.sleep(1.5)
        except Exception as e:
            print(f"\n  ⚠ Error pressing Enter: {e}")

    # ─── Logger ──────────────────────────────────────────────────────

    def _log(self, recipient: str, movie_title: str, status: str, mode: str) -> None:
        self._logs.append(SendLog(
            recipient_id=recipient,
            movie_title=movie_title,
            sent_at=datetime.now().isoformat(),
            status=status,
            mode=mode,
        ))

    def save_log(self) -> None:
        SEND_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        write_header = not SEND_LOG_PATH.exists()
        with open(SEND_LOG_PATH, "a", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(
                f, fieldnames=["recipient_id", "movie_title", "sent_at", "status", "mode"],
            )
            if write_header:
                writer.writeheader()
            for log in self._logs:
                writer.writerow(log.__dict__)
        print(f"\n✔ Send log saved successfully to {SEND_LOG_PATH}.")

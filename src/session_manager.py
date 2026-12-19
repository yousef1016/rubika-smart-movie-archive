import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.chrome.service import Service

from src.config import CHROMEDRIVER_PATH, PROFILE_DIR, RUBIKA_URL


class SessionManager:

    def __init__(self, headless: bool = False):
        self.driver = self._init_driver(headless)
        self.wait = WebDriverWait(self.driver, 20)
        # Tracks whether the page DOM has been bloated by heavy scrolling
        # (e.g. during a crawl). Used by the broadcaster to decide whether
        # a full page refresh is actually needed before sending messages.
        self.dom_dirty = False

    def _init_driver(self, headless: bool):
        opts = Options()
        if headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--window-size=1280,900")
        opts.add_argument(f"--user-data-dir={PROFILE_DIR}")

        # Use local chromedriver.exe if placed in project root (useful in restricted networks),
        # otherwise fall back to Selenium's built-in driver manager.
        if CHROMEDRIVER_PATH.exists():
            service = Service(executable_path=str(CHROMEDRIVER_PATH))
            return webdriver.Chrome(service=service, options=opts)
        return webdriver.Chrome(options=opts)

    def ensure_login(self) -> None:
        self.driver.get(RUBIKA_URL)
        time.sleep(4)

        # Attempt to navigate directly to the messenger silently
        self.go_to_messenger(silent=True)

        # Check if already logged in via Chrome Profile
        if self._messenger_ready():
            print("✔ Login successful — no code required.")
            return

        # Manual Login Process Instructions
        print("\n" + "=" * 44)
        print("  Browser opened for manual login.")
        print("  1. Enter your phone number.")
        print("  2. Enter the OTP code.")
        print("  3. The system will auto-detect when you are done.")
        print("=" * 44)

        print("⏳ Waiting for login completion (Max 90s)", end="")

        timeout = 90
        start_time = time.time()
        is_logged_in = False

        while time.time() - start_time < timeout:
            if self._check_login_indicators():
                is_logged_in = True
                break
            time.sleep(2)
            print(".", end="", flush=True)

        if is_logged_in:
            print("\n✔ Login detected! Session saved.")
            time.sleep(2)
            # Force navigation to messenger now that we know we are logged in
            self.go_to_messenger(silent=True)
        else:
            print("\n⚠ Login timeout! Could not detect successful login within 90 seconds.")
            print("  If you are logged in, the script may have failed to detect the UI elements.")

    def _check_login_indicators(self) -> bool:
        """Broad check to see if we've successfully passed the login screen."""
        if self._messenger_ready():
            return True

        try:
            self.driver.switch_to.default_content()
            indicators = self.driver.find_elements(
                By.XPATH,
                "//*[contains(@aria-label,'پیام رسان') or contains(text(),'پیام رسان') or contains(@aria-label,'خانه')]"
            )
            if indicators:
                return True
        except Exception:
            pass

        return False

    def _messenger_ready(self) -> bool:
        """Checks if the messenger search bar is visible inside the iframe."""
        try:
            self.driver.switch_to.default_content()
            iframe = self.driver.find_element(By.TAG_NAME, "iframe")
            self.driver.switch_to.frame(iframe)
            ready = len(self.driver.find_elements(
                By.CSS_SELECTOR, "input[placeholder*='جستجو']"
            )) > 0
            self.driver.switch_to.default_content()
            return ready
        except Exception:
            self.driver.switch_to.default_content()
            return False

    def go_to_messenger(self, silent: bool = False) -> None:
        """Navigates to the messenger tab if not already there."""
        if self._messenger_ready():
            if not silent:
                print("  ✔ Already in the messenger.")
            return

        try:
            self.driver.switch_to.default_content()
            btns = self.driver.find_elements(
                By.XPATH, "//*[contains(@aria-label,'پیام رسان') or contains(text(),'پیام رسان')]"
            )
            if btns:
                self.driver.execute_script("arguments[0].click();", btns[0])
                time.sleep(3)
                if not silent:
                    print("  ✔ Entered the messenger.")
            else:
                if not silent:
                    print("  ⚠ Messenger button not found.")
        except Exception as e:
            if not silent:
                print(f"  ⚠ Error navigating to messenger: {e}")

    def quit(self) -> None:
        self.driver.quit()

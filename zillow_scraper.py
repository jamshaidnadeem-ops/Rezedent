import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException,
    ElementClickInterceptedException, StaleElementReferenceException
)
import time
import random
import re
import csv
import gspread
from google.oauth2.service_account import Credentials
import os
import subprocess
import pyautogui

pyautogui.FAILSAFE = False   # don't throw if mouse hits corner
pyautogui.PAUSE = 0          # no automatic pause between calls

# ─── STEALTH JS PATCHES ───────────────────────────────────────────────────────
STEALTH_SCRIPTS = [
    # Hide webdriver flag
    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})",
    # Fake plugins length
    "Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3,4,5]})",
    # Fake languages
    "Object.defineProperty(navigator, 'languages', {get: () => ['en-US','en']})",
    # Fake permissions
    """
    const originalQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) => (
        parameters.name === 'notifications' ?
        Promise.resolve({ state: Notification.permission }) :
        originalQuery(parameters)
    );
    """,
    # Hide chrome automation
    "window.chrome = { runtime: {} };",
    # Fake hardware concurrency
    "Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => 8})",
    # Fake device memory
    "Object.defineProperty(navigator, 'deviceMemory', {get: () => 8})",
    # Remove cdc_ properties injected by ChromeDriver
    """
    for (let key in window) {
        if (key.startsWith('cdc_') || key.startsWith('$cdc_')) {
            delete window[key];
        }
    }
    """,
]

# ─── USER AGENTS (Windows only to match OS) ───────────────────────────────────
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/113.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/112.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/111.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:119.0) Gecko/20100101 Firefox/119.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:118.0) Gecko/20100101 Firefox/118.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:117.0) Gecko/20100101 Firefox/117.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:116.0) Gecko/20100101 Firefox/116.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 Edg/122.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36 Edg/121.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36 Edg/119.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36 Edg/118.0.0.0",
]

# ─── WINDOW SIZES (randomized to avoid fingerprinting) ────────────────────────
WINDOW_SIZES = [
    (1920, 1080), (1920, 1080), (1920, 1080),  # weighted towards most common
    (1440, 900), (1536, 864), (1366, 768),
    (2560, 1440), (1280, 800),
]


def get_chrome_major_version():
    """Detect installed Chrome major version so ChromeDriver matches the browser."""
    if os.name == "nt":
        try:
            import winreg

            registry_paths = [
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Google\Chrome\BLBeacon"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Google\Chrome\BLBeacon"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Google\Chrome\BLBeacon"),
            ]
            for hive, subkey in registry_paths:
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        version, _ = winreg.QueryValueEx(key, "version")
                        match = re.search(r"(\d+)\.", str(version))
                        if match:
                            return int(match.group(1))
                except OSError:
                    continue
        except Exception:
            pass

    chrome_dirs = [
        os.path.join(
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            "Google", "Chrome", "Application",
        ),
        os.path.join(
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            "Google", "Chrome", "Application",
        ),
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application"),
    ]
    for chrome_dir in chrome_dirs:
        if not os.path.isdir(chrome_dir):
            continue
        try:
            for entry in os.listdir(chrome_dir):
                match = re.match(r"^(\d+)\.", entry)
                if match and os.path.isdir(os.path.join(chrome_dir, entry)):
                    return int(match.group(1))
        except Exception:
            continue

    chrome_paths = [
        os.path.join(
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            "Google", "Chrome", "Application", "chrome.exe",
        ),
        os.path.join(
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            "Google", "Chrome", "Application", "chrome.exe",
        ),
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for chrome_path in chrome_paths:
        if not os.path.exists(chrome_path):
            continue
        try:
            result = subprocess.run(
                [chrome_path, "--version"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            output = (result.stdout or result.stderr or "").strip()
            match = re.search(r"(\d+)\.", output)
            if match:
                return int(match.group(1))
        except Exception:
            continue
    return None


def get_driver():
    options = uc.ChromeOptions()
    user_agent = random.choice(USER_AGENTS)
    options.add_argument(f"--user-agent={user_agent}")

    w, h = random.choice(WINDOW_SIZES)
    options.add_argument(f"--window-size={w},{h}")
    options.add_argument("--disable-notifications")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--incognito")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-infobars")
    options.add_argument("--no-first-run")
    options.add_argument("--no-service-autorun")
    options.add_argument("--password-store=basic")
    options.add_argument("--lang=en-US,en;q=0.9")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")

    chrome_version = get_chrome_major_version()
    driver_kwargs = {"options": options, "use_subprocess": True}
    if chrome_version:
        driver_kwargs["version_main"] = chrome_version
        print(f"  [Browser] Chrome major version: {chrome_version}")
    driver = uc.Chrome(**driver_kwargs)

    # Inject stealth patches on every new page load via CDP
    try:
        stealth_js = "\n".join(STEALTH_SCRIPTS)
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": stealth_js
        })
    except Exception:
        pass

    # Also run immediately on current page
    for script in STEALTH_SCRIPTS:
        try:
            driver.execute_script(script)
        except Exception:
            pass

    print(f"  [Browser] UA: {user_agent[:60]}... | Size: {w}x{h}")
    return driver


def human_delay(min_sec=1.0, max_sec=3.0):
    time.sleep(random.uniform(min_sec, max_sec))


def human_scroll(driver):
    """Simulates human-like scroll behavior with pauses."""
    total_scrolls = random.randint(2, 5)
    for _ in range(total_scrolls):
        scroll_amount = random.randint(200, 600)
        driver.execute_script(f"window.scrollBy(0, {scroll_amount});")
        time.sleep(random.uniform(0.3, 1.2))
    # Scroll back up a bit
    driver.execute_script(f"window.scrollBy(0, -{random.randint(100, 400)});")
    time.sleep(random.uniform(0.3, 0.8))


def human_mouse_wander(driver):
    """Randomly moves mouse around the page to simulate a real user."""
    try:
        actions = ActionChains(driver)
        for _ in range(random.randint(2, 5)):
            x = random.randint(200, 1200)
            y = random.randint(200, 700)
            actions.move_by_offset(random.randint(-30, 30), random.randint(-30, 30))
            time.sleep(random.uniform(0.05, 0.2))
        actions.perform()
    except Exception:
        pass


def human_mouse_move(driver, element):
    """Moves mouse to an element with slight randomness."""
    try:
        actions = ActionChains(driver)
        actions.move_to_element_with_offset(
            element,
            random.randint(-8, 8),
            random.randint(-8, 8)
        ).perform()
        time.sleep(random.uniform(0.2, 0.6))
    except Exception:
        pass


def extract_phone_number(text):
    """Strips all non-digits and returns last 10 digits."""
    if not text:
        return None
    digits = re.sub(r'\D', '', text)
    if len(digits) >= 10:
        return digits[-10:]
    return None


def click_element_safely(driver, element):
    """Clicks an element with human-like movement, multiple fallbacks."""
    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'center'});", element)
        human_delay(0.4, 0.9)
        human_mouse_move(driver, element)
        element.click()
        return True
    except ElementClickInterceptedException:
        try:
            driver.execute_script("arguments[0].click();", element)
            return True
        except Exception:
            return False
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", element)
            return True
        except Exception:
            return False


# ─── PRESS-AND-HOLD CAPTCHA SOLVER ───────────────────────────────────────────
def solve_press_and_hold_captcha(driver, max_attempts=3):
    """
    Detects and auto-solves Zillow's PerimeterX 'press and hold' CAPTCHA.
    Finds the hold button, clicks and holds for ~6 seconds with micro-wobbles
    to mimic a human finger press, then releases.
    Returns True if solved or no captcha found, False if all attempts fail.
    """
    # Selectors for the hold button (PerimeterX / DataDome variants)
    HOLD_BTN_SELECTORS = [
        # PerimeterX press-and-hold button
        (By.ID, "px-captcha"),
        (By.XPATH, "//div[@id='px-captcha']"),
        (By.XPATH, "//*[contains(@class,'px-captcha')]"),
        (By.XPATH, "//*[contains(@class,'hold-button')]"),
        (By.XPATH, "//*[contains(text(),'Press & Hold')]"),
        (By.XPATH, "//*[contains(text(),'press and hold')]"),
        (By.XPATH, "//*[contains(text(),'Hold')]//ancestor::button | //button[contains(.,'Hold')]"),
        (By.CSS_SELECTOR, "[class*='hold']"),
        (By.CSS_SELECTOR, "[id*='captcha']"),
        (By.XPATH, "//div[contains(@style,'cursor') and contains(@style,'pointer')]"),
    ]

    for attempt in range(1, max_attempts + 1):
        print(f"  [CAPTCHA] Detection attempt {attempt}/{max_attempts}...")

        # Check if captcha is present at all
        page_src = driver.page_source.lower()
        captcha_keywords = ["px-captcha", "press & hold", "press and hold", "hold button",
                            "human verification", "verify you are human", "px_jester"]
        is_captcha_page = any(kw in page_src for kw in captcha_keywords)

        if not is_captcha_page and "captcha" not in driver.title.lower():
            print("  [CAPTCHA] No captcha detected. Continuing normally.")
            return True

        print(f"  [CAPTCHA] Captcha detected! Trying to auto-solve (attempt {attempt})...")
        human_delay(1.5, 2.5)  # wait for it to fully render

        hold_btn = None
        for by, selector in HOLD_BTN_SELECTORS:
            try:
                elements = driver.find_elements(by, selector)
                if elements:
                    hold_btn = elements[0]
                    print(f"  [CAPTCHA] Found hold button via: {selector}")
                    break
            except Exception:
                continue

        if not hold_btn:
            # Last resort: find the largest clickable div that looks interactive
            try:
                all_divs = driver.find_elements(By.XPATH, "//div[@role='button'] | //div[@tabindex='0']")
                if all_divs:
                    hold_btn = all_divs[0]
                    print("  [CAPTCHA] Using fallback div as hold button.")
            except Exception:
                pass

        if not hold_btn:
            print("  [CAPTCHA] Cannot find hold button. Waiting 8s for manual solve...")
            time.sleep(8)
            continue

        try:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", hold_btn)
            human_delay(0.8, 1.5)

            hold_duration = random.uniform(9.0, 12.0)
            print(f"  [CAPTCHA] Will hold for {hold_duration:.1f}s...")

            # ── Precise screen coordinate calculation ──────────────────────────
            # Use JS to get both element viewport position AND browser window
            # position on screen — no guessing required.
            coords = driver.execute_script("""
                const r = arguments[0].getBoundingClientRect();
                return {
                    elemX:   r.left + r.width  / 2,
                    elemY:   r.top  + r.height / 2,
                    winX:    window.screenX,
                    winY:    window.screenY,
                    chrome:  window.outerHeight - window.innerHeight
                };
            """, hold_btn)

            screen_x = int(coords["winX"]    + coords["elemX"]) + random.randint(-3, 3)
            screen_y = int(coords["winY"]    + coords["chrome"] + coords["elemY"]) + random.randint(-3, 3)
            print(f"  [CAPTCHA] Target screen coords: ({screen_x}, {screen_y})")


            # ── Strategy A: pyautogui OS-level mouse hold ──────────────────────
            # Real OS mouse events — PerimeterX cannot distinguish from a human.
            pyautogui_ok = False
            try:
                # Move mouse to element naturally
                pyautogui.moveTo(screen_x, screen_y,
                                 duration=random.uniform(0.4, 0.8),
                                 tween=pyautogui.easeInOutQuad)
                time.sleep(random.uniform(0.2, 0.5))

                # Press and hold
                pyautogui.mouseDown(button='left')
                print("  [CAPTCHA] Holding button (pyautogui OS-level)...")

                # Micro-wobble while holding — purely OS-level, no WebDriver involved
                start_time = time.time()
                while time.time() - start_time < hold_duration:
                    wx = screen_x + random.uniform(-1.5, 1.5)
                    wy = screen_y + random.uniform(-1.5, 1.5)
                    pyautogui.moveTo(wx, wy, duration=random.uniform(0.05, 0.15))
                    time.sleep(random.uniform(0.1, 0.3))

                pyautogui.mouseUp(button='left')
                pyautogui_ok = True
                print("  [CAPTCHA] Released (pyautogui).")

            except Exception as pg_err:
                print(f"  [CAPTCHA] pyautogui failed ({pg_err}), falling back to ActionChains...")
                try:
                    pyautogui.mouseUp(button='left')
                except Exception:
                    pass

            if not pyautogui_ok:
                # ── Strategy B: ActionChains hold + plain sleep ────────────────
                # CRITICAL: zero new ActionChains during sleep — they reset mouse state.
                actions = ActionChains(driver)
                actions.move_to_element_with_offset(
                    hold_btn, random.randint(-4, 4), random.randint(-4, 4)
                )
                actions.pause(random.uniform(0.2, 0.4))
                actions.click_and_hold(hold_btn)
                actions.perform()
                print("  [CAPTCHA] Holding button (ActionChains)...")
                time.sleep(hold_duration)   # plain sleep — no new chains
                ActionChains(driver).release(hold_btn).perform()
                print("  [CAPTCHA] Released (ActionChains).")

            print("  [CAPTCHA] Waiting for redirect...")
            human_delay(3.0, 5.0)

            new_page_src = driver.page_source.lower()
            still_captcha = any(kw in new_page_src for kw in captcha_keywords)

            if not still_captcha:
                print("  [CAPTCHA] ✓ Captcha solved successfully!")
                return True
            else:
                print(f"  [CAPTCHA] Still on captcha page. Retrying...")
                human_delay(2.0, 4.0)

        except Exception as e:
            print(f"  [CAPTCHA] Error during hold: {e}. Retrying...")
            try:
                pyautogui.mouseUp(button='left')
            except Exception:
                pass
            try:
                ActionChains(driver).release().perform()
            except Exception:
                pass
            human_delay(2.0, 4.0)

    print("  [CAPTCHA] All auto-solve attempts failed. Waiting 20s for manual intervention...")
    time.sleep(20)
    return False


# ─── GOOGLE SHEETS INIT ───────────────────────────────────────────────────────
def init_google_sheet(sheet_name="Zillow Leads"):
    try:
        if not os.path.exists("credentials.json"):
            print("No 'credentials.json' found. Skipping Google Sheets integration.")
            return None
        scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive"
        ]
        creds = Credentials.from_service_account_file("credentials.json", scopes=scopes)
        client = gspread.authorize(creds)
        try:
            sheet = client.open(sheet_name).sheet1
        except gspread.exceptions.SpreadsheetNotFound:
            print(f"Spreadsheet '{sheet_name}' not found. Create it and share with your Service Account.")
            return None
        if not sheet.row_values(1):
            sheet.append_row(["Name", "Address", "Phone", "URL"])
        return sheet
    except Exception as e:
        print(f"Failed to initialize Google Sheets: {e}")
        return None


# ─── MAIN SCRAPER ─────────────────────────────────────────────────────────────
def check_and_solve_captcha(driver):
    """Central captcha check called before every major action."""
    page_src = driver.page_source.lower()
    title = driver.title.lower()
    captcha_triggers = ["px-captcha", "captcha", "press & hold", "press and hold",
                        "human verification", "verify you are human"]
    if any(kw in page_src or kw in title for kw in captcha_triggers):
        solve_press_and_hold_captcha(driver)
        human_delay(2.0, 4.0)


def scrape_zillow():
    print("Initializing browser...")
    driver = get_driver()
    driver.maximize_window()

    start_url = "https://www.zillow.com/ca/rentals/?searchQueryState=%7B%22isMapVisible%22%3Atrue%2C%22mapBounds%22%3A%7B%22north%22%3A44.14746689739142%2C%22south%22%3A30.027177099657717%2C%22east%22%3A-113.38501814062501%2C%22west%22%3A-125.228279859375%7D%2C%22filterState%22%3A%7B%22fr%22%3A%7B%22value%22%3Atrue%7D%2C%22fsba%22%3A%7B%22value%22%3Afalse%7D%2C%22fsbo%22%3A%7B%22value%22%3Afalse%7D%2C%22nc%22%3A%7B%22value%22%3Afalse%7D%2C%22cmsn%22%3A%7B%22value%22%3Afalse%7D%2C%22auc%22%3A%7B%22value%22%3Afalse%7D%2C%22fore%22%3A%7B%22value%22%3Afalse%7D%7D%2C%22isListVisible%22%3Atrue%2C%22mapZoom%22%3A6%2C%22usersSearchTerm%22%3A%22california%22%2C%22category%22%3A%22cat1%22%2C%22regionSelection%22%3A%5B%7B%22regionId%22%3A9%2C%22regionType%22%3A2%7D%5D%7D"

    print(f"Navigating to Zillow CA Rentals...")

    driver.get(start_url)
    print("Page loaded. Initial wait...")
    human_delay(4.0, 7.0)

    # Solve captcha immediately if shown on landing
    check_and_solve_captcha(driver)

    scraped_data = []
    csv_file = "zillow_leads.csv"
    fields = ["Name", "Address", "Phone", "URL"]

    # Build a set of already-seen phone numbers from the existing CSV
    # so we never write the same lead twice, even across restarts.
    seen_phones = set()
    if os.path.exists(csv_file):
        with open(csv_file, "r", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("Phone"):
                    seen_phones.add(row["Phone"].strip())
        print(f"  Loaded {len(seen_phones)} existing phone(s) from CSV (duplicates will be skipped).")
    else:
        # Create fresh file with headers
        with open(csv_file, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=fields).writeheader()

    sheet = init_google_sheet("Zillow Leads")
    page_num = 1

    while True:
        print(f"\n{'='*50}")
        print(f"  Scraping Page {page_num}")
        print(f"{'='*50}")

        check_and_solve_captcha(driver)
        human_scroll(driver)
        human_mouse_wander(driver)
        human_delay(2.0, 4.0)
        check_and_solve_captcha(driver)

        # Wait 3 seconds after page settles for initial cards to render
        print("  Waiting 3s for page to fully render...")
        time.sleep(3)

        # Wait for at least one listing card to appear
        try:
            WebDriverWait(driver, 15).until(
                EC.presence_of_all_elements_located((By.XPATH, "//article"))
            )
        except TimeoutException:
            print("  Listings not found within timeout. Checking for captcha...")
            check_and_solve_captcha(driver)

        # ── Incremental scroll to trigger Zillow lazy-loader ──────────────────
        # Zillow only renders new cards when they enter the viewport gradually.
        # One-shot scrollToBottom does NOT work — must scroll in small steps.
        print("  Scrolling incrementally to load all listing cards...")

        LIST_PANEL_XPATH = "//ul[.//article]"
        STEP = 300   # pixels per scroll step

        prev_count = 0
        stable_passes = 0

        while stable_passes < 3:
            # Try scrolling the panel container; fallback to window
            try:
                panel = driver.find_element(By.XPATH, LIST_PANEL_XPATH)
                panel_scroll_top = driver.execute_script("return arguments[0].scrollTop;", panel)
                panel_scroll_height = driver.execute_script("return arguments[0].scrollHeight;", panel)
                panel_client_height = driver.execute_script("return arguments[0].clientHeight;", panel)

                if panel_client_height > 0 and panel_scroll_top + panel_client_height < panel_scroll_height:
                    # Panel is scrollable and not at bottom — scroll one step
                    driver.execute_script(
                        f"arguments[0].scrollTop += {STEP};", panel
                    )
                else:
                    # Panel is either not scrollable or at bottom — scroll window instead
                    driver.execute_script(f"window.scrollBy(0, {STEP});")
            except Exception:
                driver.execute_script(f"window.scrollBy(0, {STEP});")

            time.sleep(random.uniform(0.5, 0.9))  # give lazy-loader time to render

            cards = driver.find_elements(By.XPATH, "//article")
            if not cards:
                cards = driver.find_elements(By.XPATH, "//ul//li[.//article]")

            new_count = len(cards)
            if new_count > prev_count:
                print(f"    Cards loaded: {new_count}")
                stable_passes = 0
            else:
                stable_passes += 1
            prev_count = new_count

        # Scroll back to very top before starting card loop
        try:
            panel = driver.find_element(By.XPATH, LIST_PANEL_XPATH)
            driver.execute_script("arguments[0].scrollTop = 0;", panel)
        except Exception:
            pass
        driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(1.5)

        total_cards = len(cards)
        print(f"  ✓ All cards loaded: {total_cards} listings on this page.")
        if total_cards == 0:
            print("  No cards found. Ending scrape.")
            break


        for i in range(len(cards)):
            try:
                # Re-fetch articles each iteration to avoid stale refs
                cards = driver.find_elements(By.XPATH, "//article")
                if not cards:
                    cards = driver.find_elements(By.XPATH, "//ul//li[.//article]")
                if i >= len(cards):
                    break

                card = cards[i]

                # ── Card click: target the listing image (primary strategy) ──
                # The image sits inside an <a> wrapper inside the article.
                # Clicking the <a> parent of the image opens the listing panel.
                target = None

                # Strategy 1: img with Zillow's known card image class
                for img_xpath in [
                    ".//img[contains(@class,'srp-fFBArY') or contains(@class,'srp-fwTxYo')]",
                    ".//div[contains(@class,'srp-')]//img",
                    ".//img[contains(@alt,'') and @src]",
                ]:
                    imgs = card.find_elements(By.XPATH, img_xpath)
                    if imgs:
                        # Click the <a> ancestor of the image, not the img itself
                        # (img clicks sometimes don't trigger navigation)
                        try:
                            anchor = imgs[0].find_element(By.XPATH, "./ancestor::a[1]")
                            target = anchor
                        except Exception:
                            target = imgs[0]  # fallback to img directly
                        break

                # Strategy 2: the slide anchor (CSS: [id*='slide'] > a)
                if not target:
                    anchors = card.find_elements(By.XPATH, ".//a[.//img]")
                    if anchors:
                        target = anchors[0]

                # Strategy 3: any first anchor in the card
                if not target:
                    all_anchors = card.find_elements(By.XPATH, ".//a")
                    if all_anchors:
                        target = all_anchors[0]

                # Strategy 4: click the card itself
                if not target:
                    target = card

                success = click_element_safely(driver, target)
                if not success:
                    print(f"  Card {i+1}: Could not click. Skipping.")
                    continue

                print(f"  Card {i+1}: Clicked via image/anchor.")
                human_delay(2.5, 5.0)

                # Wait for detail pane
                try:
                    WebDriverWait(driver, 7).until(
                        EC.presence_of_element_located((By.XPATH,
                            "//*[@id='search-detail-lightbox'] | //*[@data-test-id='bdp-building-title'] | //h1"
                        ))
                    )
                except TimeoutException:
                    pass

                # Find phone number
                phone_number = None
                try:
                    phone_elems = driver.find_elements(
                        By.XPATH,
                        "//*[@id='search-detail-lightbox']//a[starts-with(@href,'tel:')] | //a[starts-with(@href,'tel:')]"
                    )
                    for pe in phone_elems:
                        raw = pe.get_attribute("href")
                        if raw:
                            extracted = extract_phone_number(raw.replace("tel:", ""))
                            if extracted:
                                phone_number = extracted
                                break
                except Exception:
                    pass

                if phone_number:
                    # ── Duplicate check ──
                    if phone_number in seen_phones:
                        print(f"  Card {i+1}: Duplicate phone {phone_number}, skipping.")
                    else:
                        print(f"  Card {i+1}: ✓ Phone: {phone_number}")
                        seen_phones.add(phone_number)

                        name = "N/A"
                        try:
                            # Use only data-test-id — most precise, avoids page title bleed
                            e = driver.find_element(By.XPATH,
                                "//*[@data-test-id='bdp-building-title']"
                            )
                            name = e.text.strip()
                        except Exception:
                            pass

                        address = "N/A"
                        ADDRESS_XPATHS = [
                            "//*[@data-test-id='bdp-building-address']",
                            "//h2[@data-test-id='bdp-building-address']",
                            "//h2[@data-c11n-component='Text'][@data-test-id='bdp-building-address']",
                        ]
                        for addr_xpath in ADDRESS_XPATHS:
                            try:
                                e = driver.find_element(By.XPATH, addr_xpath)
                                val = e.text.strip()
                                if val:
                                    address = val
                                    break
                            except Exception:
                                continue

                        url = driver.current_url
                        lead = {"Name": name, "Address": address, "Phone": phone_number, "URL": url}
                        scraped_data.append(lead)
                        print(f"    → Saved: {name} | {address}")

                        with open(csv_file, "a", newline="", encoding="utf-8") as f:
                            csv.DictWriter(f, fieldnames=fields).writerow(lead)

                        if sheet:
                            try:
                                sheet.append_row([name, address, phone_number, url])
                                print("    → Saved to Google Sheets ✓")
                            except Exception as e:
                                print(f"    → Google Sheets error: {e}")
                else:
                    print(f"  Card {i+1}: No phone. Skipping.")

                # Go back to search results
                try:
                    back_btn = WebDriverWait(driver, 5).until(
                        EC.presence_of_element_located((By.XPATH,
                            "//button[@name='back-link'] | //button[contains(.,'Back to search')] | //button[contains(@class,'back-link')]"
                        ))
                    )
                    click_element_safely(driver, back_btn)
                    print(f"  Card {i+1}: Back to search.")
                except Exception:
                    try:
                        ActionChains(driver).send_keys('\ue00c').perform()
                    except Exception:
                        pass
                    if "/nj/rentals/" not in driver.current_url:
                        driver.back()

                human_delay(1.5, 3.0)

            except StaleElementReferenceException:
                print(f"  Card {i+1}: Stale element. Skipping.")
                continue
            except Exception as e:
                print(f"  Card {i+1}: Error: {e}")
                continue

        # ── Next page ──
        try:
            next_page_str = str(page_num + 1)
            next_btn = driver.find_element(By.XPATH,
                f"//a[@title='Next page'] | //a[@title='Page {next_page_str}'] | "
                f"//a[contains(@aria-label,'Next page')]"
            )
            if (next_btn.get_attribute("disabled") or
                    next_btn.get_attribute("aria-disabled") == "true"):
                print("  Pagination ended.")
                break

            next_url = next_btn.get_attribute("href")
            if next_url and "zillow.com" in next_url:
                driver.get(next_url)
            else:
                click_element_safely(driver, next_btn)

            print(f"  Moving to page {page_num + 1}...")
            page_num += 1
            human_delay(5.0, 9.0)
            check_and_solve_captcha(driver)

        except NoSuchElementException:
            print("  No next page button found. Scraping complete.")
            break
        except Exception as e:
            print(f"  Pagination error: {e}. Stopping.")
            break

    print(f"\nDone! Total leads saved: {len(scraped_data)}")
    driver.quit()


if __name__ == '__main__':
    try:
        scrape_zillow()
    except KeyboardInterrupt:
        print("\nScraping interrupted by user.")
    except Exception as e:
        print(f"\nUnexpected error: {e}")

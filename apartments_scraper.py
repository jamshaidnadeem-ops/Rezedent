import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException,
    ElementClickInterceptedException, StaleElementReferenceException,
)
import time
import random
import re
import csv
import gspread
from google.oauth2.service_account import Credentials
import os
import shutil
import subprocess
import socket
import sys
import pyautogui

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0

START_URL = "https://www.apartments.com/detroit-mi/for-rent-by-owner/?bb=goyri8o1-In8yj9xG"
START_CITY = "Detroit"
CITIES_USED_FILE = "apartments_cities_used.txt"

# Cities to rotate through via the on-page search bar (Detroit is the starting URL).
US_CITIES = [
    "Philadelphia",
    "Chicago",
    "Detroit",
    "Columbus",
    "Indianapolis",
    "Milwaukee",
    "Kansas City",
    "St. Louis",
    "Minneapolis",
    "Cleveland",
    "Cincinnati",
    "Omaha",
    "Des Moines",
    "Madison",
    "Wichita",
    "Lincoln",
]

CITY_FRBO_SLUGS = {
    "Philadelphia": "philadelphia-pa",
    "Chicago": "chicago-il",
    "Detroit": "detroit-mi",
    "Columbus": "columbus-oh",
    "Indianapolis": "indianapolis-in",
    "Milwaukee": "milwaukee-wi",
    "Kansas City": "kansas-city-mo",
    "St. Louis": "st-louis-mo",
    "Minneapolis": "minneapolis-mn",
    "Cleveland": "cleveland-oh",
    "Cincinnati": "cincinnati-oh",
    "Omaha": "omaha-ne",
    "Des Moines": "des-moines-ia",
    "Madison": "madison-wi",
    "Wichita": "wichita-ks",
    "Lincoln": "lincoln-ne",
    "Boston": "boston-ma",
}

SEARCH_INPUT_LOCATORS = [
    (By.CSS_SELECTOR, "#srp-smart-search .smart-search-input"),
    (By.CSS_SELECTOR, "#srp-smart-search div.smart-search-input[contenteditable]"),
    (By.XPATH, "/html/body/div[1]/main/section/header/div/div[2]/div[1]/div/div[1]/div/div[2]"),
    (By.XPATH, "//div[@id='srp-smart-search']//div[contains(@class,'smart-search-input')]"),
]

SEARCH_BUTTON_LOCATORS = [
    (By.CSS_SELECTOR, "#srp-smart-search button[type='submit']"),
    (By.CSS_SELECTOR, "#srp-smart-search button.smart-search-button"),
    (By.XPATH, "//div[@id='srp-smart-search']//button[contains(@class,'search')]"),
    (By.XPATH, "//div[@id='srp-smart-search']//button"),
    (By.CSS_SELECTOR, ".smart-search-glow-container button"),
]

SEARCH_SUGGESTION_LOCATORS = [
    (By.CSS_SELECTOR, "#srp-smart-search li.suggestion"),
    (By.CSS_SELECTOR, "#srp-smart-search .suggestion-item"),
    (By.XPATH, "//div[@id='srp-smart-search']//li[contains(@class,'suggestion')]"),
    (By.XPATH, "//div[@id='srp-smart-search']//*[@role='option']"),
]

# ─── STEALTH: injected on every new document via CDP ───────────────────────
# Patches automation leaks only — does not spoof UA/TLS (Akamai cross-checks those).
STEALTH_INIT_SCRIPT = r"""
(() => {
  if (window.__apartmentsStealthApplied) return;
  window.__apartmentsStealthApplied = true;

  const makeUndefined = (obj, prop) => {
    try {
      Object.defineProperty(obj, prop, { get: () => undefined, configurable: true });
    } catch (e) {}
  };

  makeUndefined(navigator, 'webdriver');

  if (!window.chrome) window.chrome = {};
  if (!window.chrome.runtime) {
    window.chrome.runtime = {
      connect: () => ({ onDisconnect: { addListener: () => {} }, onMessage: { addListener: () => {} } }),
      sendMessage: () => {},
      id: undefined,
    };
  }
  if (!window.chrome.app) {
    window.chrome.app = {
      isInstalled: false,
      InstallState: { DISABLED: 'disabled', INSTALLED: 'installed', NOT_INSTALLED: 'not_installed' },
      RunningState: { CANNOT_RUN: 'cannot_run', READY_TO_RUN: 'ready_to_run', RUNNING: 'running' },
    };
  }
  if (!window.chrome.csi) window.chrome.csi = () => ({});
  if (!window.chrome.loadTimes) {
    window.chrome.loadTimes = () => ({
      commitLoadTime: Date.now() / 1000,
      connectionInfo: 'h2',
      finishDocumentLoadTime: Date.now() / 1000,
      finishLoadTime: Date.now() / 1000,
      firstPaintAfterLoadTime: 0,
      firstPaintTime: Date.now() / 1000,
      navigationType: 'Other',
      npnNegotiatedProtocol: 'h2',
      requestTime: Date.now() / 1000 - 0.17,
      startLoadTime: Date.now() / 1000 - 0.2,
      wasAlternateProtocolAvailable: false,
      wasFetchedViaSpdy: true,
      wasNpnNegotiated: true,
    });
  }

  try {
    const originalQuery = navigator.permissions.query.bind(navigator.permissions);
    navigator.permissions.query = (parameters) => (
      parameters && parameters.name === 'notifications'
        ? Promise.resolve({ state: Notification.permission })
        : originalQuery(parameters)
    );
  } catch (e) {}

  try {
    const getParameter = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function(parameter) {
      if (parameter === 37445) return 'Google Inc. (Intel)';
      if (parameter === 37446) return 'ANGLE (Intel, Intel(R) UHD Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)';
      return getParameter.call(this, parameter);
    };
  } catch (e) {}

  for (const key of Object.keys(window)) {
    if (key.startsWith('cdc_') || key.startsWith('$cdc_') || key.includes('webdriver')) {
      try { delete window[key]; } catch (e) {}
    }
  }

  try {
    Object.defineProperty(navigator, 'maxTouchPoints', { get: () => 0, configurable: true });
    Object.defineProperty(navigator, 'vendor', { get: () => 'Google Inc.', configurable: true });
  } catch (e) {}
})();
"""

STEALTH_SCRIPTS = [STEALTH_INIT_SCRIPT]

NATIVE_LAUNCH_GRACE_SECONDS = 30
PROFILE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".chrome-apartments-profile")
DEBUG_PORT = int(os.environ.get("CHROME_DEBUG_PORT", "9222"))
LAUNCHED_DEBUG_CHROME = False

# Do not override the User-Agent. Akamai compares UA, Client Hints, and TLS
# fingerprints — a fake Chrome 122 UA on real Chrome 149 is an instant block.
WINDOW_SIZES = [
    (1920, 1080), (1920, 1080), (1920, 1080),
    (1440, 900), (1536, 864), (1366, 768),
    (2560, 1440), (1280, 800),
]

CARD_LOCATORS = [
    (By.CSS_SELECTOR, "#placardContainer > ul > li.mortar-wrapper"),
    (By.XPATH, "/html/body/div[1]/main/section/div[1]/section[2]/div[2]/ul/li[contains(@class,'mortar-wrapper')]"),
    (By.CSS_SELECTOR, "#placardContainer > ul > li:has(article.placard)"),
    (By.XPATH, "//div[@id='placardContainer']//ul/li[.//article[contains(@class,'placard')]]"),
]

NAME_LOCATORS = [
    (By.XPATH, ".//header//div[contains(@class,'property-information')]//span[contains(@class,'js-placardTitle')]"),
    (By.CSS_SELECTOR, "header .property-information .property-title span.js-placardTitle"),
    (By.XPATH, ".//span[contains(@class,'js-placardTitle') and contains(@class,'title')]"),
    (By.CSS_SELECTOR, "span.js-placardTitle.title"),
]

ADDRESS_LOCATORS = [
    (By.XPATH, ".//header//div[contains(@class,'property-address')]"),
    (By.CSS_SELECTOR, "header .property-information .property-address.js-url"),
    (By.XPATH, ".//div[contains(@class,'property-address') and contains(@class,'js-url')]"),
    (By.CSS_SELECTOR, "div.property-address.js-url.ellipsis"),
]

PHONE_LOCATORS = [
    (By.CSS_SELECTOR, "button.phone-link.js-phone"),
    (By.XPATH, ".//section[contains(@class,'placard-content')]//button[contains(@class,'phone-link')]"),
    (By.XPATH, ".//div[contains(@class,'property-actions')]//button[contains(@class,'phone-link')]//span"),
    (By.CSS_SELECTOR, "div.property-actions button.phone-link span"),
]

CLICK_LOCATORS = [
    (By.CSS_SELECTOR, "header .property-information a.property-link"),
    (By.XPATH, ".//header//div[contains(@class,'property-information')]//a[contains(@class,'property-link')]"),
    (By.CSS_SELECTOR, "a.property-link"),
    (By.CSS_SELECTOR, "article.placard"),
]


def get_chrome_executable():
    """Return the path to the local Chrome binary."""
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
        if os.path.exists(chrome_path):
            return chrome_path
    return None


def get_pid_on_debug_port(port=DEBUG_PORT):
    """Return the PID listening on Chrome's remote-debugging port, if any."""
    try:
        result = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        for line in result.stdout.splitlines():
            if f"127.0.0.1:{port}" in line and "LISTENING" in line.upper():
                parts = line.split()
                if parts:
                    return int(parts[-1])
    except Exception:
        pass
    return None


def close_debug_chrome(port=DEBUG_PORT):
    """Stop the Chrome instance bound to the remote-debugging port."""
    pid = get_pid_on_debug_port(port)
    if not pid:
        return False
    try:
        subprocess.run(
            ["taskkill", "/F", "/PID", str(pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
        time.sleep(1.5)
        return True
    except Exception:
        return False


def is_debug_port_open(port=DEBUG_PORT, host="127.0.0.1"):
    """Return True when Chrome is listening on the remote-debugging port."""
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


def wait_for_debug_port(port=DEBUG_PORT, timeout=45):
    """Wait until Chrome exposes the remote-debugging port."""
    start = time.time()
    while time.time() - start < timeout:
        if is_debug_port_open(port):
            return True
        time.sleep(0.5)
    return False


def launch_debug_chrome(port=DEBUG_PORT):
    """
    Start Chrome outside WebDriver control.
    Akamai is far less likely to block a normal Chrome launch than a WebDriver launch.
    """
    global LAUNCHED_DEBUG_CHROME

    chrome_path = get_chrome_executable()
    if not chrome_path:
        raise RuntimeError("Google Chrome was not found on this machine.")

    os.makedirs(PROFILE_DIR, exist_ok=True)
    w, h = random.choice(WINDOW_SIZES)
    launch_args = [
        chrome_path,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={PROFILE_DIR}",
        f"--window-size={w},{h}",
        "--new-window",
        "--start-maximized",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-notifications",
        "--disable-popup-blocking",
        "--disable-blink-features=AutomationControlled",
        "--disable-infobars",
        "--lang=en-US,en;q=0.9",
        "--disable-dev-shm-usage",
        START_URL,
    ]
    subprocess.Popen(
        launch_args,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    LAUNCHED_DEBUG_CHROME = True
    print(f"  [Browser] Launched Chrome externally on debug port {port}")
    time.sleep(2.5)


def get_chrome_full_version():
    """Return the installed Chrome full version string for Client Hints sync."""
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
                        if version:
                            return str(version)
                except OSError:
                    continue
        except Exception:
            pass
    major = get_chrome_major_version() or 120
    return f"{major}.0.0.0"


def sync_client_hints(driver):
    """
    Align Sec-CH-UA headers with the real installed Chrome version.
    Mismatched Client Hints vs TLS fingerprint is a common Akamai signal.
    """
    try:
        ua = driver.execute_script("return navigator.userAgent")
    except Exception:
        return

    major = str(get_chrome_major_version() or 120)
    full_version = get_chrome_full_version()

    try:
        driver.execute_cdp_cmd("Emulation.setUserAgentOverride", {
            "userAgent": ua,
            "acceptLanguage": "en-US,en;q=0.9",
            "platform": "Win32",
            "userAgentMetadata": {
                "brands": [
                    {"brand": "Chromium", "version": major},
                    {"brand": "Google Chrome", "version": major},
                    {"brand": "Not:A-Brand", "version": "99"},
                ],
                "fullVersionList": [
                    {"brand": "Chromium", "version": full_version},
                    {"brand": "Google Chrome", "version": full_version},
                    {"brand": "Not:A-Brand", "version": "99.0.0.0"},
                ],
                "fullVersion": full_version,
                "platform": "Windows",
                "platformVersion": "10.0.0",
                "architecture": "x86",
                "model": "",
                "mobile": False,
                "bitness": "64",
                "wow64": False,
            },
        })
    except Exception:
        pass


def apply_stealth(driver):
    """Apply CDP-level and JavaScript stealth patches after browser connect."""
    try:
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd("Network.setExtraHTTPHeaders", {
            "headers": {
                "Accept-Language": "en-US,en;q=0.9",
                "DNT": "1",
            },
        })
    except Exception:
        pass

    try:
        driver.execute_cdp_cmd("Emulation.setTimezoneOverride", {"timezoneId": "America/New_York"})
    except Exception:
        pass

    try:
        driver.execute_cdp_cmd("Emulation.setLocaleOverride", {"locale": "en-US"})
    except Exception:
        pass

    sync_client_hints(driver)

    try:
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": STEALTH_INIT_SCRIPT})
    except Exception:
        pass

    try:
        driver.execute_script(STEALTH_INIT_SCRIPT)
    except Exception:
        pass


def stealth_get(driver, url):
    """Navigate to a URL with stealth patches refreshed before the request."""
    apply_stealth(driver)
    driver.get(url)
    try:
        driver.execute_script(STEALTH_INIT_SCRIPT)
    except Exception:
        pass
    human_delay(1.5, 3.0)


def get_attached_driver(port=DEBUG_PORT):
    """Attach Selenium to an already-running Chrome debug session."""
    options = uc.ChromeOptions()
    options.add_experimental_option("debuggerAddress", f"127.0.0.1:{port}")
    options.add_argument("--disable-blink-features=AutomationControlled")

    chrome_version = get_chrome_major_version()
    driver_kwargs = {"options": options, "use_subprocess": False}
    if chrome_version:
        driver_kwargs["version_main"] = chrome_version
        print(f"  [Browser] Chrome major version: {chrome_version}")

    driver = uc.Chrome(**driver_kwargs)

    # Full stealth patches after attach can alter fingerprint mid-load and trigger Akamai.
    # For a freshly launched native Chrome session, defer heavy stealth until listings load.
    if not LAUNCHED_DEBUG_CHROME:
        apply_stealth(driver)

    try:
        driver.maximize_window()
    except Exception:
        pass

    focus_apartments_tab(driver)

    try:
        native_ua = driver.execute_script("return navigator.userAgent")
    except Exception:
        native_ua = "native Chrome UA"
    print(f"  [Browser] Attached via debug port | UA: {native_ua[:80]}...")
    return driver


def get_legacy_driver():
    """Fallback: let undetected-chromedriver launch Chrome directly."""
    options = uc.ChromeOptions()
    os.makedirs(PROFILE_DIR, exist_ok=True)

    w, h = random.choice(WINDOW_SIZES)
    options.add_argument(f"--window-size={w},{h}")
    options.add_argument(f"--user-data-dir={PROFILE_DIR}")
    options.add_argument("--disable-notifications")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-infobars")
    options.add_argument("--no-first-run")
    options.add_argument("--lang=en-US,en;q=0.9")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    chrome_version = get_chrome_major_version()
    driver_kwargs = {"options": options, "use_subprocess": False}
    if chrome_version:
        driver_kwargs["version_main"] = chrome_version
        print(f"  [Browser] Chrome major version: {chrome_version}")

    driver = uc.Chrome(**driver_kwargs)
    apply_stealth(driver)
    print(f"  [Browser] Legacy WebDriver launch | Size: {w}x{h}")
    return driver


def maybe_reset_profile():
    """Delete the scraper profile when --reset-profile is passed."""
    if "--reset-profile" not in sys.argv:
        return
    if os.path.isdir(PROFILE_DIR):
        shutil.rmtree(PROFILE_DIR, ignore_errors=True)
        print("  [Browser] Reset scraper Chrome profile.")
        print(
            "  [WARN] --reset-profile clears Akamai trust cookies. "
            "If you see Access Denied, refresh manually in Chrome — do not reset again."
        )


def get_driver():
    """
    Preferred path: attach to Chrome launched outside WebDriver.
    Use --legacy only if debug attach fails on your machine.
    """
    global LAUNCHED_DEBUG_CHROME

    maybe_reset_profile()

    if "--legacy" in sys.argv:
        return get_legacy_driver()

    port = DEBUG_PORT

    if "--reset-profile" in sys.argv and is_debug_port_open(port):
        print("  [Browser] Closing stale Chrome from prior debug session...")
        close_debug_chrome(port)
        for _ in range(20):
            if not is_debug_port_open(port):
                break
            time.sleep(0.5)

    if is_debug_port_open(port):
        print(f"  [Browser] Reusing Chrome already listening on port {port}")
        LAUNCHED_DEBUG_CHROME = False
    else:
        print("  [Browser] Starting Chrome in human mode (no WebDriver launch)...")
        launch_debug_chrome(port)
        if not wait_for_debug_port(port):
            raise RuntimeError(
                f"Chrome debug port {port} did not open. "
                "Close all Chrome windows and run again."
            )

    return get_attached_driver(port)


def safe_driver_shutdown(driver):
    """Close only the Chrome instance this script launched."""
    if LAUNCHED_DEBUG_CHROME:
        try:
            driver.quit()
        except Exception:
            pass
    else:
        print("  Left your Chrome window open (attached session only).")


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


def focus_apartments_tab(driver):
    """Switch to an open apartments.com tab if Chrome opened it in the background."""
    try:
        current = driver.current_window_handle
        for handle in driver.window_handles:
            driver.switch_to.window(handle)
            if "apartments.com" in (driver.current_url or ""):
                return True
        driver.switch_to.window(current)
    except Exception:
        pass
    return False


def listings_visible(driver):
    """Return True when search-result placards are rendered on the page."""
    try:
        focus_apartments_tab(driver)
        selectors = [
            "#placardContainer article.placard",
            "#placardContainer ul li.mortar-wrapper article.placard",
            "article.placard",
            "#placardContainer ul li.mortar-wrapper",
        ]
        for selector in selectors:
            cards = driver.find_elements(By.CSS_SELECTOR, selector)
            if cards:
                return True
        return False
    except Exception:
        return False


def is_access_denied(driver):
    """Return True only on Akamai hard-block pages — not when listings are already shown."""
    try:
        if listings_visible(driver):
            return False

        title = (driver.title or "").strip().lower()
        current_url = (driver.current_url or "").lower()
        if "errors.edgesuite.net" in current_url:
            return True
        if title == "access denied":
            return True

        page_src = (driver.page_source or "").lower()
        return (
            "don't have permission to access" in page_src
            and "placardcontainer" not in page_src
        )
    except Exception:
        return False


def ensure_site_access(driver, target_url, max_wait=600, prefer_manual=False):
    """
    Make sure the FRBO results page is reachable.
    Waits for the user to manually recover from Akamai, then auto-continues
    as soon as listing cards appear (e.g. after a manual refresh).

  When prefer_manual is True (native Chrome launch), WebDriver must not call
  driver.get() or refresh() — that navigation pattern is what triggers Akamai.
    """
    focus_apartments_tab(driver)

    if listings_visible(driver):
        print("  [OK] Listings already visible.")
        return True

    if prefer_manual:
        print(
            "  [Browser] Waiting for native Chrome to finish loading "
            f"({NATIVE_LAUNCH_GRACE_SECONDS}s, no bot navigation)..."
        )
        grace_start = time.time()
        while time.time() - grace_start < NATIVE_LAUNCH_GRACE_SECONDS:
            focus_apartments_tab(driver)
            if listings_visible(driver):
                print("  [OK] Listings loaded.")
                return True
            time.sleep(2)

    if listings_visible(driver):
        print("  [OK] Listings already visible.")
        return True

    if is_access_denied(driver):
        print(
            "  [BLOCKED] Access Denied — refresh the page yourself in Chrome.\n"
            "  Manual refresh often works; bot-driven refresh usually makes it worse."
        )
    elif not prefer_manual:
        print(f"  Opening search page: {target_url}")
        try:
            stealth_get(driver, target_url)
            dismiss_cookie_banner(driver)
            check_and_solve_captcha(driver)
            focus_apartments_tab(driver)
        except Exception:
            pass

        if listings_visible(driver):
            print("  [OK] Listings loaded.")
            return True

    print("\n  [!] Waiting for you to reach the listings page in Chrome.")
    print("    1. If you see Access Denied, click refresh in Chrome (not in the terminal)")
    print("    2. Sign in / pass any checks if needed")
    print("    3. Open or refresh the for-rent-by-owner results page")
    print(f"       {target_url}")
    print("    4. Wait until listing cards appear")
    print(f"  The bot will auto-continue as soon as cards are detected (up to {max_wait // 60} min).\n")

    start = time.time()
    last_status = 0
    while time.time() - start < max_wait:
        try:
            focus_apartments_tab(driver)
            if listings_visible(driver):
                print("  [OK] Listings detected. Starting scrape.\n")
                return True

            elapsed = int(time.time() - start)
            if elapsed - last_status >= 15:
                print(
                    f"  ... still waiting ({elapsed}s / {max_wait}s) — "
                    "refresh the page if listings are already visible"
                )
                last_status = elapsed
        except Exception:
            pass
        time.sleep(2)

    print("\n  Auto-wait finished. Press Enter when listing cards are visible.")
    while True:
        try:
            focus_apartments_tab(driver)
            if listings_visible(driver):
                print("  [OK] Listings detected. Starting scrape.\n")
                return True
            input("  Press Enter after listings are visible (Ctrl+C to quit)... ")
        except KeyboardInterrupt:
            return False


def dismiss_cookie_banner(driver):
    """Accept common cookie/consent banners so later navigation looks normal."""
    cookie_locators = [
        (By.CSS_SELECTOR, "button#onetrust-accept-btn-handler"),
        (By.CSS_SELECTOR, "button[aria-label*='Accept']"),
        (By.XPATH, "//button[contains(.,'Accept All')]"),
        (By.XPATH, "//button[contains(.,'Accept')]"),
    ]
    for by, selector in cookie_locators:
        try:
            btn = driver.find_element(by, selector)
            if btn.is_displayed():
                click_element_safely(driver, btn)
                human_delay(0.5, 1.0)
                return
        except Exception:
            continue


def warm_up_and_navigate(driver, target_url):
    """
    Visit the homepage first to build cookies and a normal browsing pattern.
    Jumping straight to a deep search URL is a common bot signal on Akamai.
    """
    print("  Warming up on apartments.com homepage...")
    stealth_get(driver, "https://www.apartments.com/")

    if is_access_denied(driver):
        return False

    dismiss_cookie_banner(driver)
    human_scroll(driver)
    human_mouse_wander(driver)
    human_delay(1.5, 2.5)

    print(f"  Navigating to search results: {target_url}")
    stealth_get(driver, target_url)
    check_and_solve_captcha(driver)
    return not is_access_denied(driver)


def human_delay(min_sec=0.4, max_sec=1.2):
    """Short randomized pause to mimic human pacing while staying fast."""
    time.sleep(random.uniform(min_sec, max_sec))


def human_scroll(driver):
    """Simulates human-like scroll behavior with pauses."""
    total_scrolls = random.randint(2, 4)
    for _ in range(total_scrolls):
        scroll_amount = random.randint(250, 550)
        driver.execute_script(f"window.scrollBy(0, {scroll_amount});")
        time.sleep(random.uniform(0.15, 0.45))
    driver.execute_script(f"window.scrollBy(0, -{random.randint(80, 250)});")
    time.sleep(random.uniform(0.15, 0.35))


def human_mouse_wander(driver):
    """Randomly moves mouse around the page to simulate a real user."""
    try:
        actions = ActionChains(driver)
        for _ in range(random.randint(1, 3)):
            actions.move_by_offset(random.randint(-25, 25), random.randint(-25, 25))
            time.sleep(random.uniform(0.03, 0.12))
        actions.perform()
    except Exception:
        pass


def human_mouse_move(driver, element):
    """Moves mouse to an element with slight randomness."""
    try:
        actions = ActionChains(driver)
        actions.move_to_element_with_offset(
            element,
            random.randint(-6, 6),
            random.randint(-6, 6),
        ).perform()
        time.sleep(random.uniform(0.1, 0.3))
    except Exception:
        pass


def extract_phone_number(text):
    """Strips all non-digits and returns the last 10 digits."""
    if not text:
        return None
    digits = re.sub(r"\D", "", text)
    if len(digits) >= 10:
        return digits[-10:]
    return None


def find_first_element(root, locators):
    """
    Try a list of (By, selector) pairs against a search root.
    Returns the first matching element or None.
    """
    for by, selector in locators:
        try:
            elements = root.find_elements(by, selector)
            if elements:
                return elements[0]
        except Exception:
            continue
    return None


def get_element_text(element):
    """Return stripped visible text from an element."""
    try:
        text = element.text.strip()
        if text:
            return text
    except Exception:
        pass
    try:
        return (element.get_attribute("textContent") or "").strip()
    except Exception:
        return ""


def click_element_safely(driver, element):
    """Clicks an element with human-like movement and JS fallback."""
    try:
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
            element,
        )
        human_delay(0.2, 0.5)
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


def solve_press_and_hold_captcha(driver, max_attempts=3):
    """
    Detects and auto-solves PerimeterX-style 'press and hold' CAPTCHAs.
    Returns True if solved or no captcha found, False if all attempts fail.
    """
    hold_btn_selectors = [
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

        page_src = driver.page_source.lower()
        captcha_keywords = [
            "px-captcha", "press & hold", "press and hold", "hold button",
            "human verification", "verify you are human", "px_jester",
        ]
        is_captcha_page = any(kw in page_src for kw in captcha_keywords)

        if not is_captcha_page and "captcha" not in driver.title.lower():
            print("  [CAPTCHA] No captcha detected. Continuing normally.")
            return True

        print(f"  [CAPTCHA] Captcha detected! Trying to auto-solve (attempt {attempt})...")
        human_delay(1.0, 2.0)

        hold_btn = None
        for by, selector in hold_btn_selectors:
            try:
                elements = driver.find_elements(by, selector)
                if elements:
                    hold_btn = elements[0]
                    print(f"  [CAPTCHA] Found hold button via: {selector}")
                    break
            except Exception:
                continue

        if not hold_btn:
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
            human_delay(0.5, 1.0)

            hold_duration = random.uniform(9.0, 12.0)
            print(f"  [CAPTCHA] Will hold for {hold_duration:.1f}s...")

            coords = driver.execute_script(
                """
                const r = arguments[0].getBoundingClientRect();
                return {
                    elemX:   r.left + r.width  / 2,
                    elemY:   r.top  + r.height / 2,
                    winX:    window.screenX,
                    winY:    window.screenY,
                    chrome:  window.outerHeight - window.innerHeight
                };
                """,
                hold_btn,
            )

            screen_x = int(coords["winX"] + coords["elemX"]) + random.randint(-3, 3)
            screen_y = int(coords["winY"] + coords["chrome"] + coords["elemY"]) + random.randint(-3, 3)
            print(f"  [CAPTCHA] Target screen coords: ({screen_x}, {screen_y})")

            pyautogui_ok = False
            try:
                pyautogui.moveTo(
                    screen_x, screen_y,
                    duration=random.uniform(0.3, 0.6),
                    tween=pyautogui.easeInOutQuad,
                )
                time.sleep(random.uniform(0.15, 0.35))
                pyautogui.mouseDown(button="left")
                print("  [CAPTCHA] Holding button (pyautogui OS-level)...")

                start_time = time.time()
                while time.time() - start_time < hold_duration:
                    wx = screen_x + random.uniform(-1.5, 1.5)
                    wy = screen_y + random.uniform(-1.5, 1.5)
                    pyautogui.moveTo(wx, wy, duration=random.uniform(0.05, 0.12))
                    time.sleep(random.uniform(0.08, 0.2))

                pyautogui.mouseUp(button="left")
                pyautogui_ok = True
                print("  [CAPTCHA] Released (pyautogui).")
            except Exception as pg_err:
                print(f"  [CAPTCHA] pyautogui failed ({pg_err}), falling back to ActionChains...")
                try:
                    pyautogui.mouseUp(button="left")
                except Exception:
                    pass

            if not pyautogui_ok:
                actions = ActionChains(driver)
                actions.move_to_element_with_offset(
                    hold_btn, random.randint(-4, 4), random.randint(-4, 4)
                )
                actions.pause(random.uniform(0.15, 0.3))
                actions.click_and_hold(hold_btn)
                actions.perform()
                print("  [CAPTCHA] Holding button (ActionChains)...")
                time.sleep(hold_duration)
                ActionChains(driver).release(hold_btn).perform()
                print("  [CAPTCHA] Released (ActionChains).")

            print("  [CAPTCHA] Waiting for redirect...")
            human_delay(2.0, 3.5)

            new_page_src = driver.page_source.lower()
            still_captcha = any(kw in new_page_src for kw in captcha_keywords)
            if not still_captcha:
                print("  [CAPTCHA] Captcha solved successfully.")
                return True

            print("  [CAPTCHA] Still on captcha page. Retrying...")
            human_delay(1.5, 2.5)
        except Exception as e:
            print(f"  [CAPTCHA] Error during hold: {e}. Retrying...")
            try:
                pyautogui.mouseUp(button="left")
            except Exception:
                pass
            try:
                ActionChains(driver).release().perform()
            except Exception:
                pass
            human_delay(1.5, 2.5)

    print("  [CAPTCHA] All auto-solve attempts failed. Waiting 20s for manual intervention...")
    time.sleep(20)
    return False


def check_and_solve_captcha(driver):
    """Central captcha check called before major actions."""
    page_src = driver.page_source.lower()
    title = driver.title.lower()
    captcha_triggers = [
        "px-captcha", "captcha", "press & hold", "press and hold",
        "human verification", "verify you are human",
    ]
    if any(kw in page_src or kw in title for kw in captcha_triggers):
        solve_press_and_hold_captcha(driver)
        human_delay(1.0, 2.0)


def init_google_sheet(sheet_name="Apartments Leads"):
    """Initialize Google Sheets output if credentials.json is present."""
    try:
        if not os.path.exists("credentials.json"):
            print("No 'credentials.json' found. Skipping Google Sheets integration.")
            return None
        scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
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


def get_listing_cards(driver):
    """Return all listing card <li> elements on the current results page."""
    for by, selector in CARD_LOCATORS:
        try:
            cards = driver.find_elements(by, selector)
            cards = [c for c in cards if c.find_elements(By.CSS_SELECTOR, "article.placard")]
            if cards:
                return cards
        except Exception:
            continue
    return []


def load_all_cards(driver):
    """
    Incrementally scroll the results panel until the card count stabilizes.
    Apartments.com lazy-loads placards as they enter the viewport.
    """
    print("  Scrolling incrementally to load all listing cards...")
    step = 320
    prev_count = 0
    stable_passes = 0

    while stable_passes < 3:
        try:
            panel = driver.find_element(By.CSS_SELECTOR, "#placardContainer")
            scroll_top = driver.execute_script("return arguments[0].scrollTop;", panel)
            scroll_height = driver.execute_script("return arguments[0].scrollHeight;", panel)
            client_height = driver.execute_script("return arguments[0].clientHeight;", panel)

            if client_height > 0 and scroll_top + client_height < scroll_height:
                driver.execute_script(f"arguments[0].scrollTop += {step};", panel)
            else:
                driver.execute_script(f"window.scrollBy(0, {step});")
        except Exception:
            driver.execute_script(f"window.scrollBy(0, {step});")

        time.sleep(random.uniform(0.25, 0.5))
        cards = get_listing_cards(driver)
        new_count = len(cards)

        if new_count > prev_count:
            print(f"    Cards loaded: {new_count}")
            stable_passes = 0
        else:
            stable_passes += 1
        prev_count = new_count

    try:
        panel = driver.find_element(By.CSS_SELECTOR, "#placardContainer")
        driver.execute_script("arguments[0].scrollTop = 0;", panel)
    except Exception:
        pass
    driver.execute_script("window.scrollTo(0, 0);")
    time.sleep(0.8)

    return get_listing_cards(driver)


def get_city_frbo_url(city_name):
    """Build the for-rent-by-owner results URL for a US city."""
    slug = CITY_FRBO_SLUGS.get(city_name)
    if not slug:
        return None
    return f"https://www.apartments.com/{slug}/for-rent-by-owner/"


def load_used_cities():
    """Load city names already searched in prior runs."""
    if not os.path.exists(CITIES_USED_FILE):
        return set()
    with open(CITIES_USED_FILE, "r", encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


def mark_city_used(city_name):
    """Persist a city name so it is not searched again on future runs."""
    used = load_used_cities()
    if city_name in used:
        return
    with open(CITIES_USED_FILE, "a", encoding="utf-8") as f:
        f.write(f"{city_name}\n")


def get_next_unused_city(used_cities):
    """Return the next city from US_CITIES that has not been searched yet."""
    for city in US_CITIES:
        if city not in used_cities:
            return city
    return None


def dedupe_csv_file(csv_file, fields):
    """Rewrite the CSV keeping the first row per unique phone and URL."""
    if not os.path.exists(csv_file):
        return 0

    rows = []
    seen_phones = set()
    seen_urls = set()
    removed = 0

    with open(csv_file, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            phone = (row.get("Phone") or "").strip()
            url = (row.get("URL") or "").strip()
            if phone and phone in seen_phones:
                removed += 1
                continue
            if url and url != "N/A" and url in seen_urls:
                removed += 1
                continue
            if phone:
                seen_phones.add(phone)
            if url and url != "N/A":
                seen_urls.add(url)
            rows.append(row)

    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    return removed


def load_seen_leads(csv_file):
    """Load phone and URL sets from an existing CSV for duplicate detection."""
    seen_phones = set()
    seen_urls = set()
    if not os.path.exists(csv_file):
        return seen_phones, seen_urls

    with open(csv_file, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            phone = (row.get("Phone") or "").strip()
            url = (row.get("URL") or "").strip()
            if phone:
                seen_phones.add(phone)
            if url and url != "N/A":
                seen_urls.add(url)
    return seen_phones, seen_urls


def city_slug_in_url(driver, city_name):
    """Return True when the browser is on the expected city's FRBO results page."""
    slug = CITY_FRBO_SLUGS.get(city_name, "").lower()
    if not slug:
        return False
    current_url = (driver.current_url or "").lower()
    return slug in current_url and "for-rent-by-owner" in current_url


def is_frbo_card(card):
    """Return True for for-rent-by-owner placards (skip property-management listings)."""
    try:
        article = card.find_element(By.CSS_SELECTOR, "article.placard")
        classes = (article.get_attribute("class") or "").lower()
        if "has-frbo-logo" in classes:
            return True
        if card.find_elements(By.CSS_SELECTOR, ".for-rent-by-owner-logo-wrapper"):
            return True
        header = card.find_elements(By.CSS_SELECTOR, "header.has-frbo-logo")
        return bool(header)
    except Exception:
        return False


def clear_smart_search_input(driver, search_input):
    """Fully clear the contenteditable smart-search field."""
    click_element_safely(driver, search_input)
    human_delay(0.15, 0.3)
    driver.execute_script(
        """
        const el = arguments[0];
        el.innerHTML = '';
        el.textContent = '';
        el.dispatchEvent(new Event('input', { bubbles: true }));
        """,
        search_input,
    )
    try:
        ActionChains(driver).click(search_input).key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL)
        ActionChains(driver).send_keys(Keys.BACKSPACE).perform()
    except Exception:
        pass
    human_delay(0.15, 0.3)


def fill_smart_search_input(driver, search_input, city_name):
    """Type a city name once into the smart-search field (no duplicate entry)."""
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
        search_input,
    )
    human_delay(0.2, 0.4)
    clear_smart_search_input(driver, search_input)

    typed = ""
    try:
        search_input.send_keys(city_name)
        typed = get_element_text(search_input) or ""
    except Exception:
        pass

    if city_name.lower() not in typed.lower():
        driver.execute_script(
            """
            const el = arguments[0];
            const text = arguments[1];
            el.textContent = text;
            el.innerText = text;
            el.dispatchEvent(new InputEvent('input', { bubbles: true, data: text }));
            """,
            search_input,
            city_name,
        )

    human_delay(0.8, 1.2)


def click_search_suggestion(driver, city_name):
    """Click the autocomplete suggestion that best matches the target city."""
    city_lower = city_name.lower()
    first_word = city_lower.split()[0]

    for by, selector in SEARCH_SUGGESTION_LOCATORS:
        try:
            suggestions = driver.find_elements(by, selector)
            for suggestion in suggestions:
                text = (suggestion.text or "").strip().lower()
                if not text:
                    continue
                if text == city_lower or text.startswith(city_lower):
                    if click_element_safely(driver, suggestion):
                        return True
            for suggestion in suggestions:
                text = (suggestion.text or "").strip().lower()
                if first_word in text.split(",")[0]:
                    if click_element_safely(driver, suggestion):
                        return True
        except Exception:
            continue
    return False


def navigate_to_city_frbo(driver, city_name):
    """Open a city's for-rent-by-owner page and confirm the URL matches."""
    if city_name == START_CITY:
        target_url = START_URL
    else:
        target_url = get_city_frbo_url(city_name)
    if not target_url:
        return False

    print(f"  Navigating to {city_name} FRBO page...")
    stealth_get(driver, target_url)
    dismiss_cookie_banner(driver)
    check_and_solve_captcha(driver)
    focus_apartments_tab(driver)
    human_delay(1.0, 2.0)
    return city_slug_in_url(driver, city_name) and listings_visible(driver)


def search_for_city(driver, city_name, recovery_url=None):
    """
    Switch to a new city via smart search, verify the URL, and fall back to direct FRBO URL.
    """
    print(f"\n  Searching next city: {city_name}")
    recovery_url = recovery_url or get_city_frbo_url(city_name) or START_URL

    if is_access_denied(driver) or not listings_visible(driver):
        recover_results_page(driver, recovery_url)

    search_input = None
    for by, selector in SEARCH_INPUT_LOCATORS:
        try:
            elements = driver.find_elements(by, selector)
            if elements:
                search_input = elements[0]
                break
        except Exception:
            continue

    if search_input:
        try:
            fill_smart_search_input(driver, search_input, city_name)
            if not click_search_suggestion(driver, city_name):
                click_search_button(driver)
            human_delay(2.0, 3.5)
            focus_apartments_tab(driver)
        except Exception as e:
            print(f"  Smart search failed ({e}). Using direct city URL...")

    if not city_slug_in_url(driver, city_name) or "for-rent-by-owner" not in (driver.current_url or ""):
        if not navigate_to_city_frbo(driver, city_name):
            frbo_url = get_city_frbo_url(city_name) or START_URL
            return ensure_site_access(driver, frbo_url, max_wait=180)

    if listings_visible(driver) and city_slug_in_url(driver, city_name):
        print(f"  [OK] Listings loaded for {city_name}.")
        return True

    frbo_url = get_city_frbo_url(city_name)
    if frbo_url:
        return ensure_site_access(driver, frbo_url, max_wait=180)
    return False


def click_search_button(driver):
    """Click the smart-search submit button."""
    for by, selector in SEARCH_BUTTON_LOCATORS:
        try:
            buttons = driver.find_elements(by, selector)
            for button in buttons:
                if button.is_displayed():
                    return click_element_safely(driver, button)
        except Exception:
            continue
    try:
        ActionChains(driver).send_keys(Keys.ENTER).perform()
        return True
    except Exception:
        return False


def get_results_page_url(city_name=None):
    """Build the page-1 for-rent-by-owner URL for a city."""
    if city_name == START_CITY or city_name is None:
        return START_URL
    url = get_city_frbo_url(city_name)
    return url or START_URL


def recover_results_page(driver, city_url=None, max_wait=120):
    """
    Reload the search-results page after Akamai blocks mid-scrape.
    Returns True when listing cards are visible again.
    """
    target_url = city_url or START_URL
    city_label = target_url.split("apartments.com/")[1].split("/")[0] if "apartments.com/" in target_url else "results"
    print(f"  Recovering {city_label} after block or navigation loss...")

    try:
        focus_apartments_tab(driver)
        stealth_get(driver, target_url)
        dismiss_cookie_banner(driver)
    except Exception:
        pass

    if listings_visible(driver):
        print("  [OK] Results page recovered.")
        return True

    return ensure_site_access(driver, target_url, max_wait=max_wait)


def extract_phone_from_card(driver, card):
    """
    Extract a phone number from a listing card.
    Scrolls the card into view so lazy-loaded phone buttons populate.
    """
    try:
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});",
            card,
        )
        time.sleep(random.uniform(0.12, 0.28))
    except Exception:
        pass

    phone_locators = PHONE_LOCATORS + [
        (By.CSS_SELECTOR, "button.js-phone"),
        (By.XPATH, ".//button[contains(@class,'phone-link')]"),
        (By.XPATH, ".//button[contains(@class,'phone-link')]//span"),
    ]

    for by, selector in phone_locators:
        try:
            elements = card.find_elements(by, selector)
            for phone_el in elements:
                phone_number = extract_phone_number(phone_el.get_attribute("phone-data"))
                if phone_number:
                    return phone_number
                phone_number = extract_phone_number(get_element_text(phone_el))
                if phone_number:
                    return phone_number
                phone_number = extract_phone_number(phone_el.get_attribute("aria-label"))
                if phone_number:
                    return phone_number
        except Exception:
            continue

    try:
        article = card.find_element(By.CSS_SELECTOR, "article.placard")
        for attr in ("data-phone", "data-phone-number"):
            phone_number = extract_phone_number(article.get_attribute(attr))
            if phone_number:
                return phone_number
    except Exception:
        pass

    return None


def scrape_card_fields(card, driver=None):
    """
    Extract name, address, and phone from a listing card element.
    Phone prefers the phone-data attribute, then formatted span text.
    """
    name = "N/A"
    name_el = find_first_element(card, NAME_LOCATORS)
    if name_el:
        name = get_element_text(name_el) or "N/A"

    address = "N/A"
    address_el = find_first_element(card, ADDRESS_LOCATORS)
    if address_el:
        address = (
            address_el.get_attribute("title")
            or get_element_text(address_el)
            or "N/A"
        )

    phone_number = extract_phone_from_card(driver, card) if driver else None
    if not phone_number:
        phone_el = find_first_element(card, PHONE_LOCATORS)
        if phone_el:
            phone_number = extract_phone_number(phone_el.get_attribute("phone-data"))
            if not phone_number:
                phone_number = extract_phone_number(get_element_text(phone_el))

    fallback_url = None
    try:
        article = card.find_element(By.CSS_SELECTOR, "article.placard")
        fallback_url = article.get_attribute("data-url")
    except Exception:
        pass

    return name, address, phone_number, fallback_url


def collect_card_leads(driver):
    """
    Read every FRBO card on the current results page.
    Scrolls each card into view before reading phone numbers.
    """
    load_all_cards(driver)
    total_cards = len(get_listing_cards(driver))
    leads = []

    for index in range(total_cards):
        try:
            cards = get_listing_cards(driver)
            if index >= len(cards):
                break

            card = cards[index]
            try:
                driver.execute_script(
                    "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});",
                    card,
                )
                time.sleep(random.uniform(0.1, 0.22))
            except Exception:
                pass

            if not is_frbo_card(card):
                print(f"  Card {index + 1}: Not FRBO. Skipping.")
                continue

            name, address, phone_number, listing_url = scrape_card_fields(card, driver=driver)
            if not phone_number:
                print(f"  Card {index + 1}: No phone. Skipping.")
                continue
            if not listing_url:
                listing_url = "N/A"

            leads.append({
                "Name": name,
                "Address": address,
                "Phone": phone_number,
                "URL": listing_url,
            })
        except StaleElementReferenceException:
            print(f"  Card {index + 1}: Stale element. Skipping.")
        except Exception as e:
            print(f"  Card {index + 1}: Error: {e}")

    return leads, total_cards


def open_listing_and_get_url(driver, card, fallback_url=None):
    """
    Click a card to open its detail page, capture the listing URL, then return
    to the search results page. Handles same-tab navigation and new tabs.
    """
    listing_url = fallback_url
    original_window = driver.current_window_handle
    windows_before = set(driver.window_handles)
    results_url = driver.current_url

    click_target = find_first_element(card, CLICK_LOCATORS)
    if not click_target:
        return listing_url

    if not click_element_safely(driver, click_target):
        return listing_url

    human_delay(0.8, 1.5)

    windows_after = set(driver.window_handles)
    new_windows = windows_after - windows_before

    try:
        if new_windows:
            new_window = new_windows.pop()
            driver.switch_to.window(new_window)
            human_delay(0.4, 0.8)
            listing_url = driver.current_url
            driver.close()
            driver.switch_to.window(original_window)
        else:
            try:
                WebDriverWait(driver, 8).until(
                    lambda d: d.current_url != results_url and "apartments.com" in d.current_url
                )
            except TimeoutException:
                pass
            listing_url = driver.current_url
            if listing_url == results_url and fallback_url:
                listing_url = fallback_url
            driver.back()
            human_delay(0.6, 1.2)
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "#placardContainer"))
            )
    except Exception:
        try:
            if driver.current_window_handle != original_window:
                driver.close()
                driver.switch_to.window(original_window)
            elif "for-rent-by-owner" not in driver.current_url:
                driver.get(results_url)
                human_delay(1.0, 2.0)
        except Exception:
            pass

    return listing_url


def scrape_apartments():
    """Scrape FRBO listings for Detroit, then rotate through US cities via smart search."""
    print("Initializing browser...")
    try:
        driver = get_driver()
    except Exception as e:
        print(f"\nFailed to start browser: {e}")
        print(
            "Tip: close every Chrome window, then run:\n"
            f'  "{get_chrome_executable()}" --remote-debugging-port={DEBUG_PORT}\n'
            "Open apartments.com manually, then run this script again."
        )
        return

    if not ensure_site_access(driver, START_URL, prefer_manual=LAUNCHED_DEBUG_CHROME):
        print(
            "\n[BLOCKED] Still cannot see listings.\n"
            "  Do NOT use --reset-profile again (it wipes Akamai cookies).\n"
            "  Close Chrome, wait 15-30 minutes, then run WITHOUT --reset-profile:\n"
            "    python apartments_scraper.py\n"
            "  Or start Chrome yourself with:\n"
            f'    "{get_chrome_executable()}" --remote-debugging-port={DEBUG_PORT}\n'
            "  Browse to the Detroit FRBO page manually, refresh if needed, then run the script."
        )
        safe_driver_shutdown(driver)
        return

    apply_stealth(driver)

    scraped_data = []
    csv_file = "apartments_leads.csv"
    fields = ["Name", "Address", "Phone", "URL"]

    removed = dedupe_csv_file(csv_file, fields)
    if removed:
        print(f"  Removed {removed} duplicate row(s) from {csv_file}.")

    seen_phones, seen_urls = load_seen_leads(csv_file)
    if seen_phones:
        print(f"  Loaded {len(seen_phones)} existing phone(s) from CSV (duplicates will be skipped).")
    if not os.path.exists(csv_file):
        with open(csv_file, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=fields).writeheader()

    sheet = init_google_sheet("Apartments Leads")
    used_cities = load_used_cities()
    current_city = START_CITY
    current_frbo_url = START_URL

    while True:
        print(f"\n{'=' * 50}")
        print(f"  Scraping {current_city} (page 1 only)")
        print(f"{'=' * 50}")

        check_and_solve_captcha(driver)
        human_scroll(driver)
        human_mouse_wander(driver)
        human_delay(0.8, 1.5)
        check_and_solve_captcha(driver)
        apply_stealth(driver)

        if is_access_denied(driver):
            print("  Access denied on this page — waiting for you to refresh...")
            if not ensure_site_access(driver, current_frbo_url, max_wait=600):
                break

        if not city_slug_in_url(driver, current_city):
            print(f"  [WARN] Not on {current_city} FRBO page — recovering...")
            if not navigate_to_city_frbo(driver, current_city):
                ensure_site_access(driver, current_frbo_url, max_wait=120)

        try:
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "#placardContainer"))
            )
        except TimeoutException:
            print("  Listings not found within timeout. Checking for captcha...")
            check_and_solve_captcha(driver)

        page_leads, total_cards = collect_card_leads(driver)
        print(f"  Scraped {len(page_leads)} lead(s) with phone numbers from {total_cards} cards.")

        for lead in page_leads:
            phone_number = lead["Phone"]
            listing_url = lead["URL"]
            if phone_number in seen_phones:
                print(f"  Duplicate phone {phone_number}, skipping.")
                continue
            if listing_url and listing_url != "N/A" and listing_url in seen_urls:
                print(f"  Duplicate URL, skipping.")
                continue

            seen_phones.add(phone_number)
            if listing_url and listing_url != "N/A":
                seen_urls.add(listing_url)
            scraped_data.append(lead)
            print(f"  Saved {lead['Name']} | {phone_number}")

            with open(csv_file, "a", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=fields).writerow(lead)

            if sheet:
                try:
                    sheet.append_row([
                        lead["Name"], lead["Address"], phone_number, lead["URL"],
                    ])
                except Exception as e:
                    print(f"    Google Sheets error: {e}")

        if is_access_denied(driver) or not listings_visible(driver):
            print("  Results page lost after scraping — recovering...")
            recover_results_page(driver, current_frbo_url)

        if current_city in US_CITIES and current_city not in used_cities:
            mark_city_used(current_city)
            used_cities.add(current_city)

        next_city = get_next_unused_city(used_cities)
        if not next_city:
            print("\n  All cities in the rotation list have been searched. Scraping complete.")
            break

        if not search_for_city(driver, next_city, recovery_url=current_frbo_url):
            print(f"  Could not load listings for {next_city}. Stopping city rotation.")
            break

        if not city_slug_in_url(driver, next_city):
            print(f"  [WARN] City switch to {next_city} failed verification.")
            break

        used_cities.add(next_city)
        mark_city_used(next_city)
        current_city = next_city
        current_frbo_url = get_city_frbo_url(next_city) or current_frbo_url
        print(f"  Moving to {next_city}...")

    dedupe_csv_file(csv_file, fields)
    print(f"\nDone! Total leads saved: {len(scraped_data)}")
    safe_driver_shutdown(driver)


if __name__ == "__main__":
    try:
        scrape_apartments()
    except KeyboardInterrupt:
        print("\nScraping interrupted by user.")
    except Exception as e:
        print(f"\nUnexpected error: {e}")

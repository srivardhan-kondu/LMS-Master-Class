"""First Selenium script — login smoke test.

KEY LESSON: click() does NOT wait for the next page to load. Reading
driver.page_source straight after a click reads the OLD page, so the assertion
fails even though the login succeeded. Always wait for an observable change in
state (a URL change, or an element that only exists on the destination page).
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

BASE_URL = "http://127.0.0.1:5001"

driver = webdriver.Chrome()
wait = WebDriverWait(driver, 10)

try:
    driver.get(f"{BASE_URL}/login")

    driver.find_element(By.ID, "username").send_keys("librarian")
    driver.find_element(By.ID, "password").send_keys("Lib@123")
    driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()

    # THE FIX: block until the browser has actually navigated to /dashboard.
    try:
        wait.until(EC.url_contains("/dashboard"))
    except TimeoutException:
        # Still on /login means the credentials were rejected — show why.
        print(f"FAIL: still at {driver.current_url}")
        for alert in driver.find_elements(By.CSS_SELECTOR, ".alert"):
            print(f"       flash message: {alert.text}")
        raise

    assert "Dashboard" in driver.page_source
    print(f"PASS: logged in, landed on {driver.current_url}")

finally:
    driver.quit()

"""Copy Avocado Stock Settings and Sticker Calculation Settings into Avocado Post Harvest Settings.

The old values stay in tabSingles (Frappe keeps a removed doctype's data), so this can run any time.
"""

from upande_avocado.stock.settings_seed import ensure_settings


def execute():
	ensure_settings()

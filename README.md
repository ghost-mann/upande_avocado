### Upande Avocado

Harvesting to dispatch of avocado

### Installation

Needs Frappe v16 with these apps installed first (declared in `hooks.py` `required_apps`):

- **ERPNext v16**: items, warehouses, Stock Entry, Sales Order, Delivery Note, Sales Invoice
- **upande_core** ([upandeltd/Upande-Core](https://github.com/upandeltd/Upande-Core)): the Farm doctype



```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch master
bench --site $SITE install-app upande_avocado
```

The sticker tools page (`/avocado-stickers`) loads jsPDF and qrcode-generator from cdn.jsdelivr.net
in the browser, so label printing needs internet access.

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/upande_avocado
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

mit

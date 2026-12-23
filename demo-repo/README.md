# Demo app

A tiny app with three planted leaks, used to try Veilo. Every ID is synthetic.

| File | What is there | Should Veilo report it? |
|---|---|---|
| app.py | Aadhaar in a debug log line | Yes |
| tests/fixtures/customer.json | PAN in a test fixture | Yes |
| config.yaml | UPI ID in a config file | Yes |
| app.py | 12-digit order number that passes the Aadhaar checksum | No |

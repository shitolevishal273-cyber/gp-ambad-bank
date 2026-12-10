# G.P Ambad Bank — Three-Portal College Project

A Flask + SQLite educational banking-management project. It is designed for a local college demonstration and is **not a real bank service**.

## Portals
- **Administrator:** overview dashboard, staff account creation/enable-disable, reports, activity-log page, customer and transaction operations.
- **Staff:** customer registration, customer search/details, contact updates, customer online-password reset, deposits/withdrawals, receipts and reports.
- **Customer:** separate account-number + password login, own balance and personal details, own transaction statement CSV, and password change.

## Windows setup
1. Extract the ZIP into a folder.
2. Open Command Prompt in that folder.
3. Install requirements: `py -m pip install -r requirements.txt`
4. Run: `py app.py`
5. Open `http://127.0.0.1:5000`.

## Local starter admin login
- Username: `vishal`
- Password: `vishal123`

Change this starter password before sharing the project. Existing database is included to preserve the sample project records. Make a backup of `bank_demo.db` before testing changes.

## Project notes
- The supplied emblem image is used as the website logo.
- Currency is shown in Indian rupees.
- The app stores password hashes, uses CSRF tokens on forms, parameterized SQL, and prevents withdrawals that exceed the account balance.
- Use fictional/sample customer information only. This has not been security-audited or designed for internet-facing production banking.

# G.P. Ambad Bank — Advanced Final-Year College Project

A Flask + SQLite educational banking simulation with Administrator, Staff and Customer portals. **This is not a real bank service** and must use fictional/sample customer data only.

## Features
- Existing modules: customer onboarding, account search, deposits, withdrawals, staff roles, customer login, password hashing, transaction history, receipts and CSV exports.
- **Money transfer:** customer-to-customer transfers with paired debit/credit ledger entries, unique references and atomic balance updates.
- **Simulated OTP:** six-digit OTP confirmation for transfers. The OTP is displayed on-screen for classroom demonstration; no SMS/email is sent. The demo code is not production authentication.
- **Loan management:** customer applications for personal, education, home and vehicle loans; administrator approval/rejection and application status tracking. The indicative interest rate is 10% p.a.; no actual loan is disbursed.
- **Fixed deposits:** customer can lock funds into a sample FD at an illustrative 6.50% simple-interest rate; maturity date/value is displayed and matured value is credited when the customer opens the FD page after maturity.
- **PDF statements:** customer-only PDF statement download generated with ReportLab, in addition to CSV.
- **Admin analytics:** account/balance totals, transfer and loan counts, active FD count, monthly transaction activity and recent account activity.
- Classical banking visual style: deep navy, emerald, antique gold, clear labels and responsive layouts.
- **Animated public homepage:** sky-blue banking hero, rotating trust illustration, moving announcement strip, and promotional cards for loan and fixed-deposit modules. Promotions are clearly marked as educational illustrations.

## Windows / VS Code setup
1. Extract the ZIP and open the `GPAmbadBank_Upgraded` folder in VS Code.
2. Open **Terminal → New Terminal**.
3. Optional: `py -m venv .venv` then `.venv\Scripts\activate`
4. Install dependencies: `py -m pip install -r requirements.txt`
5. Start the app: `py app.py`
6. Open `http://127.0.0.1:5000`.

## Starter administrator login
- Username: `vishal`
- Password: `vishal123`

Change the starter password before sharing the project. Back up `bank_demo.db` before testing. The included database is a sample copy.

## Demo workflow
1. Sign in as admin/staff and create at least two fictional customer accounts.
2. Set each customer's online password from their account detail page.
3. Sign in as one customer and test transfer → OTP screen → receipt. The OTP is displayed on the verification page for demonstration.
4. Test loan application and review it from **Loan Review** as administrator.
5. Create a fixed deposit and inspect its projected maturity value.
6. Download a PDF statement from the customer portal.
7. Open **Analytics** as administrator to present dashboard statistics.

## Academic / security note
This project is intended for a local college demonstration, not internet-facing production use. It does not connect to banking networks, UPI, card rails, SMS gateways, credit bureaus or real accounts. OTP is simulated and visible on-screen; fixed-deposit rates and loan rates are illustrative. Have your instructor review the code and security assumptions before presenting.

# Final-Year Project Guide — G.P. Ambad Bank

## Project objective
Build a local, browser-based banking-management simulation that demonstrates customer account administration, transaction processing, basic authentication, product applications and management reporting using Python Flask and SQLite.

## Technology used
- Python: application logic and validation
- Flask: routes, sessions and page rendering
- SQLite: local relational database
- HTML/Jinja templates: user interface
- CSS: classical navy, emerald and antique-gold theme
- ReportLab: PDF statement generation

## Feature explanation for presentation

### 1. Customer-to-customer transfer
The logged-in customer enters a receiver account and amount. The system checks that the receiver exists, prevents self-transfer and insufficient balance, then asks for a simulated OTP. On successful confirmation, the sender debit, receiver credit, transfer reference and paired transaction-history entries are saved together in one SQLite transaction.

### 2. Simulated OTP verification
The application generates a six-digit, short-lived code and shows it on the verification page for classroom demonstration. The customer enters the code to authorize the pending transfer. No SMS or email is sent; this is a simulation, not production-grade second-factor authentication.

### 3. Loan management
Customers can request Personal, Education, Home or Vehicle loans and choose a repayment period. The project calculates an indicative monthly EMI using the reducing-balance formula. An administrator can approve or reject pending applications. Approval is a workflow demonstration only; no real loan is issued.

### 4. Fixed deposits
Customers can move part of their sample account balance into a fixed deposit. The screen displays principal, illustrative annual rate, tenure, maturity date and projected maturity amount using simple interest. When the maturity date has passed and the customer opens the FD page, the project credits the maturity amount and marks the deposit matured.

### 5. PDF bank statement
The customer can download a PDF containing their own account details and transaction history. The PDF is generated on the server with ReportLab. The customer route reads only the account number stored in the signed-in session.

### 6. Administrator analytics dashboard
The administrator can see customer count, total balances, transfer count, loan applications, pending loan reviews, active fixed deposits, recent activity and a monthly transaction count chart.

## Suggested live demonstration sequence
1. Sign in to the staff/admin portal.
2. Create two sample customers and set their online passwords.
3. Sign in as customer A and transfer a small sample amount to customer B.
4. Show the OTP page, enter the displayed demo code, and open the transfer receipt.
5. Sign in as customer B and show the incoming credit in transaction history.
6. Submit a loan application; return to admin and approve/reject it.
7. Create a fixed deposit and explain the projected maturity calculation.
8. Download a PDF statement.
9. Return to admin and show Analytics.

## Important limitations to explain honestly
This is a college demonstration, not a real bank. It does not connect to UPI, NEFT, RTGS, card networks, bank APIs, SMS providers or credit bureaus. The OTP is displayed on-screen, loan approval does not disburse funds, and FD/loan rates are illustrative. Do not use real customer information or deploy this version on the public internet.


## Latest homepage, OTP and card features

- The homepage uses a responsive layout for laptop, tablet and mobile screens. The circular seal and orbit rings rotate continuously; users who prefer reduced motion see a static version.
- Staff must complete a six-digit, five-minute OTP check before a new customer account is created. This is a local demonstration OTP shown on the verification page; no SMS gateway is connected.
- Each newly created customer receives a sample debit card and credit card. Existing customers receive sample cards the first time they open My Cards.
- My Cards shows masked sample card details and a clickable front/back flip. These cards are visual demonstrations and cannot be used for payments.
- The displayed ₹25/month card service fee is informational only and is not automatically deducted.
- Customer support: 9529401146.

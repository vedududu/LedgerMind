# Loans Policy

LedgerMind Demo Bank is a fictional bank made for a demo project. This policy explains the personal loans the bank offers, how they are repaid and what happens when a payment is missed.

## Who can get a loan

Only the owner of an account can apply for a loan, and the loan is paid into that account. Each account can have at most one loan in its whole life; a client who has had a loan cannot take a second one on the same account. The account must have been open for at least 3 months before the loan is granted. An owner under 18 can get a loan only if a parent or guardian signs as guarantor.

## Loan amounts and durations

A loan can be from ₹4,000 to ₹6,00,000. The duration must be one of five choices: 12, 24, 36, 48 or 60 months. The amount and the duration are fixed on the day the loan is granted and cannot be changed later.

## Monthly payments

A loan is repaid in equal monthly payments: the monthly payment is the loan amount divided by the number of months. For example, a loan of ₹1,20,000 over 24 months has a monthly payment of ₹5,000. Repayments are taken from the account by a standing order with the category "loan_repayment". The first payment is taken one month after the loan is granted.

## Loan status

Every loan has one of four statuses:

| Status | Meaning |
|---|---|
| running_ok | the loan is still being repaid and no payment is late |
| running_in_debt | the loan is still being repaid but at least one payment is late |
| finished_paid | the loan has ended and was fully repaid |
| finished_unpaid | the loan has ended but was not fully repaid |

## Missed payments

If a monthly payment cannot be taken because there is not enough money in the account, the loan status changes from running_ok to running_in_debt. The bank charges penalty interest on the missed amount (see the Fees and Charges Policy) and sends a reminder letter after 15 days. When all missed payments have been paid, the status goes back to running_ok.

## Loans that end unpaid

A loan whose last payment date has passed with money still owed is marked finished_unpaid. The case is passed to the collections team, and the client cannot apply for any new product (loan or card upgrade) until the debt is paid. Staff must not block a client's card only because a loan is unpaid.

## Paying a loan early

The owner may repay the whole loan early at any time, with no extra fee. The loan is then marked finished_paid.

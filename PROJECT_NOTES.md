# Project notes

## Design decisions

- The interface uses a restrained palette: warm off-white surfaces, charcoal text and muted green accents.
- Tables and forms use consistent spacing so the application feels like a working business tool rather than a landing page.
- The sidebar groups daily operations separately from reporting and access management.
- The dashboard avoids decorative charts that could imply data the user has not entered.

## Data and workflow decisions

- Sales order creation is a single transaction: the order, order item, stock deduction and invoice are committed together.
- An order cannot be created when the requested quantity exceeds available stock.
- Payment entry checks that the amount is positive and does not exceed the outstanding invoice balance.
- Customer and supplier records are kept separate to make their roles in the business database clear.
- The app uses SQLite so it can be run and demonstrated locally without installing a database server.

## Suggested demonstration

For a short portfolio walkthrough, create two customers, one supplier and three products. Add a sales order for one of the products, show that inventory decreases, then record a partial payment and a second payment. Finish by opening the reports and exporting the order register.

Use fictional business data during demonstrations.

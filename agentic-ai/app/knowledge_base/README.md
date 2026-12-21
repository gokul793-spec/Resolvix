# ShopSphere policy knowledge base

This directory is where the support agent loads ShopSphere policy documents. The
`.txt` documents currently included are proposed demo policies for the fictional
ShopSphere store. They make local development and RAG testing useful, but they are
invented examples—not actual or business-approved terms. Review and replace or approve
them with the business owner before using this agent with real customers.

The retriever indexes all `.txt` files, including these demo policies. Do not deploy
these terms to a live customer-support system as if they were verified ShopSphere rules.
When no relevant policy is retrieved, the agent should still recommend human support
rather than guess.

## Included demo topics

- `orders/`: order changes and cancellations
- `shipping/`: processing, tracking, delivery issues, and address changes
- `returns/`: return eligibility, refunds, damaged goods, and missing items
- `payments/`: payment handling and promotion codes

## Add approved policies

1. Add UTF-8 plain-text `.txt` documents here, using one policy topic per file where
   practical.
2. Organize documents in category folders such as `returns/` or `shipping/`. The folder
   name becomes the source category. For a document placed directly in this directory,
   its filename stem becomes the category.
3. Replace demo policies with the exact approved wording, scope, effective date, and
   exceptions. Keep source ownership and approval records with the source of truth.
4. Do not include customer-specific data, credentials, or unapproved draft rules in a
   production knowledge base.

The retriever indexes `.txt` files only. Markdown instructions and the authoring
template alongside this file are not indexed as policy evidence.

## Policy authoring template

Copy [policy-template.md](./policy-template.md) when preparing a policy for review.
Publish it as a `.txt` file only after an authorized policy owner approves the content.

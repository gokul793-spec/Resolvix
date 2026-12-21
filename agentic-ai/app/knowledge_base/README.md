# ShopSphere support knowledge base

The `.txt` documents provide a cautious India-specific consumer-support baseline and
operational guidance for the fictional ShopSphere store. Statutory references are
identified in the relevant documents. They are general information, not legal advice
or a substitute for checking the customer's order and the law that applies.

ShopSphere-specific return windows, shipping promises, payment methods, promotion
terms, and grievance-officer contact details have not been verified. The assistant
must not invent or promise them. Staff must verify individual order/payment status and
refer unclear or disputed cases for human review.

## Indexed topics

- `orders/`: order changes and cancellations; no unverified cutoff or fee
- `shipping/`: delivery and tracking; use actual order/carrier records
- `returns/`: statutory baseline and handling of damaged or missing items
- `payments/`: payment and promotion handling without invented terms
- `grievances/`: statutory grievance-handling baseline and contact-detail safeguards

The retriever indexes `.txt` files only. Markdown documentation and the authoring
template are not indexed as policy evidence. Before production use, have an authorized
policy owner confirm ShopSphere's operational terms and grievance contact information,
and have qualified counsel review legal wording.

## Policy metadata

`policy_metadata.json` may define metadata by knowledge-base-relative document path:

```json
{
  "documents": {
    "shipping/delivery-and-tracking.txt": {
      "version": "1.0",
      "approval_status": "approved",
      "effective_from": "YYYY-MM-DD",
      "effective_until": null
    }
  }
}
```

Only approved policy owners should set approval status or effective dates. Draft and
out-of-date documents are excluded from retrieval. Documents without an entry remain
available as unverified baseline guidance and receive a content-hash version.

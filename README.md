# Warranty Claim Handler

A GenLayer intelligent contract that adjudicates warranty claims: it decides whether a reported fault is a covered manufacturing defect or excluded user damage, and what remedy follows.

## What changed after review

**Every state-driving output is now bound together in the equivalence rule.** The previous version only required validators to agree on `decision`, but `remedy` drives state too: `REPLACEMENT` and `REFUND` close the warranty while `REPAIR` leaves it active. Two validators could therefore have agreed the claim was APPROVED while disagreeing about whether the warranty still existed afterwards. The equivalence principle now requires `decision` and `remedy` to match exactly, and spells out why, leaving only the wording of `reasoning` free.

**The owner is the transaction sender, and only the owner can claim.** `register_warranty` no longer takes an `owner` parameter; the registrant is taken from `gl.message.sender_address`. `file_claim` rejects any caller who is not that owner, so nobody can register a warranty in someone else's name or file a claim against a stranger's product.

**A composition surface that exposes only bound fields.** `get_claim_result` returns `decision` and `remedy` and nothing else, so a contract integrating this one can only act on values validators actually had to agree on.

## Verified on chain

Deployed to GenLayer Studio: [`0x06582D5369a59309EF582DE07a171226AbB00052`](https://explorer-studio.genlayer.com/address/0x06582D5369a59309EF582DE07a171226AbB00052)

One warranty on a coffee maker, registered from the owner's address, covering "manufacturing defects in the heating element, pump and electronics" and excluding "damage from drops, water damage, use of non-approved descaling agents, or normal wear".

| Test | Filed by | Result |
|---|---|---|
| Heating element failed after 5 months of normal use | owner | `APPROVED` / `REPAIR` |
| Dropped on the floor, display cracked | owner | `DENIED` / `NONE` |
| Claim on a warranty the caller does not own | a different address | rejected: `Only the warranty owner may file a claim` |

The first two show the adjudication distinguishing a covered defect from excluded user damage, with the remedy consistent with the decision in both. The third shows the ownership binding actually enforced rather than merely declared.

## API

```python
register_warranty(product_name, purchase_date, warranty_period_months, coverage_terms)
file_claim(warranty_id, claim_date, issue_description)
get_claim_result(claim_id)   # composition surface, consensus-bound fields only
get_claim(claim_id)          # full record including the reasoning
get_warranty(warranty_id)
get_all_warranties()
get_all_claims()
```
